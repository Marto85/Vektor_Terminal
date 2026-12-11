import math
from datetime import datetime, timedelta, timezone
from typing import Any
import pandas as pd
import yfinance as yf
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from app.models.database import CompanyData, is_sqlite
from app.core.row_cache import CompressedRowCache
from app.core.sec_client import get_cik_from_ticker, get_company_facts

# Caché de 7 días para no sobrecargar las APIs
CACHE_DAYS = 7

YF_ANNUAL_MAP: dict[str, dict[str, list[str]]] = {
    "Cuenta de Resultados": {
        "Ingresos Totales": ["Total Revenue", "Operating Revenue"],
        "Coste de los bienes vendidos": ["Cost Of Revenue", "Reconciled Cost Of Revenue"],
        "Beneficio Bruto": ["Gross Profit"],
        "Gastos de Venta, Generales y Administrativos": ["Selling General And Administration"],
        "Investigación y Desarrollo": ["Research And Development"],
        "Gastos Operativos Totales": ["Operating Expense"],
        "Beneficio Operativo": ["Operating Income", "EBIT"],
        "Ingresos por Intereses": ["Interest Income", "Interest Income Non Operating"],
        "Gastos por Intereses": ["Interest Expense", "Interest Expense Non Operating"],
        "Beneficio antes de Impuestos": ["Pretax Income"],
        "Gasto por Impuesto a las Ganancias": ["Tax Provision"],
        "Beneficio Neto": ["Net Income", "Net Income Common Stockholders"],
        "BPA Básico": ["Basic EPS"],
        "BPA Diluido": ["Diluted EPS"],
        "Acciones en Circulación (Básicas)": ["Basic Average Shares"],
        "Acciones en Circulación (Diluidas)": ["Diluted Average Shares"],
    },
    "Balance de Situación": {
        "Efectivo y equivalentes": ["Cash And Cash Equivalents"],
        "Inversiones a corto plazo": ["Other Short Term Investments"],
        "Cuentas por cobrar": ["Accounts Receivable", "Receivables"],
        "Inventario": ["Inventory"],
        "Total activo corriente": ["Current Assets"],
        "Inmovilizado material neto (PP&E)": ["Net PPE"],
        "Fondo de comercio": ["Goodwill"],
        "Activos intangibles": ["Other Intangible Assets", "Goodwill And Other Intangible Assets"],
        "Total activo no corriente": ["Total Non Current Assets"],
        "Total activo": ["Total Assets"],
        "Cuentas por pagar": ["Accounts Payable"],
        "Deuda a corto plazo": ["Current Debt", "Current Debt And Capital Lease Obligation"],
        "Total pasivo corriente": ["Current Liabilities"],
        "Deuda a largo plazo": ["Long Term Debt", "Long Term Debt And Capital Lease Obligation"],
        "Total pasivo no corriente": ["Total Non Current Liabilities Net Minority Interest"],
        "Total pasivo": ["Total Liabilities Net Minority Interest"],
        "Capital social": ["Common Stock", "Capital Stock"],
        "Ganancias retenidas": ["Retained Earnings"],
        "Patrimonio neto": ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"],
    },
    "Estado de Flujo de Efectivo": {
        "Beneficio Neto (Flujo)": ["Net Income", "Net Income From Continuing Operations"],
        "Depreciación y Amortización": ["Depreciation And Amortization", "Reconciled Depreciation"],
        "Depreciación y Amortización (CFO)": ["Depreciation And Amortization", "Reconciled Depreciation"],
        "Compensación basada en acciones": ["Stock Based Compensation"],
        "Cambios en el capital de trabajo": ["Change In Working Capital"],
        "Efectivo de Operaciones (CFO)": ["Operating Cash Flow"],
        "Gastos de capital (CapEx)": ["Capital Expenditure"],
        "Pago de dividendos": ["Cash Dividends Paid"],
        "Recompra de acciones": ["Repurchase Of Capital Stock"],
        "Efectivo de Inversión (CFI)": ["Investing Cash Flow"],
        "Efectivo de Financiación (CFF)": ["Financing Cash Flow"],
        "Flujo de caja libre (FCF)": ["Free Cash Flow"],
    },
}

