from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import gc
from typing import Any
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.row_cache import CompressedRowCache

from app.models.database import CompanyMarketCache, SessionLocal
from app.core.yf_client import (
    get_cached_market_snapshot,
    _build_summary_metrics,
    CF_LTM_SCHEMA_VERSION,
)

SCREENER_REFRESH_TTL = timedelta(hours=12)
_FAILED_COOLDOWN_TTL = timedelta(minutes=30)
_FAILED_SYNC_COOLDOWN: dict[str, datetime] = {}

# Universo institucional curado (~151 emisores líderes globales y ADRs LatAm)
SCREENER_UNIVERSE: list[str] = [
    # Mega Cap Tech, IA Frontier, Software & Ciberseguridad (28)
    "MSFT", "AAPL", "GOOGL", "META", "AMZN", "NVDA", "AVGO", "ORCL", "CRM", "ADBE",
    "NOW", "INTU", "ANT", "PLTR", "PANW", "CRWD", "ZS", "FTNT", "DDOG", "NET",
    "SNOW", "MDB", "WDAY", "TEAM", "HUBS", "APP", "SHOP", "GLOB",
    # Semiconductores, Equipos & Infraestructura IA (17)
    "AMD", "QCOM", "TXN", "INTC", "TSM", "ASML", "MU", "AMAT", "LRCX", "KLAC",
    "ARM", "SNPS", "CDNS", "MRVL", "ANET", "VRT", "SMCI",
    # Consumo, Retail, Lujo & Plataformas (24)
    "TSLA", "WMT", "COST", "HD", "LOW", "TGT", "MCD", "SBUX", "CMG", "NKE",
    "LULU", "RACE", "KO", "PEP", "PG", "PM", "UBER", "DASH", "ABNB", "BKNG",
    "MAR", "HLT", "SPOT", "RBLX",
    # Salud, Farma & Dispositivos Médicos (12)
    "LLY", "JNJ", "UNH", "ABBV", "MRK", "PFE", "TMO", "ISRG", "VRTX", "REGN",
    "AMGN", "SYK",
    # Financieras, Mercados, Pagos & Fintech (16)
    "BRK-B", "JPM", "BAC", "WFC", "GS", "MS", "SCHW", "BLK", "SPGI", "ICE",
    "V", "MA", "AXP", "PYPL", "COIN", "NU",
    # Energía, Nuclear, Utilities, Industriales & Materiales (22)
    "XOM", "CVX", "COP", "OXY", "SLB", "CEG", "VST", "GEV", "OKLO", "SMR",
    "CCJ", "CAT", "DE", "GE", "UNP", "LMT", "RTX", "BA", "LIN", "FCX",
    "SCCO", "MP",
    # Espacio, Satélites & Computación Cuántica (5)
    "RKLB", "ASTS", "IRDM", "IONQ", "RGTI",
    # Telecom & Media (4)
    "NFLX", "DIS", "VZ", "T",
    # Argentina ADRs (NYSE / NASDAQ) (15)
    "MELI", "YPF", "VIST", "GGAL", "BMA", "BBAR", "SUPV", "PAM", "TGS", "CEPU",
    "EDN", "IRS", "CRESY", "LOMA", "TEO",
    # LatAm & Emergentes (7)
    "STNE", "PAGS", "XP", "ITUB", "PBR", "VALE", "BABA",
    # Ampliación S&P 500, Industriales, Consumo & CEDEARs líderes (25)
    "IBM", "CSCO", "ACN", "AXON", "MCO", "CB", "AON", "USB", "TJX", "ROST",
    "MO", "MDLZ", "CL", "GILD", "BMY", "ZTS", "ETN", "HON", "FDX", "UPS",
    "NEM", "GOLD", "GLD", "SPY", "QQQ",
]


def _fetch_snapshot_isolated(ticker_sym: str) -> tuple[str, dict[str, Any] | None]:
    """Ejecuta `get_cached_market_snapshot` con sesión SQLAlchemy aislada y liberación de memoria."""
    local_db = SessionLocal()
    try:
        snap = get_cached_market_snapshot(ticker_sym, local_db)
        if snap and float(snap.get("price") or 0) > 0:
            return ticker_sym, snap
        return ticker_sym, None
    except Exception:
        local_db.rollback()
        return ticker_sym, None
    finally:
        local_db.close()
        gc.collect()


