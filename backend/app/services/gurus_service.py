"""Servicio de seguimiento de gurús e inversores institucionales vía SEC 13F-HR y OpenFIGI."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import re
import time
from typing import Any
import urllib.parse
import urllib.request
import defusedxml.ElementTree as ET

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.yf_client import SEC_HEADERS
from app.data.gurus_catalog import GURU_CATEGORIES, GURUS_BY_CIK, GURUS_CATALOG
from app.models.database import CompanyMarketCache, CusipTickerMap, GuruPortfolioCache, is_sqlite

GURU_CHECK_TTL = timedelta(hours=24)
US_FIGI_EXCH = {"US", "UN", "UW", "UQ", "UA", "UP", "UR", "UF", "UC", "UV"}
US_YAHOO_PRIMARY_EXCH = {"NYQ", "NMS", "NGM", "NCM", "ASE"}
US_YAHOO_ALL_EXCH = US_YAHOO_PRIMARY_EXCH | {"PCX", "BTS", "OBB", "PNK"}


def _assert_https(url: str) -> str:
    if not str(url).startswith("https://"):
        raise ValueError("Solo se permiten URLs HTTPS.")
    return url


def _sec_get_json(url: str, timeout: int = 12) -> dict[str, Any]:
    req = urllib.request.Request(_assert_https(url), headers=SEC_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _sec_get_bytes(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(_assert_https(url), headers=SEC_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def search_sec_13f_filers(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Busca otros fondos que presenten 13F-HR en SEC EFTS más allá del catálogo curado."""
    q_clean = (query or "").strip()
    if len(q_clean) < 3:
        return []
    url = (
        "https://efts.sec.gov/LATEST/search-index?q="
        + urllib.parse.quote(q_clean)
        + "&forms=13F-HR"
    )
    try:
        data = _sec_get_json(url, timeout=6)
    except Exception:
        return []

    hits = (data.get("hits") or {}).get("hits") or []
    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for h in hits:
        src = h.get("_source") or {}
        ciks = src.get("ciks") or []
        names = src.get("display_names") or []
        if not ciks:
            continue
        cik_padded = str(ciks[0]).zfill(10)
        if cik_padded in seen or cik_padded in GURUS_BY_CIK:
            continue
        seen.add(cik_padded)
        raw_name = str(names[0] if names else f"CIK {cik_padded}")
        clean_name = re.sub(r"\s*\(CIK\s*\d+\)\s*$", "", raw_name).strip()
        results.append({
            "cik": cik_padded,
            "fund_name": clean_name,
            "manager_name": "Presentante SEC 13F-HR",
            "category": "sec_search",
        })
        if len(results) >= limit:
            break
    return results


def list_gurus_directory(q: str = "", include_sec_search: bool = False) -> dict[str, Any]:
    """Devuelve el directorio categorizado en 4 estilos (GARP, Valor, Crecimiento agresivo, Otro)."""
    q_low = (q or "").strip().lower()
    if q_low:
        filtered = [
            g for g in GURUS_CATALOG
            if q_low in g["fund_name"].lower()
            or q_low in g["manager_name"].lower()
            or q_low in g["cik"]
        ]
    else:
        filtered = list(GURUS_CATALOG)

    grouped: dict[str, list[dict[str, Any]]] = {c["id"]: [] for c in GURU_CATEGORIES}
    for g in filtered:
        if g["category"] in grouped:
            grouped[g["category"]].append(dict(g))

    categories_out = [
        {
            **cat,
            "total": len(grouped[cat["id"]]),
            "items": grouped[cat["id"]],
        }
        for cat in GURU_CATEGORIES
    ]

    sec_matches: list[dict[str, Any]] = []
    if include_sec_search and len(q_low) >= 3:
        sec_matches = search_sec_13f_filers(q, limit=10)

    return {
        "categories": categories_out,
        "total_catalog": len(GURUS_CATALOG),
        "total_matched": len(filtered),
        "sec_matches": sec_matches,
    }


