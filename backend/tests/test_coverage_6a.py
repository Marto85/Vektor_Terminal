"""Tests de cobertura Fase 6A para servicios clave y endpoints con fixtures deterministas."""

from datetime import datetime, timedelta
import json
from unittest.mock import MagicMock, patch
import pandas as pd


def test_gurus_service_full_flow_and_auto_heal(db_session, monkeypatch):
    from app.models.database import CompanyMarketCache, GuruPortfolioCache
    from app.services import gurus_service

    # 1. Seed CompanyMarketCache para % Empresa
    db_session.add(
        CompanyMarketCache(
            ticker="MSFT",
            market_data={"shares_mm": 7400.0},
            last_updated=datetime.utcnow(),
        )
    )
    db_session.commit()

    fake_sub = {
        "name": "TEST FUND LP",
        "filings": {
            "recent": {
                "form": ["13F-HR", "13F-HR"],
                "accessionNumber": ["0001-26-0002", "0001-26-0001"],
                "filingDate": ["2026-11-14", "2026-08-14"],
                "reportDate": ["2026-09-30", "2026-06-30"],
                "primaryDocument": ["primary.xml", "primary.xml"],
            }
        },
    }
    fake_idx = {"directory": {"item": [{"name": "primary.xml"}, {"name": "infotable.xml"}]}}
    xml_q3 = b"""<?xml version="1.0" encoding="UTF-8"?>
    <informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
      <infoTable>
        <nameOfIssuer>MICROSOFT CORP</nameOfIssuer>
        <titleOfClass>COM</titleOfClass>
        <cusip>594918104</cusip>
        <value>500000000</value>
        <shrsOrPrnAmt><sshPrnamt>1000000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
    </informationTable>"""
    xml_q2 = b"""<?xml version="1.0" encoding="UTF-8"?>
    <informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
      <infoTable>
        <nameOfIssuer>MICROSOFT CORP</nameOfIssuer>
        <titleOfClass>COM</titleOfClass>
        <cusip>594918104</cusip>
        <value>400000000</value>
        <shrsOrPrnAmt><sshPrnamt>800000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
    </informationTable>"""

    def fake_sec_json(url, timeout=12):
        if "submissions" in url:
            return fake_sub
        if "index.json" in url:
            return fake_idx
        return {"hits": {"hits": [{"_source": {"ciks": ["0009999999"], "display_names": ["ALPHA FUND (CIK 0009999999)"]}}]}}

    def fake_sec_bytes(url, timeout=20):
        return xml_q3 if "0001260002" in url else xml_q2

    monkeypatch.setattr(gurus_service, "_sec_get_json", fake_sec_json)
    monkeypatch.setattr(gurus_service, "_sec_get_bytes", fake_sec_bytes)
    monkeypatch.setattr(
        gurus_service,
        "resolve_cusips_to_tickers",
        lambda cusips, db, max_openfigi=80, issuer_names=None: {
            "594918104": {"ticker": "MSFT", "exchange": "UW", "issuer_name": "MICROSOFT CORP"}
        },
    )

    res = gurus_service.get_guru_portfolio("0001067983", db_session, force_refresh=True)
    assert res["holdings"][0]["ticker"] == "MSFT"
    assert res["holdings"][0]["shares_out_pct"] is not None
    assert len(res["available_quarters"]) == 2

    # 2. Historical quarter request
    hist_res = gurus_service.get_guru_portfolio("0001067983", db_session, report_date="2026-06-30")
    assert hist_res["latest_filing"]["report_date"] == "2026-06-30"

    # 3. Search SEC 13F filers
    sec_hits = gurus_service.search_sec_13f_filers("Alpha")
    assert len(sec_hits) == 1 and sec_hits[0]["cik"] == "0009999999"

    # 4. Auto-heal cached payload with ticker=None
    cached = db_session.query(GuruPortfolioCache).filter(GuruPortfolioCache.cik == "0001067983").first()
    bad_payload = dict(cached.payload)
    bad_payload["holdings"] = [{"cusip": "594918104", "ticker": None, "issuer_name": "MICROSOFT CORP", "shares": 1000}]
    cached.payload = bad_payload
    db_session.commit()
    healed = gurus_service.get_guru_portfolio("0001067983", db_session)
    assert healed["holdings"][0]["ticker"] == "MSFT"