def _infer_sector_from_sic_desc(sic_desc: str) -> str:
    low = (sic_desc or "").lower()
    if not low:
        return "Otros"
    if any(k in low for k in ("software", "computer", "semiconductor", "electronic", "data processing", "communications")):
        return "Technology"
    if any(k in low for k in ("bank", "depository", "credit", "finance", "insurance", "investment", "security brokers")):
        return "Financial Services"
    if any(k in low for k in ("pharmaceutical", "biological", "medical", "surgical", "hospital", "health")):
        return "Healthcare"
    if any(k in low for k in ("retail", "catalog", "apparel", "restaurant", "eating", "hotel", "motor vehicles")):
        return "Consumer Cyclical"
    if any(k in low for k in ("beverage", "food", "soap", "tobacco", "grocery")):
        return "Consumer Defensive"
    if any(k in low for k in ("petroleum", "oil", "gas", "coal", "energy")):
        return "Energy"
    if any(k in low for k in ("electric", "water", "natural gas distribution", "utility")):
        return "Utilities"
    if any(k in low for k in ("aircraft", "machinery", "railroad", "construction", "industrial", "aerospace")):
        return "Industrials"
    if any(k in low for k in ("chemical", "metal", "mining", "steel", "paper")):
        return "Basic Materials"
    if any(k in low for k in ("real estate", "reit")):
        return "Real Estate"
    return "Otros"


def _extract_screener_row(
    ticker_upper: str,
    snap: dict[str, Any],
    updated_at: datetime | None = None,
) -> dict[str, Any] | None:
    raw_info = snap.get("info")
    info: dict[str, Any] = raw_info if isinstance(raw_info, dict) else {}
    raw_sec_fb = snap.get("sec_fundamentals")
    sec_fb: dict[str, Any] = raw_sec_fb if isinstance(raw_sec_fb, dict) else {}

    price = float(snap.get("price") or 0.0)
    if price <= 0.0 and not info and not sec_fb:
        return None

    fx_rate = float(snap.get("fx_rate") or 1.0)
    summary = _build_summary_metrics(
        info=info,
        price=price,
        fx_rate=fx_rate,
        cf_ltm=snap.get("cf_ltm"),
        sec_fundamentals=sec_fb,
        market_1y_fallback=snap.get("market_1y_fallback"),
    )

    cap = summary.get("capital_structure", {})
    eff = summary.get("efficiency", {})
    gcf = summary.get("growth_cashflow", {})
    val = summary.get("valuation", {})

    sic_desc = str(sec_fb.get("sic_description") or "").strip()
    sector = str(info.get("sector") or _infer_sector_from_sic_desc(sic_desc) or "Otros")
    industry = str(info.get("industry") or sic_desc or "")
    is_financial = "financial" in sector.lower() or any(
        k in industry.lower() for k in ("bank", "depository", "insurance", "capital markets", "credit", "asset management")
    )

    mcap_mm = cap.get("market_cap_mm")
    ev_mm = cap.get("enterprise_value_mm")
    fcf_mm = gcf.get("fcf_ltm_mm")

    fcf_yield_pct: float | None = None
    if not is_financial and fcf_mm is not None and mcap_mm and mcap_mm > 0:
        fcf_yield_pct = round((float(fcf_mm) / float(mcap_mm)) * 100.0, 2)

    capex_mm = gcf.get("capex_ltm_mm")
    da_mm = gcf.get("da_ltm_mm")
    cfo_mm = gcf.get("cfo_ltm_mm")
    has_extraordinary_events = False
    fcf_yield_adjusted_pct: float | None = fcf_yield_pct
    if (
        not is_financial
        and isinstance(capex_mm, (int, float))
        and isinstance(da_mm, (int, float))
        and isinstance(cfo_mm, (int, float))
        and abs(float(da_mm)) > 0
        and abs(float(capex_mm)) >= abs(float(da_mm)) * 1.8
        and mcap_mm
        and mcap_mm > 0
    ):
        has_extraordinary_events = True
        adj_fcf = float(cfo_mm) - abs(float(da_mm)) * 0.9
        fcf_yield_adjusted_pct = round((adj_fcf / float(mcap_mm)) * 100.0, 2)

    target_price = val.get("target_price")
    upside_ws_pct = round(((float(target_price) - price) / price) * 100.0, 1) if (target_price and price > 0) else None

    return {
        "ticker": ticker_upper,
        "name": info.get("shortName") or info.get("longName") or sec_fb.get("entity_name") or ticker_upper,
        "sector": sector,
        "industry": industry,
        "country": info.get("country") or "",
        "price": round(price, 2),
        "market_cap_mm": mcap_mm,
        "enterprise_value_mm": ev_mm,
        "fcf_ltm_mm": fcf_mm,
        "pe_ltm": val.get("pe_ltm"),
        "pe_ntm": val.get("pe_ntm"),
        "ev_ebitda_ltm": None if is_financial else val.get("ev_to_ebitda_ltm"),
        "ev_sales_ltm": val.get("ev_to_sales_ltm"),
        "pb_ltm": val.get("pb_ltm"),
        "p_fcf_ltm": None if is_financial else val.get("p_to_fcf_ltm"),
        "fcf_yield_pct": fcf_yield_pct,
        "fcf_yield_adjusted_pct": fcf_yield_adjusted_pct,
        "has_extraordinary_events": has_extraordinary_events,
        "ebit_margin_pct": eff.get("ebit_margin_pct"),
        "net_margin_pct": eff.get("net_margin_pct"),
        "roe_pct": eff.get("roe_pct"),
        "roic_pct": None if is_financial else eff.get("roic_pct"),
        "net_debt_to_ebitda": None if is_financial else cap.get("net_debt_to_ebitda"),
        "rev_growth_yoy_pct": gcf.get("revenue_growth_yoy_pct"),
        "dividend_yield_pct": val.get("dividend_yield_pct"),
        "upside_ws_pct": upside_ws_pct,
        "updated_at": updated_at.isoformat() if isinstance(updated_at, datetime) else None,
        "updated_ago_hours": (
            round((datetime.utcnow() - updated_at).total_seconds() / 3600.0, 1)
            if isinstance(updated_at, datetime)
            else None
        ),
    }