def _extract_all_13f_filings(submissions: dict[str, Any], max_quarters: int = 8) -> list[dict[str, str]]:
    """Extrae las presentaciones 13F-HR ordenadas de la más reciente a la más antigua."""
    recent = (submissions.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    accs = recent.get("accessionNumber") or []
    fdates = recent.get("filingDate") or []
    rdates = recent.get("reportDate") or []
    pdocs = recent.get("primaryDocument") or []

    by_report_date: dict[str, dict[str, str]] = {}
    for form, acc, fdate, rdate, pdoc in zip(forms, accs, fdates, rdates, pdocs):
        f_str = str(form or "").upper()
        if not f_str.startswith("13F-HR"):
            continue
        r_str = str(rdate or fdate or "")
        if not r_str:
            continue
        cand = {
            "form": f_str,
            "accession": str(acc or ""),
            "filing_date": str(fdate or ""),
            "report_date": r_str,
            "primary_doc": str(pdoc or ""),
        }
        prev = by_report_date.get(r_str)
        # Priorizar enmienda 13F-HR/A o fecha de presentación más reciente del mismo período
        if prev is None or cand["filing_date"] > prev["filing_date"] or (
            cand["filing_date"] == prev["filing_date"] and "/A" in cand["form"]
        ):
            by_report_date[r_str] = cand

    sorted_dates = sorted(by_report_date.keys(), reverse=True)[:max_quarters]
    return [by_report_date[d] for d in sorted_dates]


def _extract_latest_two_13f_filings(submissions: dict[str, Any]) -> tuple[dict[str, str] | None, dict[str, str] | None]:
    """Extrae la presentación 13F-HR más reciente y la del trimestre inmediatamente anterior."""
    ordered = _extract_all_13f_filings(submissions, max_quarters=2)
    latest = ordered[0] if len(ordered) >= 1 else None
    previous = ordered[1] if len(ordered) >= 2 else None
    return latest, previous


def _extract_13f_nt_redirect_cik(cik: str, submissions: dict[str, Any], latest_hr_date: str) -> str | None:
    """
    Si el fondo presentó un 13F-NT más reciente que su último 13F-HR y declara un único
    `otherManager` con CIK (reorganización 1-a-1, ej. Pershing Square -> Pershing Square Inc.),
    devuelve ese CIK destino para obtener la cartera 13F-HR vigente.
    """
    recent = (submissions.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    accs = recent.get("accessionNumber") or []
    rdates = recent.get("reportDate") or []
    pdocs = recent.get("primaryDocument") or []

    for form, acc, rdate, pdoc in zip(forms, accs, rdates, pdocs):
        if "13F-NT" not in str(form or "").upper():
            continue
        r_str = str(rdate or "")
        if latest_hr_date and r_str <= latest_hr_date:
            break
        if not acc or not pdoc:
            continue
        cik_num = str(int(cik))
        acc_nodash = str(acc).replace("-", "")
        pdoc_name = str(pdoc).split("/")[-1]
        url = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/{pdoc_name}"
        try:
            xml_bytes = _sec_get_bytes(url, timeout=10)
            root = ET.fromstring(xml_bytes)
            ciks_found: list[str] = []
            for elem in root.iter():
                tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                if tag == "otherManager":
                    mgr_cik = ""
                    for ch in elem:
                        c_tag = ch.tag.split("}")[-1] if "}" in ch.tag else ch.tag
                        if c_tag == "cik" and ch.text:
                            mgr_cik = ch.text.strip().zfill(10)
                    if mgr_cik and mgr_cik != cik:
                        ciks_found.append(mgr_cik)
            unique_ciks = list(dict.fromkeys(ciks_found))
            if len(unique_ciks) == 1:
                return unique_ciks[0]
        except Exception:
            return None
        break
    return None


def _find_13f_infotable_xml_url(cik: str, accession: str, primary_doc: str = "") -> str | None:
    """Ubica el XML de la tabla de posiciones (infotable.xml) dentro del índice del filing SEC."""
    cik_num = str(int(cik))
    acc_nodash = accession.replace("-", "")
    base_dir = f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}"
    idx_url = f"{base_dir}/index.json"
    idx_data = _sec_get_json(idx_url, timeout=12)
    items = (idx_data.get("directory") or {}).get("item") or []

    pdoc_base = primary_doc.split("/")[-1].lower() if primary_doc else ""
    xml_candidates: list[str] = []
    for it in items:
        name = str(it.get("name") or "")
        low = name.lower()
        if not low.endswith(".xml"):
            continue
        if low == pdoc_base or "primary_doc" in low:
            continue
        if "infotable" in low or "13f" in low:
            return f"{base_dir}/{name}"
        xml_candidates.append(name)

    if xml_candidates:
        return f"{base_dir}/{xml_candidates[0]}"
    return None


def parse_13f_infotable_xml(xml_bytes: bytes, filing_date: str = "") -> list[dict[str, Any]]:
    """
    Parsea un XML 13F-HR (`infotable.xml`) manejando namespaces y normalizando
    automáticamente la escala de `value` (miles USD pre-2023 vs USD exactos post-2023),
    consolidando filas repetidas por (CUSIP, putCall).
    """
    root = ET.fromstring(xml_bytes)
    raw_rows: list[dict[str, Any]] = []

    for elem in root.iter():
        tag_name = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
        if tag_name != "infoTable":
            continue

        def _txt(child_name: str) -> str:
            for ch in elem.iter():
                c_tag = ch.tag.split("}")[-1] if "}" in ch.tag else ch.tag
                if c_tag == child_name and ch.text:
                    return ch.text.strip()
            return ""

        cusip = _txt("cusip").upper()
        if not cusip:
            continue
        issuer = _txt("nameOfIssuer")
        title_class = _txt("titleOfClass")
        put_call = _txt("putCall").capitalize()  # Call | Put | ""
        try:
            val_num = float(_txt("value") or 0.0)
        except ValueError:
            val_num = 0.0
        try:
            shares_num = float(_txt("sshPrnamt") or 0.0)
        except ValueError:
            shares_num = 0.0
        sh_type = _txt("sshPrnamtType").upper() or "SH"

        raw_rows.append({
            "cusip": cusip,
            "issuer_name": issuer,
            "title_of_class": title_class,
            "put_call": put_call,
            "raw_value": val_num,
            "shares": shares_num,
            "shares_type": sh_type,
        })

    if not raw_rows:
        return []

    # Detección de escala: pre-2023-01-03 SEC usaba miles USD; post-2023 USD exactos.
    # Sanity check adicional por precio implícito promedio (< $0.50 indica reporte en miles).
    total_raw_val = sum(r["raw_value"] for r in raw_rows)
    total_sh = sum(r["shares"] for r in raw_rows if r["shares_type"] == "SH")
    avg_implied_px = (total_raw_val / total_sh) if total_sh > 0 else 0.0
    is_thousands = (bool(filing_date) and filing_date < "2023-01-03") or (0.0 < avg_implied_px < 0.50)
    mult = 1000.0 if is_thousands else 1.0

    consolidated: dict[tuple[str, str], dict[str, Any]] = {}
    for r in raw_rows:
        key = (r["cusip"], r["put_call"])
        val_usd = round(r["raw_value"] * mult, 2)
        if key not in consolidated:
            consolidated[key] = {
                "cusip": r["cusip"],
                "issuer_name": r["issuer_name"],
                "title_of_class": r["title_of_class"],
                "put_call": r["put_call"],
                "value_usd": val_usd,
                "shares": r["shares"],
                "shares_type": r["shares_type"],
            }
        else:
            consolidated[key]["value_usd"] = round(consolidated[key]["value_usd"] + val_usd, 2)
            consolidated[key]["shares"] += r["shares"]

    return list(consolidated.values())


def _yahoo_search_us_ticker(issuer_name: str) -> tuple[str | None, str | None]:
    """Busca un ticker primario en bolsas de EE. UU. usando el nombre del emisor cuando OpenFIGI falla o devuelve bolsa extranjera."""
    clean = re.sub(r"\b(INC|CORP|CORPORATION|CO|LTD|LIMITED|PLC|LP|LLC|NV|SA|SPA|AG|HOLDINGS|HLDGS|GROUP|GRP|NEW|CL\s*[A-Z])\b\.?", " ", issuer_name.upper())
    clean = re.sub(r"\s+", " ", clean).strip()
    if len(clean) < 2:
        clean = issuer_name.strip()
    if not clean:
        return None, None
    url = (
        "https://query1.finance.yahoo.com/v1/finance/search?q="
        + urllib.parse.quote(clean)
        + "&quotesCount=8&newsCount=0"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None, None

    issuer_tokens = {w for w in re.findall(r"[A-Z0-9]+", issuer_name.upper()) if len(w) >= 3}
    quotes = [
        q for q in (data.get("quotes") or [])
        if str(q.get("quoteType") or "").upper() in ("EQUITY", "ETF")
        and str(q.get("exchange") or "").upper() in US_YAHOO_ALL_EXCH
        and q.get("symbol")
    ]
    if not quotes:
        return None, None

    # Priorizar bolsas primarias (NYSE/NASDAQ/AMEX) y coincidencia por nombre
    def _rank(q: dict[str, Any]) -> tuple[int, int]:
        ex = str(q.get("exchange") or "").upper()
        name_txt = f"{q.get('shortname') or ''} {q.get('longname') or ''}".upper()
        q_tokens = set(re.findall(r"[A-Z0-9]+", name_txt))
        overlap = len(issuer_tokens & q_tokens)
        is_primary = 1 if ex in US_YAHOO_PRIMARY_EXCH else 0
        return (1 if overlap > 0 else 0, is_primary)

    quotes.sort(key=_rank, reverse=True)
    best = quotes[0]
    if _rank(best)[0] == 0 and issuer_tokens:
        return None, None
    return str(best["symbol"]).strip().upper(), str(best.get("exchange") or "").strip().upper() or None


def resolve_cusips_to_tickers(
    cusips: list[str],
    db: Session,
    max_openfigi: int = 80,
    issuer_names: dict[str, str] | None = None,
) -> dict[str, dict[str, str | None]]:
    """Resuelve CUSIP -> Ticker US usando caché DB (`CusipTickerMap`), OpenFIGI (prioridad US) y fallback Yahoo por emisor."""
    unique = [c.strip().upper() for c in dict.fromkeys(cusips) if c and c.strip()]
    if not unique:
        return {}

    valid_cached_exch = US_FIGI_EXCH | US_YAHOO_ALL_EXCH
    out: dict[str, dict[str, str | None]] = {}
    rows = db.query(CusipTickerMap).filter(CusipTickerMap.cusip.in_(unique)).all()
    for row in rows:
        ex_up = str(row.exchange or "").strip().upper()
        if row.ticker and (not ex_up or ex_up in valid_cached_exch):
            out[str(row.cusip)] = {
                "ticker": row.ticker,
                "exchange": row.exchange,
                "issuer_name": row.issuer_name,
            }

    missing = [c for c in unique if c not in out][:max_openfigi]
    if not missing:
        return out

    # OpenFIGI permite 10 items por request sin API key
    to_save: list[dict[str, Any]] = []
    for i in range(0, len(missing), 10):
        batch = missing[i : i + 10]
        payload = [{"idType": "ID_CUSIP", "idValue": c} for c in batch]
        try:
            req = urllib.request.Request(
                "https://api.openfigi.com/v3/mapping",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": SEC_HEADERS["User-Agent"]},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                res_list = json.loads(resp.read().decode("utf-8"))
            for cusip_val, item in zip(batch, res_list):
                data_arr = item.get("data") if isinstance(item, dict) else None
                ticker_val = None
                exch_val = None
                name_val = None
                if isinstance(data_arr, list) and data_arr:
                    chosen = next(
                        (
                            d for d in data_arr
                            if str(d.get("exchCode") or "").upper() in US_FIGI_EXCH
                            and str(d.get("securityType") or "").lower() in ("common stock", "adr", "ny reg shrs", "etp", "reit")
                        ),
                        next(
                            (d for d in data_arr if str(d.get("exchCode") or "").upper() in US_FIGI_EXCH),
                            None,
                        ),
                    )
                    if chosen:
                        ticker_val = str(chosen.get("ticker") or "").strip().upper() or None
                        exch_val = str(chosen.get("exchCode") or "").strip() or None
                        name_val = str(chosen.get("name") or "").strip() or None
                out[cusip_val] = {"ticker": ticker_val, "exchange": exch_val, "issuer_name": name_val}
                if ticker_val:
                    to_save.append({
                        "cusip": cusip_val,
                        "ticker": ticker_val,
                        "exchange": exch_val,
                        "issuer_name": name_val,
                    })
        except Exception:
            break
        if i + 10 < len(missing):
            time.sleep(0.15)

    # Fallback Yahoo Finance por nombre de emisor para CINS/CUSIP extranjeros que cotizan en EE. UU. (ej. G*, H*)
    if issuer_names:
        yahoo_lookups = 0
        for cusip_val in missing:
            if yahoo_lookups >= 25:
                break
            cur = out.get(cusip_val) or {}
            if cur.get("ticker"):
                continue
            iss = issuer_names.get(cusip_val)
            if not iss:
                continue
            yahoo_lookups += 1
            y_ticker, y_exch = _yahoo_search_us_ticker(iss)
            if y_ticker:
                out[cusip_val] = {"ticker": y_ticker, "exchange": y_exch, "issuer_name": iss}
                to_save.append({
                    "cusip": cusip_val,
                    "ticker": y_ticker,
                    "exchange": y_exch,
                    "issuer_name": iss,
                })

    if to_save:
        try:
            now = datetime.utcnow()
            insert_fn = sqlite_insert if is_sqlite else pg_insert
            for rec in to_save:
                stmt = insert_fn(CusipTickerMap).values(**rec, updated_at=now)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["cusip"],
                    set_={"ticker": rec["ticker"], "exchange": rec["exchange"], "issuer_name": rec["issuer_name"], "updated_at": now},
                )
                db.execute(stmt)
            db.commit()
        except Exception:
            db.rollback()

    return out


def compute_qoq_holdings(
    curr_rows: list[dict[str, Any]],
    prev_rows: list[dict[str, Any]],
    cusip_map: dict[str, dict[str, str | None]] | None = None,
) -> dict[str, Any]:
    """Calcula pesos en cartera y variación QoQ (nuevas compras, aumentos, reducciones y salidas)."""
    cmap = cusip_map or {}
    total_curr_val = sum(r["value_usd"] for r in curr_rows) or 0.0
    total_prev_val = sum(r["value_usd"] for r in prev_rows) or 0.0

    prev_by_key = {(r["cusip"], r["put_call"]): r for r in prev_rows}
    curr_keys = set()

    holdings: list[dict[str, Any]] = []
    counts = {"new": 0, "add": 0, "trim": 0, "hold": 0, "exit": 0}

    for r in sorted(curr_rows, key=lambda x: x["value_usd"], reverse=True):
        key = (r["cusip"], r["put_call"])
        curr_keys.add(key)
        prev = prev_by_key.get(key)
        prev_sh = float(prev["shares"]) if prev else 0.0
        prev_val = float(prev["value_usd"]) if prev else 0.0
        curr_sh = float(r["shares"])
        curr_val = float(r["value_usd"])

        if prev is None or prev_sh == 0.0:
            action = "new"
            sh_delta = curr_sh
            sh_delta_pct = None
        elif curr_sh > prev_sh:
            action = "add"
            sh_delta = curr_sh - prev_sh
            sh_delta_pct = round(((curr_sh / prev_sh) - 1.0) * 100.0, 2)
        elif curr_sh < prev_sh:
            action = "trim"
            sh_delta = curr_sh - prev_sh
            sh_delta_pct = round(((curr_sh / prev_sh) - 1.0) * 100.0, 2)
        else:
            action = "hold"
            sh_delta = 0.0
            sh_delta_pct = 0.0

        counts[action] += 1
        weight_pct = round((curr_val / total_curr_val) * 100.0, 2) if total_curr_val > 0 else 0.0
        prev_weight_pct = round((prev_val / total_prev_val) * 100.0, 2) if (prev and total_prev_val > 0) else 0.0
        c_info = cmap.get(r["cusip"], {})

        holdings.append({
            "cusip": r["cusip"],
            "ticker": c_info.get("ticker"),
            "issuer_name": r["issuer_name"],
            "title_of_class": r["title_of_class"],
            "put_call": r["put_call"],
            "shares": round(curr_sh, 2),
            "prev_shares": round(prev_sh, 2),
            "shares_delta": round(sh_delta, 2),
            "shares_delta_pct": sh_delta_pct,
            "value_usd": round(curr_val, 2),
            "value_delta_usd": round(curr_val - prev_val, 2),
            "weight_pct": weight_pct,
            "weight_delta_pp": round(weight_pct - prev_weight_pct, 2),
            "action": action,
        })

    exits: list[dict[str, Any]] = []
    for key, prev in sorted(prev_by_key.items(), key=lambda kv: kv[1]["value_usd"], reverse=True):
        if key in curr_keys:
            continue
        counts["exit"] += 1
        prev_val = float(prev["value_usd"])
        prev_sh = float(prev["shares"])
        prev_w = round((prev_val / total_prev_val) * 100.0, 2) if total_prev_val > 0 else 0.0
        c_info = cmap.get(prev["cusip"], {})
        exits.append({
            "cusip": prev["cusip"],
            "ticker": c_info.get("ticker"),
            "issuer_name": prev["issuer_name"],
            "title_of_class": prev["title_of_class"],
            "put_call": prev["put_call"],
            "shares": 0.0,
            "prev_shares": round(prev_sh, 2),
            "shares_delta": round(-prev_sh, 2),
            "shares_delta_pct": -100.0,
            "value_usd": 0.0,
            "value_delta_usd": round(-prev_val, 2),
            "weight_pct": 0.0,
            "prev_weight_pct": prev_w,
            "action": "exit",
        })

    top10_weight = round(sum(h["weight_pct"] for h in holdings[:10]), 2)
    return {
        "total_value_usd": round(total_curr_val, 2),
        "prev_total_value_usd": round(total_prev_val, 2),
        "holdings_count": len(holdings),
        "top10_concentration_pct": top10_weight,
        "activity_counts": counts,
        "holdings": holdings,
        "exits": exits,
    }


def _enrich_shares_out_pct(holdings: list[dict[str, Any]], db: Session) -> None:
    """Agrega % de acciones en circulación usando CompanyMarketCache local (sin llamadas externas extra)."""
    tickers = list({str(h.get("ticker") or "").upper() for h in holdings if h.get("ticker") and not h.get("put_call")})
    if not tickers:
        return
    try:
        rows = db.query(CompanyMarketCache).filter(CompanyMarketCache.ticker.in_(tickers)).all()
    except Exception:
        return
    shares_by_ticker: dict[str, float] = {}
    for row in rows:
        md = row.market_data if isinstance(row.market_data, dict) else {}
        sh_mm = md.get("shares_mm")
        if sh_mm and float(sh_mm) > 0:
            shares_by_ticker[str(row.ticker).upper()] = float(sh_mm) * 1_000_000.0
    for h in holdings:
        tk = str(h.get("ticker") or "").upper()
        tot_sh = shares_by_ticker.get(tk)
        if tot_sh and tot_sh > 0 and h.get("shares") and not h.get("put_call"):
            h["shares_out_pct"] = round((float(h["shares"]) / tot_sh) * 100.0, 2)


def _auto_heal_cached_payload(payload: dict[str, Any], db: Session) -> bool:
    """Resuelve CUSIPs sin ticker en el top 25 de un caché antiguo (ej. G*/H* antes del fallback Yahoo)."""
    holdings = payload.get("holdings") or []
    unresolved = [h for h in holdings[:25] if not h.get("ticker") and h.get("cusip")]
    if not unresolved:
        return False
    cusips = [h["cusip"] for h in unresolved]
    issuer_names = {h["cusip"]: h["issuer_name"] for h in unresolved if h.get("issuer_name")}
    cmap = resolve_cusips_to_tickers(cusips, db, max_openfigi=len(cusips), issuer_names=issuer_names)
    changed = False
    for h in holdings + (payload.get("exits") or []):
        info = cmap.get(h.get("cusip") or "")
        if info and info.get("ticker") and h.get("ticker") != info["ticker"]:
            h["ticker"] = info["ticker"]
            changed = True
    return changed


def get_guru_portfolio(
    cik: str,
    db: Session,
    force_refresh: bool = False,
    report_date: str | None = None,
) -> dict[str, Any]:
    """
    Obtiene la cartera 13F-HR más reciente (o de un trimestre histórico específico) y su comparativa QoQ.
    Usa caché en DB con chequeo inteligente de nuevo `accessionNumber` cada 24h y fallback stale-while-error.
    """
    cik_padded = str(cik).strip().zfill(10)
    catalog_meta = GURUS_BY_CIK.get(cik_padded)
    now = datetime.utcnow()
    req_quarter = (report_date or "").strip()[:10] or None

    cached = db.query(GuruPortfolioCache).filter(GuruPortfolioCache.cik == cik_padded).first()
    if (
        not req_quarter
        and cached is not None
        and isinstance(cached.payload, dict)
    ):
        ttl = GURU_CHECK_TTL
        if cached.report_date:
            try:
                rep_dt = datetime.strptime(cached.report_date[:10], "%Y-%m-%d").date()
                if (now.date() - rep_dt).days > 105:
                    ttl = timedelta(hours=1)
            except ValueError:
                pass
        if not force_refresh and cached.last_checked and (now - cached.last_checked) < ttl:
            payload_out = dict(cached.payload)
            if _auto_heal_cached_payload(payload_out, db):
                _enrich_shares_out_pct(payload_out.get("holdings") or [], db)
                try:
                    cached.payload = payload_out
                    db.commit()
                except Exception:
                    db.rollback()
            return payload_out

    try:
        submissions = _sec_get_json(f"https://data.sec.gov/submissions/CIK{cik_padded}.json", timeout=12)
        all_filings = _extract_all_13f_filings(submissions, max_quarters=8)
        latest_f = all_filings[0] if len(all_filings) >= 1 else None
        prev_f = all_filings[1] if len(all_filings) >= 2 else None
        effective_cik = cik_padded

        redirect_cik = _extract_13f_nt_redirect_cik(
            cik_padded, submissions, latest_f["report_date"] if latest_f else ""
        )
        if redirect_cik and redirect_cik != cik_padded:
            redir_sub = _sec_get_json(f"https://data.sec.gov/submissions/CIK{redirect_cik}.json", timeout=12)
            r_all = _extract_all_13f_filings(redir_sub, max_quarters=8)
            r_latest = r_all[0] if len(r_all) >= 1 else None
            if r_latest and (not latest_f or r_latest["report_date"] > latest_f["report_date"]):
                all_filings = r_all
                latest_f = r_all[0]
                prev_f = r_all[1] if len(r_all) >= 2 else None
                effective_cik = redirect_cik

        if not latest_f:
            raise ValueError(f"El CIK {cik_padded} no registra formularios 13F-HR recientes en SEC EDGAR.")

        available_quarters = [
            {"report_date": f["report_date"], "filing_date": f["filing_date"], "form": f["form"]}
            for f in all_filings
        ]

        is_historical_req = bool(req_quarter and req_quarter != latest_f["report_date"])
        if is_historical_req:
            idx = next((i for i, f in enumerate(all_filings) if f["report_date"] == req_quarter), None)
            if idx is None:
                raise ValueError(f"No se encontró presentación 13F-HR para el período {req_quarter}.")
            latest_f = all_filings[idx]
            prev_f = all_filings[idx + 1] if (idx + 1) < len(all_filings) else None

        # Si el último accessionNumber no cambió respecto al caché, solo renovamos last_checked
        if (
            not is_historical_req
            and not force_refresh
            and cached is not None
            and isinstance(cached.payload, dict)
            and cached.latest_accession == latest_f["accession"]
            and cached.payload.get("available_quarters")
        ):
            cached.last_checked = now
            db.commit()
            return cached.payload

        latest_xml_url = _find_13f_infotable_xml_url(effective_cik, latest_f["accession"], latest_f["primary_doc"])
        if not latest_xml_url:
            raise ValueError(f"No se encontró infotable XML para la presentación {latest_f['accession']}.")

        latest_rows = parse_13f_infotable_xml(_sec_get_bytes(latest_xml_url), latest_f["filing_date"])

        prev_rows: list[dict[str, Any]] = []
        if prev_f:
            prev_xml_url = _find_13f_infotable_xml_url(effective_cik, prev_f["accession"], prev_f["primary_doc"])
            if prev_xml_url:
                prev_rows = parse_13f_infotable_xml(_sec_get_bytes(prev_xml_url), prev_f["filing_date"])

        # Resolver tickers priorizando los CUSIPs más grandes
        top_cusips = [r["cusip"] for r in sorted(latest_rows, key=lambda x: x["value_usd"], reverse=True)[:80]]
        top_cusips += [r["cusip"] for r in sorted(prev_rows, key=lambda x: x["value_usd"], reverse=True)[:30]]
        issuer_names = {r["cusip"]: r["issuer_name"] for r in (prev_rows + latest_rows) if r.get("issuer_name")}
        cusip_map = resolve_cusips_to_tickers(top_cusips, db, issuer_names=issuer_names)

        computed = compute_qoq_holdings(latest_rows, prev_rows, cusip_map=cusip_map)
        _enrich_shares_out_pct(computed.get("holdings") or [], db)
        sec_entity_name = str(submissions.get("name") or "").strip()

        payload: dict[str, Any] = {
            "cik": cik_padded,
            "fund_name": catalog_meta["fund_name"] if catalog_meta else (sec_entity_name or f"CIK {cik_padded}"),
            "manager_name": catalog_meta["manager_name"] if catalog_meta else "Presentante institucional SEC 13F-HR",
            "category": catalog_meta["category"] if catalog_meta else "sec_search",
            "sec_entity_name": sec_entity_name,
            "latest_filing": latest_f,
            "previous_filing": prev_f,
            "available_quarters": available_quarters,
            "stale": False,
            "last_checked": now.isoformat() + "Z",
            **computed,
        }

        if not is_historical_req:
            try:
                insert_fn = sqlite_insert if is_sqlite else pg_insert
                stmt = insert_fn(GuruPortfolioCache).values(
                    cik=cik_padded,
                    fund_name=payload["fund_name"],
                    latest_accession=latest_f["accession"],
                    report_date=latest_f["report_date"],
                    prev_report_date=prev_f["report_date"] if prev_f else None,
                    payload=payload,
                    last_checked=now,
                    last_updated=now,
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["cik"],
                    set_={
                        "fund_name": payload["fund_name"],
                        "latest_accession": latest_f["accession"],
                        "report_date": latest_f["report_date"],
                        "prev_report_date": prev_f["report_date"] if prev_f else None,
                        "payload": payload,
                        "last_checked": now,
                        "last_updated": now,
                    },
                )
                db.execute(stmt)
                db.commit()
            except Exception:
                db.rollback()

        return payload

    except Exception as exc:
        if cached is not None and isinstance(cached.payload, dict):
            return {**cached.payload, "stale": True, "stale_reason": str(exc)}
        raise