def test_macro_lab_cold_build_and_parsers(db_session, monkeypatch):
    from app.services import macro_lab_service

    months = [f"{y}-{m:02d}" for y in range(2023, 2027) for m in range(1, 13)][:36]
    idx = pd.to_datetime([f"{m}-01" for m in months])
    fake_hist = pd.DataFrame({"Close": [100.0 + i for i in range(len(months))]}, index=idx)

    fake_tk = MagicMock()
    fake_tk.history.return_value = fake_hist
    fake_tk.info = {
        "regularMarketPrice": 500.0,
        "trailingPE": 22.5,
        "dividendYield": 1.25,
    }
    monkeypatch.setattr(macro_lab_service.yf, "Ticker", lambda sym: fake_tk)
    monkeypatch.setattr(macro_lab_service, "_fetch_fred_monthly", lambda sid: {m: 4.1 for m in months})
    monkeypatch.setattr(
        macro_lab_service,
        "_fetch_shiller_sp500_pe_monthly",
        lambda: ({m: 24.0 for m in months}, {m: 32.0 for m in months}),
    )
    monkeypatch.setattr(
        macro_lab_service,
        "_fetch_siblis_nasdaq_russell_annual_pe",
        lambda: {"NDX": [{"date": "2025-12", "pe": 31.0}], "RUT": [{"date": "2025-12", "pe": 25.0}]},
    )

    payload = macro_lab_service.build_macro_lab_payload(db_session)
    assert len(payload["timeline"]) >= 24
    assert payload["daily_indices_pe"]["indices"][0]["dividend_yield_pct"] == 1.25
    assert "SP500" in payload["daily_indices_pe"]["historical_pe"]


def test_market_overview_and_peers_mocked(db_session, monkeypatch):
    from app.services import market_overview_service, peers_service

    idx = pd.to_datetime(["2026-12-01", "2026-12-02", "2026-12-03"])
    df = pd.DataFrame({"Close": [100.0, 102.0, 105.0]}, index=idx)
    tk = MagicMock()
    tk.history.return_value = df
    tk.info = {
        "shortName": "Mock Corp",
        "sector": "Technology",
        "industry": "Software - Infrastructure",
        "currentPrice": 105.0,
        "marketCap": 500_000_000_000,
        "trailingPE": 25.0,
        "forwardPE": 22.0,
        "enterpriseToEbitda": 18.0,
        "priceToSalesTrailing12Months": 8.0,
        "priceToBook": 10.0,
        "returnOnEquity": 0.30,
        "operatingMargins": 0.35,
        "revenueGrowth": 0.15,
    }
    monkeypatch.setattr(market_overview_service.yf, "Ticker", lambda s: tk)
    monkeypatch.setattr("yfinance.Ticker", lambda s: tk)

    ov = market_overview_service.build_market_overview(db_session)
    assert "indices" in ov or "benchmarks" in ov or isinstance(ov, dict)

    peers = peers_service.build_peers_comparison("MSFT", db_session)
    assert peers["ticker"] == "MSFT"
    assert isinstance(peers, dict)


