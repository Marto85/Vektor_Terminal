"""Pruebas de la reducción de transferencia Neon -> Render.

Cada prueba cuenta las sentencias SQL que descargan columnas JSON pesadas y verifica además que la caché
NUNCA sirve datos desactualizados (calidad de la información intacta).
"""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import event

from app.core import yf_client
from app.core.row_cache import CompressedRowCache
from app.models.database import (
    CompanyData,
    CompanyMarketCache,
    GuruPortfolioCache,
    MacroSeriesCache,
)
from app.services import company_service, data_quality_service, macro_lab_service, screener_service


class SqlSpy:
    def __init__(self, session):
        self.engine = session.get_bind()
        self.statements: list[str] = []

        def _before(conn, cursor, statement, parameters, context, executemany):
            self.statements.append(statement)

        self._fn = _before
        event.listen(self.engine, "before_cursor_execute", self._fn)

    def count(self, needle: str) -> int:
        return sum(1 for s in self.statements if needle in s)

    def stop(self):
        event.remove(self.engine, "before_cursor_execute", self._fn)


def _modern_facts(tag: str = "v1") -> dict:
    return {
        "cik": "0000000001",
        "entityName": f"Empresa {tag}",
        "sic": "7372",
        "sicDescription": "Servicios",
        "facts": {"us-gaap": {"Revenues": {"units": {"USD": [{"end": "2025-12-31", "val": 100}] * 50}}}},
        "_yf_fallback": {"currency": "USD", "annual": {}, "quarterly": {}, "quarterly_by_date": {}, "splits": {}},
    }


# ---------------------------------------------------------------- caché base
def test_row_cache_hit_stamp_mismatch_and_eviction():
    c = CompressedRowCache("t", max_bytes=2000)
    assert c.put("a", 1, {"x": list(range(50))})
    assert c.get("a", 1) == {"x": list(range(50))}
    assert c.get("a", 2) is None  # marca distinta -> no se reutiliza
    assert c.get("a", 1) is None  # y la entrada vieja quedó descartada
    for i in range(40):
        c.put(f"k{i}", 1, {"v": list(range(200))})
    assert c.stats()["compressed_bytes"] <= 2000  # tope respetado (LRU)
    assert c.put("bad", 1, {"x": object()}) is False  # no serializable: no se cachea
    assert c.put("nostamp", None, {"x": 1}) is False


# ---------------------------------------------------------------- SEC raw_facts
def test_get_raw_financials_downloads_blob_once_and_never_serves_stale(db_session):
    db_session.add(CompanyData(ticker="AAA", cik="1", raw_facts=_modern_facts("v1"), last_updated=datetime.utcnow()))
    db_session.commit()

    spy = SqlSpy(db_session)
    try:
        for _ in range(6):
            assert company_service.get_raw_financials("AAA", db_session)["entityName"] == "Empresa v1"
        assert company_service.peek_raw_facts("AAA", db_session)["sic"] == "7372"
        # 1 sola descarga completa de la fila; el resto fueron consultas de `last_updated`
        assert spy.count("company_data.raw_facts") == 1
        assert len(spy.statements) <= 1 + 7 + 1

        # Otro proceso/refresco modifica la fila: la marca cambia y se vuelve a leer (dato nuevo)
        row = db_session.query(CompanyData).filter(CompanyData.ticker == "AAA").first()
        row.raw_facts = _modern_facts("v2")
        row.last_updated = datetime.utcnow() + timedelta(seconds=5)
        db_session.commit()
        assert company_service.get_raw_financials("AAA", db_session)["entityName"] == "Empresa v2"
    finally:
        spy.stop()


def test_get_raw_financials_stale_row_still_refreshes_from_network(db_session, monkeypatch):
    old = datetime.utcnow() - timedelta(days=company_service.CACHE_DAYS + 1)
    db_session.add(CompanyData(ticker="BBB", cik="2", raw_facts=_modern_facts("viejo"), last_updated=old))
    db_session.commit()
    calls = {"n": 0}

    def _fake_facts(cik):
        calls["n"] += 1
        return {"cik": 2, "entityName": "Nuevo", "facts": {}}

    monkeypatch.setattr(company_service, "get_cik_from_ticker", lambda t: "0000000002")
    monkeypatch.setattr(company_service, "get_company_facts", _fake_facts)
    monkeypatch.setattr(company_service, "_extract_yf_statements_fallback", lambda t: {"quarterly_by_date": {}, "splits": {}})
    out = company_service.get_raw_financials("BBB", db_session)
    assert calls["n"] == 1 and out["entityName"] == "Nuevo"  # TTL de 7 días intacto


# ---------------------------------------------------------------- snapshot de mercado
def _market_payload(price: float = 100.0) -> dict:
    return {
        "price": price,
        "shares_mm": 10.0,
        "fx_rate": 1.0,
        "info": {"marketCap": 1000.0, "sector": "Technology"},
        "cf_ltm": {"schema_version": yf_client.CF_LTM_SCHEMA_VERSION},
        "sec_fundamentals": {"entity_name": "X"},
    }