POSITIVE_OUTFLOW_METRICS = {
    "Gastos de capital (CapEx)",
    "Pago de dividendos",
    "Recompra de acciones",
}


def _extract_yf_statements_fallback(ticker_upper: str) -> dict[str, Any]:
    """
    Descarga los estados anuales y trimestrales normalizados desde yfinance
    y los serializa por categoría/métrica/período en millones (salvo BPA)
    para almacenarlos dentro de CompanyData en Neon/SQLite.
    """
    tk = yf.Ticker(ticker_upper)

    def parse_dfs(inc_df: Any, bal_df: Any, cf_df: Any, is_quarterly: bool) -> dict[str, dict[str, float]]:
        dfs = [df for df in (inc_df, bal_df, cf_df) if isinstance(df, pd.DataFrame) and not df.empty]
        if not dfs:
            return {}

        out: dict[str, dict[str, float]] = {}
        out_by_date: dict[str, dict[str, float]] = {}

        for _cat, metrics_map in YF_ANNUAL_MAP.items():
            for std_metric, yf_keys in metrics_map.items():
                out.setdefault(std_metric, {})
                out_by_date.setdefault(std_metric, {})
                for df in dfs:
                    matched_row: Any = None
                    for k in yf_keys:
                        if k in df.index:
                            loc_res = df.loc[k]
                            matched_row = loc_res.iloc[0] if isinstance(loc_res, pd.DataFrame) else loc_res
                            break
                    if matched_row is None:
                        continue

                    for col in df.columns:
                        raw_v: Any = matched_row[col]
                        if isinstance(raw_v, pd.Series):
                            raw_v = raw_v.iloc[0] if not raw_v.empty else None
                        if raw_v is None or pd.isna(raw_v):
                            continue
                        try:
                            val = float(raw_v)
                            if math.isnan(val) or math.isinf(val):
                                continue
                        except (TypeError, ValueError):
                            continue

                        if "BPA" not in std_metric:
                            val = val / 1_000_000.0
                        if std_metric in POSITIVE_OUTFLOW_METRICS:
                            val = abs(val)

                        dt = pd.to_datetime(col)
                        if is_quarterly:
                            q_num = (dt.month - 1) // 3 + 1
                            p_key = f"{dt.year}-Q{q_num}"
                            d_key = dt.strftime("%Y-%m-%d")
                            if d_key not in out_by_date[std_metric] or out_by_date[std_metric][d_key] == 0.0:
                                out_by_date[std_metric][d_key] = round(val, 4)
                        else:
                            p_key = str(dt.year)

                        if p_key not in out[std_metric] or out[std_metric][p_key] == 0.0:
                            out[std_metric][p_key] = round(val, 4)

        return out, out_by_date

    try:
        annual_fb, _ = parse_dfs(tk.income_stmt, tk.balance_sheet, tk.cashflow, is_quarterly=False)
    except Exception:
        annual_fb = {}

    try:
        quarterly_fb, quarterly_by_date = parse_dfs(
            tk.quarterly_income_stmt, tk.quarterly_balance_sheet, tk.quarterly_cashflow, is_quarterly=True
        )
    except Exception:
        quarterly_fb = {}
        quarterly_by_date = {}

    try:
        fin_curr = str((tk.info or {}).get("financialCurrency") or "").strip().upper()
    except Exception:
        fin_curr = ""

    splits_map: dict[str, float] = {}
    try:
        sp = tk.splits
        if sp is not None and not sp.empty:
            sp_idx = pd.to_datetime(sp.index).tz_localize(None)
            for dt_s, ratio in zip(sp_idx, sp.values):
                if float(ratio) > 0:
                    splits_map[dt_s.strftime("%Y-%m-%d")] = float(ratio)
    except Exception:
        splits_map = {}

    return {
        "currency": fin_curr,
        "annual": annual_fb,
        "quarterly": quarterly_fb,
        "quarterly_by_date": quarterly_by_date,
        "splits": splits_map,
    }