def _build_screener_universe(db: Session, bootstrap_limit: int = 4) -> dict[str, Any]:
    """
    Devuelve de inmediato todas las empresas cacheadas en Neon/SQLite sin bloquear
    en refrescos masivos de red. El refresco de esquemas/nuevos emisores se realiza
    vía `POST /screener/sync`.
    """
    now = datetime.utcnow()
    cached_map: dict[str, dict[str, Any]] = {}
    updated_map: dict[str, datetime] = {}
    stale_count = 0

    for row in db.query(CompanyMarketCache).yield_per(25):
        tk = str(row.ticker).upper()
        payload: Any = row.market_data
        if isinstance(payload, dict) and float(payload.get("price") or 0) > 0:
            cached_map[tk] = payload
            updated_at: Any = row.last_updated
            if isinstance(updated_at, datetime):
                updated_map[tk] = updated_at
                if (now - updated_at) >= SCREENER_REFRESH_TTL:
                    stale_count += 1
        db.expunge(row)

    missing_from_universe = [t for t in SCREENER_UNIVERSE if t not in cached_map]

    if len(cached_map) == 0 and missing_from_universe and bootstrap_limit > 0:
        with ThreadPoolExecutor(max_workers=2) as pool:
            for sym, snap in pool.map(_fetch_snapshot_isolated, missing_from_universe[:bootstrap_limit]):
                if snap is not None:
                    cached_map[sym] = snap
                    updated_map[sym] = now

    items: list[dict[str, Any]] = []
    sectors_set: set[str] = set()

    for tk, snap in sorted(cached_map.items()):
        extracted = _extract_screener_row(tk, snap, updated_at=updated_map.get(tk))
        if extracted is not None:
            items.append(extracted)
            if extracted["sector"]:
                sectors_set.add(extracted["sector"])

    pending_count = len([t for t in SCREENER_UNIVERSE if t not in cached_map])

    return {
        "items": items,
        "total_cached": len(items),
        "universe_size": len(SCREENER_UNIVERSE),
        "pending_sync": pending_count,
        "stale_count": stale_count,
        "sectors": sorted(sectors_set),
        "_updated_at_all": [dt.isoformat() for dt in updated_map.values() if isinstance(dt, datetime)],
    }


# Caché L1 del resultado del screener (lista compacta de ~150-175 filas). Antes cada request recorría y descargaba
# TODOS los `market_data` de Neon (decenas de KB por emisor). Ahora una consulta agregada diminuta valida la marca
# (cantidad de filas, última actualización) y solo se reconstruye cuando algún snapshot cambió.
_SCREENER_L1 = CompressedRowCache("screener_universe", max_bytes=8 * 1024 * 1024)


def _screener_stamp(db: Session) -> tuple[int, Any]:
    cnt, last = db.query(func.count(CompanyMarketCache.ticker), func.max(CompanyMarketCache.last_updated)).one()
    return int(cnt or 0), last