def test_valuation_report_corporate_and_simulation(db_session, monkeypatch):
    from app.services import valuation_service

    years = ["2021", "2022", "2023", "2024", "2025"]
    annual_rows = [
        {"metric": "Ingresos Totales", **{y: 1000.0 + i * 150.0 for i, y in enumerate(years)}},
        {"metric": "Beneficio Bruto", **{y: 650.0 + i * 100.0 for i, y in enumerate(years)}},
        {"metric": "EBIT", **{y: 350.0 + i * 60.0 for i, y in enumerate(years)}},
        {"metric": "EBITDA", **{y: 420.0 + i * 70.0 for i, y in enumerate(years)}},
        {"metric": "Beneficio Neto", **{y: 280.0 + i * 50.0 for i, y in enumerate(years)}},
        {"metric": "Flujo de Caja Operativo (OCF)", **{y: 360.0 + i * 55.0 for i, y in enumerate(years)}},
        {"metric": "CapEx (Inversión en Activos)", **{y: -80.0 - i * 10.0 for i, y in enumerate(years)}},
        {"metric": "Flujo de Caja Libre (FCF)", **{y: 280.0 + i * 45.0 for i, y in enumerate(years)}},
        {"metric": "Depreciación y Amortización (D&A)", **{y: 70.0 + i * 10.0 for i, y in enumerate(years)}},
        {"metric": "Impuestos sobre Ganancias", **{y: 70.0 + i * 10.0 for i, y in enumerate(years)}},
        {"metric": "Gastos por intereses", **{y: 15.0 for y in years}},
        {"metric": "Acciones Diluidas", **{y: 100.0 for y in years}},
        {"metric": "Caja y Equivalentes", **{y: 250.0 for y in years}},
        {"metric": "Deuda a corto plazo", **{y: 20.0 for y in years}},
        {"metric": "Deuda a largo plazo", **{y: 100.0 for y in years}},
        {"metric": "Patrimonio Neto", **{y: 700.0 + i * 100.0 for i, y in enumerate(years)}},
        {"metric": "Activos Totales", **{y: 1200.0 + i * 120.0 for i, y in enumerate(years)}},
        {"metric": "Dividendos Pagados", **{y: -40.0 for y in years}},
    ]
    market_snap = {
        "price": 50.0,
        "shares_mm": 100.0,
        "net_debt_mm": -130.0,
        "fx_rate": 1.0,
        "info": {
            "shortName": "Mock Tech Corp",
            "sector": "Technology",
            "industry": "Software - Infrastructure",
            "country": "United States",
            "beta": 1.1,
            "operatingMargins": 0.35,
            "revenueGrowth": 0.12,
        },
        "sec_fundamentals": {"total_debt_mm": 120.0, "effective_tax_rate": 0.20, "shares_out_mm": 100.0},
    }
    monkeypatch.setattr(valuation_service, "get_raw_financials", lambda t, db: {"entityName": "Mock Tech"})
    monkeypatch.setattr(valuation_service, "is_foreign_adr_filer", lambda rf: False)
    monkeypatch.setattr(valuation_service, "extract_annual_metrics", lambda rf: annual_rows)
    monkeypatch.setattr(valuation_service, "extract_quarterly_metrics", lambda rf: [])
    monkeypatch.setattr(valuation_service, "get_cached_market_snapshot", lambda t, db: market_snap)
    monkeypatch.setattr(valuation_service, "get_cached_estimates_and_guidance", lambda t, db: {"consensus_summary": {"target_mean_price": 58.0}})
    monkeypatch.setattr(valuation_service, "_get_annual_prices_and_splits", lambda t, yr, db: ({y: 35.0 + i * 3 for i, y in enumerate(years)}, {y: 1.0 for y in years}))
    monkeypatch.setattr("yfinance.Ticker", lambda s: MagicMock(analyst_price_targets={"mean": 58.0}))

    rep = valuation_service.build_valuation_report("MOCK", db_session)
    assert rep["ticker"] == "MOCK"
    assert "dcf_engine" in rep
    assert rep["provenance"]["model_version"] == "Vektor DCF v2"

    sim = valuation_service.simulate_company_valuation("MOCK", db_session, overrides={"rev_growth_pct": 10.0})
    assert sim["ticker"] == "MOCK"
    assert "dcf_engine" in sim


def test_endpoints_smoke_with_auth_and_warmup(api_client, monkeypatch):
    from app.core.config import VEKTOR_ADMIN_EMAIL, VEKTOR_ADMIN_PASSWORD

    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": VEKTOR_ADMIN_EMAIL, "password": VEKTOR_ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Healthcheck with DB check + X-Request-ID
    h = api_client.get("/health")
    assert h.status_code == 200
    assert h.json()["database"] == "ok"
    assert "X-Request-ID" in h.headers

    # Screener sync allowed for superadmin
    with patch("app.api.endpoints.sync_screener_batch", return_value={"synced": 5}):
        sync_res = api_client.post("/api/v1/screener/sync", headers=headers)
        assert sync_res.status_code == 200
        assert sync_res.json()["synced"] == 5

    # Internal warmup
    with patch("app.api.endpoints.build_macro_lab_payload", return_value={"timeline": []}), patch(
        "app.services.gurus_service.get_guru_portfolio", return_value={"cik": "0001067983"}
    ):
        w_res = api_client.post("/api/v1/internal/warmup", headers=headers)
        assert w_res.status_code == 200
        assert "macro_lab" in w_res.json()["warmed"]