def _compact_sec_companyfacts(raw_facts: dict[str, Any]) -> dict[str, Any]:
    """
    Reduce el tamaño de SEC companyfacts conservando únicamente metadatos clave,
    taxonomía `dei` y los conceptos XBRL realmente utilizados por `financial_parser`.
    """
    if not isinstance(raw_facts, dict) or not raw_facts:
        return {}

    from app.services.financial_parser import SUPPORTED_XBRL_TAGS

    compacted: dict[str, Any] = {}
    for meta_key in ("cik", "entityName", "sic", "sicDescription"):
        if meta_key in raw_facts and raw_facts[meta_key] is not None:
            compacted[meta_key] = raw_facts[meta_key]

    facts_in = raw_facts.get("facts")
    if isinstance(facts_in, dict):
        facts_out: dict[str, Any] = {}
        if isinstance(facts_in.get("dei"), dict):
            facts_out["dei"] = facts_in["dei"]
        for tax in ("us-gaap", "ifrs-full"):
            tax_dict = facts_in.get(tax)
            if isinstance(tax_dict, dict):
                filtered_tax = {
                    tag: payload
                    for tag, payload in tax_dict.items()
                    if tag in SUPPORTED_XBRL_TAGS
                }
                if filtered_tax:
                    facts_out[tax] = filtered_tax
        if facts_out:
            compacted["facts"] = facts_out

    return compacted


# Caché L1 (en proceso) de `company_data.raw_facts`: evita descargar de Neon el JSON completo
# (varios MB por emisor) en cada endpoint. Se valida contra `last_updated`, por lo que nunca sirve datos viejos.
_RAW_FACTS_L1 = CompressedRowCache("raw_facts")
_PARSED_SUMMARY_L1 = CompressedRowCache("parsed_summary", max_bytes=8 * 1024 * 1024)
PARSED_SUMMARY_SCHEMA_VERSION = 1


def _build_parsed_summary(raw_facts: dict[str, Any]) -> dict[str, Any]:
    """Extrae un resumen liviano (~20-40 KB) con metadata y métricas ya parseadas."""
    from app.services.financial_parser import (
        detect_reporting_currency,
        extract_annual_metrics,
        extract_quarterly_metrics,
        is_foreign_adr_filer,
    )

    try:
        annual_metrics = extract_annual_metrics(raw_facts)
    except Exception:
        annual_metrics = []
    try:
        quarterly_metrics = extract_quarterly_metrics(raw_facts)
    except Exception:
        quarterly_metrics = []

    raw_sic = raw_facts.get("sic")
    return {
        "schema_version": PARSED_SUMMARY_SCHEMA_VERSION,
        "cik": str(raw_facts.get("cik") or "").strip(),
        "entity_name": str(raw_facts.get("entityName") or "").strip(),
        "sic": str(raw_sic).strip() if raw_sic is not None else "",
        "sic_description": str(raw_facts.get("sicDescription") or "").strip(),
        "reporting_currency": detect_reporting_currency(raw_facts),
        "is_foreign_adr": is_foreign_adr_filer(raw_facts),
        "annual_metrics": annual_metrics,
        "quarterly_metrics": quarterly_metrics,
    }


def _persist_parsed_summary(db: Session, ticker_upper: str, summary: dict[str, Any]) -> None:
    try:
        db.query(CompanyData).filter(CompanyData.ticker == ticker_upper).update(
            {"parsed_summary": summary}, synchronize_session=False
        )
        db.commit()
    except Exception:
        db.rollback()


def _l1_key(db: Session, ticker_upper: str) -> str:
    return f"{id(db.get_bind())}:{ticker_upper}"


def _has_modern_fallback(raw_facts: Any) -> bool:
    if not isinstance(raw_facts, dict) or "_yf_fallback" not in raw_facts:
        return False
    yf_fb = raw_facts.get("_yf_fallback")
    return isinstance(yf_fb, dict) and "quarterly_by_date" in yf_fb and "splits" in yf_fb


def peek_company_cik(ticker: str, db: Session) -> str | None:
    """Lee solo la columna `cik` (unos bytes) sin descargar el JSON `raw_facts`."""
    row = db.query(CompanyData.cik).filter(CompanyData.ticker == ticker.upper()).first()
    return row[0] if row and row[0] else None