def _apply_clock_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """Recalcula `updated_ago_hours` y `stale_count`, que dependen de la hora actual (no de los datos)."""
    now = datetime.utcnow()
    stamps = payload.pop("_updated_at_all", []) or []
    stale = 0
    for iso in stamps:
        try:
            if (now - datetime.fromisoformat(iso)) >= SCREENER_REFRESH_TTL:
                stale += 1
        except ValueError:
            continue
    payload["stale_count"] = stale
    for item in payload.get("items", []):
        iso = item.get("updated_at")
        if isinstance(iso, str):
            try:
                item["updated_ago_hours"] = round((now - datetime.fromisoformat(iso)).total_seconds() / 3600.0, 1)
            except ValueError:
                pass
    return payload


def get_screener_universe(db: Session, bootstrap_limit: int = 4) -> dict[str, Any]:
    key = f"{id(db.get_bind())}:screener"
    stamp = _screener_stamp(db)
    if stamp[0] > 0:
        cached = _SCREENER_L1.get(key, stamp)
        if isinstance(cached, dict):
            return _apply_clock_fields(cached)

    result = _build_screener_universe(db, bootstrap_limit)
    if stamp[0] > 0 and _screener_stamp(db) == stamp:
        _SCREENER_L1.put(key, stamp, result)
    return _apply_clock_fields(result)


def sync_screener_batch(db: Session, batch_size: int = 4) -> dict[str, Any]:
    """
    Sincroniza en paralelo acotado (2 workers, máx. 4 emisores por llamada) con presupuesto
    de 20s:
    1) Incorpora primero emisores nuevos faltantes del universo de 151.
    2) Actualiza emisores con esquema anterior.
    3) Cuando ya están los 151 cargados, rota refrescando los que superan 12h (más antiguos primero).
    """
    now = datetime.utcnow()
    effective_batch = min(max(int(batch_size or 4), 1), 4)

    cached_valid_tickers: set[str] = set()
    schema_outdated: list[str] = []
    ttl_expired_pairs: list[tuple[datetime, str]] = []

    for r in db.query(CompanyMarketCache).yield_per(25):
        tk = str(r.ticker).upper()
        payload: Any = r.market_data
        if isinstance(payload, dict) and float(payload.get("price") or 0) > 0:
            cached_valid_tickers.add(tk)
            cf_block = payload.get("cf_ltm")
            updated_at: Any = r.last_updated
            if not (isinstance(cf_block, dict) and cf_block.get("schema_version") == CF_LTM_SCHEMA_VERSION):
                schema_outdated.append(tk)
            elif isinstance(updated_at, datetime) and (now - updated_at) >= SCREENER_REFRESH_TTL:
                ttl_expired_pairs.append((updated_at, tk))
        db.expunge(r)
    gc.collect()

    ttl_expired_pairs.sort(key=lambda pair: pair[0])
    ttl_expired = [tk for _, tk in ttl_expired_pairs]

    pending_new = [t for t in SCREENER_UNIVERSE if t not in cached_valid_tickers]
    all_candidates = pending_new + schema_outdated + ttl_expired

    active_candidates = [
        t
        for t in all_candidates
        if t not in _FAILED_SYNC_COOLDOWN or (now - _FAILED_SYNC_COOLDOWN[t]) >= _FAILED_COOLDOWN_TTL
    ]
    if not active_candidates and all_candidates:
        _FAILED_SYNC_COOLDOWN.clear()
        active_candidates = all_candidates

    targets = active_candidates[:effective_batch]

    synced: list[str] = []
    if targets:
        pool = ThreadPoolExecutor(max_workers=2)
        futures = {pool.submit(_fetch_snapshot_isolated, sym): sym for sym in targets}
        completed_syms: set[str] = set()
        try:
            for fut in as_completed(futures, timeout=20.0):
                sym_hint = futures[fut]
                completed_syms.add(sym_hint)
                try:
                    sym, snap = fut.result()
                    if snap is not None:
                        synced.append(sym)
                        _FAILED_SYNC_COOLDOWN.pop(sym, None)
                    else:
                        _FAILED_SYNC_COOLDOWN[sym] = now
                except Exception:
                    _FAILED_SYNC_COOLDOWN[sym_hint] = now
                    continue
        except TimeoutError:
            pass
        finally:
            for sym_t in targets:
                if sym_t not in completed_syms:
                    _FAILED_SYNC_COOLDOWN[sym_t] = now
            pool.shutdown(wait=False, cancel_futures=True)
            gc.collect()

    result = get_screener_universe(db, bootstrap_limit=0)
    result["synced_now"] = synced
    return result