def test_market_snapshot_downloads_payload_once_and_detects_changes(db_session):
    db_session.add(CompanyMarketCache(ticker="CCC", market_data=_market_payload(100.0), last_updated=datetime.utcnow()))
    db_session.commit()
    spy = SqlSpy(db_session)
    try:
        for _ in range(5):
            assert yf_client.get_cached_market_snapshot("CCC", db_session)["price"] == 100.0
        assert spy.count("company_market_cache.market_data") == 1

        row = db_session.query(CompanyMarketCache).filter(CompanyMarketCache.ticker == "CCC").first()
        row.market_data = _market_payload(111.0)
        row.last_updated = datetime.utcnow() + timedelta(seconds=5)
        db_session.commit()
        assert yf_client.get_cached_market_snapshot("CCC", db_session)["price"] == 111.0
    finally:
        spy.stop()


# ---------------------------------------------------------------- screener
def test_screener_universe_is_cached_and_rebuilt_on_change(db_session):
    for tk in ("AAA", "BBB", "CCC"):
        db_session.add(CompanyMarketCache(ticker=tk, market_data=_market_payload(50.0), last_updated=datetime.utcnow()))
    db_session.commit()

    first = screener_service.get_screener_universe(db_session, bootstrap_limit=0)
    spy = SqlSpy(db_session)
    try:
        second = screener_service.get_screener_universe(db_session, bootstrap_limit=0)
        assert spy.count("company_market_cache.market_data") == 0  # no se descargó ningún snapshot
    finally:
        spy.stop()
    assert second["total_cached"] == first["total_cached"]
    assert [i["ticker"] for i in second["items"]] == [i["ticker"] for i in first["items"]]
    assert "_updated_at_all" not in second

    row = db_session.query(CompanyMarketCache).filter(CompanyMarketCache.ticker == "AAA").first()
    row.market_data = _market_payload(75.0)
    row.last_updated = datetime.utcnow() + timedelta(seconds=5)
    db_session.commit()
    third = screener_service.get_screener_universe(db_session, bootstrap_limit=0)
    px = {i["ticker"]: i.get("price") for i in third["items"]}
    assert px.get("AAA") == 75.0  # el cambio se refleja de inmediato


# ---------------------------------------------------------------- calidad de datos y calendario
def test_data_quality_does_not_select_guru_payload(db_session):
    db_session.add(GuruPortfolioCache(cik="0000000001", payload={"holdings": ["x"] * 100}, report_date="2020-01-01"))
    db_session.add(MacroSeriesCache(cache_key="k", payload={"timeline": [1] * 100}, last_updated=datetime.utcnow()))
    db_session.commit()
    spy = SqlSpy(db_session)
    try:
        out = data_quality_service.build_data_quality_summary(db_session)
    finally:
        spy.stop()
    assert out["caches"]
    for stmt in spy.statements:
        if "FROM guru_portfolio_cache" in stmt:
            assert "guru_portfolio_cache.payload" not in stmt
        if "FROM macro_series_cache" in stmt:
            assert "macro_series_cache.payload" not in stmt


def test_calendar_events_extract_ex_dividend_without_full_payload(db_session):
    from app.api.endpoints import get_unified_calendar_events

    future = (datetime.utcnow() + timedelta(days=10)).timestamp()
    pay = _market_payload()
    pay["info"]["exDividendDate"] = future
    db_session.add(CompanyMarketCache(ticker="DIV", market_data=pay, last_updated=datetime.utcnow()))
    bad = _market_payload()
    bad["info"]["exDividendDate"] = "N/A"
    db_session.add(CompanyMarketCache(ticker="BAD", market_data=bad, last_updated=datetime.utcnow()))
    db_session.commit()

    spy = SqlSpy(db_session)
    try:
        out = get_unified_calendar_events(_user=None, db=db_session)
    finally:
        spy.stop()
    tickers = [e.get("ticker") for e in out["events"] if e["category"] == "dividend"]
    assert "DIV" in tickers and "BAD" not in tickers
    assert not any("company_market_cache.market_data AS" in s for s in spy.statements)


# ---------------------------------------------------------------- tasa libre de riesgo
def test_risk_free_helper_reads_once_per_ttl(db_session):
    payload = {"timeline": [{"ust_10y": 4.1}, {"ust_10y": 4.4}, {"ust_10y": None}]}
    db_session.add(MacroSeriesCache(cache_key=macro_lab_service.RF_SOURCE_CACHE_KEY, payload=payload, last_updated=datetime.utcnow()))
    db_session.commit()
    spy = SqlSpy(db_session)
    try:
        assert macro_lab_service.get_latest_ust10y_pct(db_session) == 4.4
        assert macro_lab_service.get_latest_ust10y_pct(db_session) == 4.4
        assert spy.count("FROM macro_series_cache") == 1
    finally:
        spy.stop()