def peek_company_meta(ticker: str, db: Session) -> dict[str, Any] | None:
    """Lee metadata liviana (`cik`, `entity_name`, `sic`, `sic_description`, `reporting_currency`)
    desde `parsed_summary` (unos KB) sin descargar `raw_facts` cuando está disponible.
    """
    ticker_upper = ticker.upper()
    meta_row = (
        db.query(CompanyData.cik, CompanyData.last_updated, CompanyData.parsed_summary)
        .filter(CompanyData.ticker == ticker_upper)
        .first()
    )
    if meta_row is None:
        return None
    cik_col, stamp, summary = meta_row[0], meta_row[1], meta_row[2]
    key = _l1_key(db, ticker_upper)
    if isinstance(summary, dict) and summary.get("schema_version") == PARSED_SUMMARY_SCHEMA_VERSION:
        if stamp is not None:
            _PARSED_SUMMARY_L1.put(key, stamp, summary)
        out = dict(summary)
        if cik_col and not out.get("cik"):
            out["cik"] = str(cik_col)
        return out

    raw_facts = peek_raw_facts(ticker_upper, db)
    if not isinstance(raw_facts, dict):
        return {"cik": cik_col} if cik_col else None
    built = _build_parsed_summary(raw_facts)
    if cik_col and not built.get("cik"):
        built["cik"] = str(cik_col)
    if stamp is not None:
        _PARSED_SUMMARY_L1.put(key, stamp, built)
    _persist_parsed_summary(db, ticker_upper, built)
    return built


def get_parsed_financials(ticker: str, db: Session) -> dict[str, Any]:
    """Devuelve `parsed_summary` (métricas anuales/trimestrales + metadata) leyendo solo ~25 KB en frío."""
    ticker_upper = ticker.upper()
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    meta_row = (
        db.query(CompanyData.last_updated)
        .filter(CompanyData.ticker == ticker_upper)
        .first()
    )
    key = _l1_key(db, ticker_upper)
    if meta_row is not None and meta_row[0] is not None and (now_utc - meta_row[0]) < timedelta(days=CACHE_DAYS):
        hit = _PARSED_SUMMARY_L1.get(key, meta_row[0])
        if isinstance(hit, dict) and hit.get("schema_version") == PARSED_SUMMARY_SCHEMA_VERSION:
            return hit
        ps_row = (
            db.query(CompanyData.parsed_summary)
            .filter(CompanyData.ticker == ticker_upper)
            .first()
        )
        ps = ps_row[0] if ps_row else None
        if isinstance(ps, dict) and ps.get("schema_version") == PARSED_SUMMARY_SCHEMA_VERSION and ps.get("annual_metrics"):
            _PARSED_SUMMARY_L1.put(key, meta_row[0], ps)
            return ps

    raw_facts = get_raw_financials(ticker_upper, db)
    built = _build_parsed_summary(raw_facts if isinstance(raw_facts, dict) else {})
    stamp_after = db.query(CompanyData.last_updated).filter(CompanyData.ticker == ticker_upper).first()
    if stamp_after and stamp_after[0] is not None:
        _PARSED_SUMMARY_L1.put(key, stamp_after[0], built)
    _persist_parsed_summary(db, ticker_upper, built)
    return built


def peek_raw_facts(ticker: str, db: Session) -> dict[str, Any] | None:
    """Lee `raw_facts` desde la caché L1 o Neon SIN disparar refrescos de red (SEC/Yahoo).

    Solo consulta `last_updated` (unos bytes) cuando la entrada ya está en memoria.
    """
    ticker_upper = ticker.upper()
    meta = db.query(CompanyData.last_updated).filter(CompanyData.ticker == ticker_upper).first()
    if meta is None:
        return None
    key = _l1_key(db, ticker_upper)
    hit = _RAW_FACTS_L1.get(key, meta[0])
    if isinstance(hit, dict):
        return hit
    row = db.query(CompanyData).filter(CompanyData.ticker == ticker_upper).first()
    if row is None or not isinstance(row.raw_facts, dict):
        return None
    _RAW_FACTS_L1.put(key, row.last_updated, row.raw_facts)
    return row.raw_facts


def get_raw_financials(ticker: str, db: Session, is_quarterly: bool = False) -> dict:
    """
    Obtiene los datos financieros crudos (SEC CompanyFacts + respaldo normalizado de yfinance)
    priorizando la base de datos con TTL de 7 días y upsert atómico contra concurrencia.
    """
    ticker_upper = ticker.upper()

    # Camino rápido: consulta liviana de `last_updated` y, si la caché L1 está vigente, no se descarga el JSON.
    meta = db.query(CompanyData.last_updated).filter(CompanyData.ticker == ticker_upper).first()
    if meta is not None and meta[0] is not None:
        now_fast = datetime.now(timezone.utc).replace(tzinfo=None)
        if (now_fast - meta[0]) < timedelta(days=CACHE_DAYS):
            hit = _RAW_FACTS_L1.get(_l1_key(db, ticker_upper), meta[0])
            if isinstance(hit, dict) and _has_modern_fallback(hit):
                return hit

    db_company = db.query(CompanyData).filter(CompanyData.ticker == ticker_upper).first()

    if db_company:
        last_updated_val = getattr(db_company, "last_updated", None)
        raw_facts_val = getattr(db_company, "raw_facts", {})
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

        if (
            last_updated_val
            and (now_utc - last_updated_val) < timedelta(days=CACHE_DAYS)
            and isinstance(raw_facts_val, dict)
            and "_yf_fallback" in raw_facts_val
        ):
            if _has_modern_fallback(raw_facts_val):
                _RAW_FACTS_L1.put(_l1_key(db, ticker_upper), last_updated_val, raw_facts_val)
                if getattr(db_company, "parsed_summary", None) is None:
                    summary = _build_parsed_summary(raw_facts_val)
                    _PARSED_SUMMARY_L1.put(_l1_key(db, ticker_upper), last_updated_val, summary)
                    _persist_parsed_summary(db, ticker_upper, summary)
                return raw_facts_val
            try:
                updated_facts = dict(raw_facts_val)
                updated_facts["_yf_fallback"] = _extract_yf_statements_fallback(ticker_upper)
                summary = _build_parsed_summary(updated_facts)
                db_company.raw_facts = updated_facts
                db_company.parsed_summary = summary
                db_company.last_updated = now_utc
                db.commit()
                _RAW_FACTS_L1.put(_l1_key(db, ticker_upper), now_utc, updated_facts)
                _PARSED_SUMMARY_L1.put(_l1_key(db, ticker_upper), now_utc, summary)
                return updated_facts
            except Exception:
                db.rollback()
                return raw_facts_val

    cik: str | None = None
    fetched_raw_facts: dict[str, Any] = {}
    try:
        cik = get_cik_from_ticker(ticker_upper)
        fetched_raw_facts = _compact_sec_companyfacts(get_company_facts(cik) or {})
    except Exception:
        fetched_raw_facts = {}

    fetched_raw_facts["_yf_fallback"] = _extract_yf_statements_fallback(ticker_upper)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    final_cik = cik or (getattr(db_company, "cik", None) if db_company else None)

    parsed_summary = _build_parsed_summary(fetched_raw_facts)

    try:
        insert_fn = sqlite_insert if is_sqlite else pg_insert
        stmt = insert_fn(CompanyData).values(
            ticker=ticker_upper,
            cik=final_cik,
            raw_facts=fetched_raw_facts,
            parsed_summary=parsed_summary,
            last_updated=now_utc,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["ticker"],
            set_={
                "cik": final_cik,
                "raw_facts": fetched_raw_facts,
                "parsed_summary": parsed_summary,
                "last_updated": now_utc,
            },
        )
        db.execute(stmt)
        db.commit()
        _RAW_FACTS_L1.put(_l1_key(db, ticker_upper), now_utc, fetched_raw_facts)
        _PARSED_SUMMARY_L1.put(_l1_key(db, ticker_upper), now_utc, parsed_summary)
    except Exception:
        db.rollback()

    return fetched_raw_facts