def test_risk_free_helper_without_row_returns_none(db_session):
    assert macro_lab_service.get_latest_ust10y_pct(db_session) is None


# ---------------------------------------------------------------- cik liviano (gaps señalados por Gemini)
def test_watchlist_sec_filings_check_does_not_download_raw_facts(db_session, monkeypatch):
    from app.services import watchlist_service

    db_session.add(CompanyData(ticker="WLT", cik=None, raw_facts=_modern_facts("wlt"), last_updated=datetime.utcnow()))
    db_session.commit()
    monkeypatch.setattr(watchlist_service, "get_cik_from_ticker", lambda t: "")  # sin red: sin CIK -> sin filings
    spy = SqlSpy(db_session)
    try:
        out = watchlist_service._check_recent_sec_filings_for_ticker(db_session, 1, "WL", "WLT", "Empresa WLT")
    finally:
        spy.stop()
    assert out == []
    assert not any("company_data.raw_facts" in s for s in spy.statements)
    assert any("company_data.cik" in s for s in spy.statements)


def test_ownership_fallback_reads_only_cik_column(db_session, monkeypatch):
    from app.services import ownership_service

    db_session.add(CompanyData(ticker="OWN", cik="0000009999", raw_facts=_modern_facts("own"), last_updated=datetime.utcnow()))
    db_session.commit()

    class _FakeTicker:
        def __init__(self, *_a, **_k):
            pass

        @property
        def major_holders(self):
            return None

        @property
        def institutional_holders(self):
            return None

        @property
        def mutualfund_holders(self):
            return None

        @property
        def insider_transactions(self):
            return None

    monkeypatch.setattr(ownership_service.yf, "Ticker", _FakeTicker)
    monkeypatch.setattr(
        ownership_service,
        "get_cached_market_snapshot",
        lambda sym, db: {"info": {}, "sec_fundamentals": {}, "price": 10.0, "shares_mm": 5.0},
    )
    monkeypatch.setattr(ownership_service, "_fetch_sec_ownership_fallback", lambda cik, price: ([], []))

    spy = SqlSpy(db_session)
    try:
        ownership_service.build_ownership_and_insiders_report("OWN", db_session)
    finally:
        spy.stop()
    assert not any("company_data.raw_facts" in s for s in spy.statements)
    assert any("company_data.cik" in s for s in spy.statements)


def test_yf_client_sec_fallback_helpers_use_peek_not_full_row(db_session):
    from app.core import yf_client as yfc

    db_session.add(CompanyData(ticker="ZZZ", cik="0000008888", raw_facts=_modern_facts("zzz"), last_updated=datetime.utcnow()))
    db_session.commit()
    spy = SqlSpy(db_session)
    try:
        cik = __import__("app.services.company_service", fromlist=["peek_company_cik"]).peek_company_cik("ZZZ", db_session)
        rf = __import__("app.services.company_service", fromlist=["peek_raw_facts"]).peek_raw_facts("ZZZ", db_session)
    finally:
        spy.stop()
    assert cik == "0000008888"
    assert rf["entityName"] == "Empresa zzz"
    # primera lectura: 1 sola descarga del blob + 1 de la columna cik
    assert spy.count("company_data.raw_facts") == 1
    assert spy.count("FROM company_data") >= 1


def test_parsed_summary_cold_start_avoids_raw_facts_download(db_session):
    from app.core.row_cache import clear_all_row_caches

    db_session.add(
        CompanyData(
            ticker="COLD",
            cik="0000007777",
            raw_facts=_modern_facts("cold"),
            parsed_summary={
                "schema_version": company_service.PARSED_SUMMARY_SCHEMA_VERSION,
                "cik": "0000007777",
                "entity_name": "Empresa Cold",
                "sic": "7372",
                "sic_description": "Software",
                "reporting_currency": "USD",
                "is_foreign_adr": False,
                "annual_metrics": [{"Métrica": "Ingresos Totales", "2025": 100.0}],
                "quarterly_metrics": [{"Métrica": "Ingresos Totales", "Q1 2025": 25.0}],
            },
            last_updated=datetime.utcnow(),
        )
    )
    db_session.commit()
    clear_all_row_caches()  # simula reinicio completo de Render

    spy = SqlSpy(db_session)
    try:
        meta = company_service.peek_company_meta("COLD", db_session)
        parsed = company_service.get_parsed_financials("COLD", db_session)
    finally:
        spy.stop()

    assert meta["entity_name"] == "Empresa Cold"
    assert meta["sic"] == "7372"
    assert parsed["annual_metrics"][0]["2025"] == 100.0
    assert spy.count("company_data.raw_facts") == 0  # cero descargas del JSON pesado en cold start


def test_ping_does_not_touch_database(api_client, db_session):
    spy = SqlSpy(db_session)
    try:
        resp = api_client.get("/ping")
    finally:
        spy.stop()
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    assert len(spy.statements) == 0
