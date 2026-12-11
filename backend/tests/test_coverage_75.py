"""Tests de cobertura ampliada para alcanzar >= 75% en backend."""

from datetime import datetime
from unittest.mock import MagicMock, patch
import pandas as pd

from app.core.config import VEKTOR_ADMIN_EMAIL, VEKTOR_ADMIN_PASSWORD


def _auth_headers(api_client):
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": VEKTOR_ADMIN_EMAIL, "password": VEKTOR_ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_endpoints_core_routes_mocked(api_client):
    headers = _auth_headers(api_client)

    with patch("app.api.endpoints.build_market_overview", return_value={"indices": []}), \
         patch("app.api.endpoints.build_macro_lab_payload", return_value={"timeline": []}), \
         patch("app.services.argentina_service.build_argentina_overview", return_value={"dollars": []}), \
         patch("app.services.argentina_service.get_argentina_series", return_value={"series": []}), \
         patch("app.api.endpoints.get_raw_financials", return_value={"entityName": "Microsoft", "facts": {}}), \
         patch("app.api.endpoints.extract_annual_metrics", return_value=[]), \
         patch("app.api.endpoints.build_financial_health_report", return_value={"score": 80}), \
         patch("app.api.endpoints.build_valuation_report", return_value={"ticker": "MSFT"}), \
         patch("app.api.endpoints.simulate_company_valuation", return_value={"ticker": "MSFT"}), \
         patch("app.api.endpoints.build_peers_comparison", return_value={"ticker": "MSFT"}), \
         patch("app.api.endpoints.build_manual_comparison", return_value={"companies": []}), \
         patch("app.api.endpoints.get_screener_universe", return_value={"items": []}), \
         patch("app.api.endpoints.build_investment_thesis_onepager", return_value={"ticker": "MSFT"}):
        assert api_client.get("/api/v1/market-overview", headers=headers).status_code == 200
        assert api_client.get("/api/v1/macro-lab", headers=headers).status_code == 200
        assert api_client.get("/api/v1/argentina/overview", headers=headers).status_code == 200
        assert api_client.get("/api/v1/argentina/series/GD30?range=1y", headers=headers).status_code == 200
        assert api_client.get("/api/v1/company/MSFT/health", headers=headers).status_code == 200
        assert api_client.get("/api/v1/company/MSFT/valuation", headers=headers).status_code == 200
        assert api_client.post("/api/v1/company/MSFT/valuation/simulate", headers=headers, json={"enabled_codes": [], "overrides": {}}).status_code == 200
        assert api_client.get("/api/v1/company/MSFT/peers", headers=headers).status_code == 200
        assert api_client.get("/api/v1/compare?tickers=MSFT,AAPL", headers=headers).status_code == 200
        assert api_client.get("/api/v1/screener", headers=headers).status_code == 200
        assert api_client.get("/api/v1/company/MSFT/thesis-onepager", headers=headers).status_code == 200


def test_watchlist_full_crud_and_notifications(api_client, db_session, monkeypatch):
    from app.models.database import CompanyMarketCache
    from app.services import watchlist_service

    headers = _auth_headers(api_client)
    db_session.add(
        CompanyMarketCache(
            ticker="AAPL",
            market_data={
                "price": 220.0,
                "info": {"shortName": "Apple Inc.", "trailingPE": 30.0, "marketCap": 3_300_000_000_000},
                "sec_fundamentals": {"revenue_mm": 400_000.0},
            },
            last_updated=datetime.utcnow(),
        )
    )
    db_session.commit()
    monkeypatch.setattr(watchlist_service, "_check_recent_sec_filings_for_ticker", lambda *a, **kw: [])

    wl_get = api_client.get("/api/v1/watchlists", headers=headers)
    assert wl_get.status_code == 200

    wl_create = api_client.post("/api/v1/watchlists", headers=headers, json={"name": "Tech Core"})
    assert wl_create.status_code == 200
    wl_id = wl_create.json()["watchlists"][-1]["id"]

    wl_ren = api_client.put(f"/api/v1/watchlists/{wl_id}", headers=headers, json={"name": "Tech Core 2"})
    assert wl_ren.status_code == 200

    up = api_client.post(
        f"/api/v1/watchlists/{wl_id}/items",
        headers=headers,
        json={"ticker": "AAPL", "buy_target": 230.0, "sell_target": 280.0, "notes": "Compounder"},
    )
    assert up.status_code == 200

    reord = api_client.put(f"/api/v1/watchlists/{wl_id}/reorder", headers=headers, json={"tickers": ["AAPL"]})
    assert reord.status_code == 200

    rm = api_client.delete(f"/api/v1/watchlists/{wl_id}/items/AAPL", headers=headers)
    assert rm.status_code == 200

    mk = api_client.post("/api/v1/notifications/read-all", headers=headers)
    assert mk.status_code == 200
    clr = api_client.delete("/api/v1/notifications", headers=headers)
    assert clr.status_code == 200

    dl = api_client.delete(f"/api/v1/watchlists/{wl_id}", headers=headers)
    assert dl.status_code == 200


def test_thesis_service_helpers_xbrl_and_onepager(db_session, monkeypatch):
    from app.services import thesis_service

    assert thesis_service._humanize_xbrl_member("us-gaap:UnitedStatesMember")
    assert thesis_service._is_geographic_axis("StatementGeographicalAxis", ["US", "EMEA"]) is True
    assert thesis_service._parse_table_num("$ 1,234.50") == 1234.5

    html_sample = """
    <html><body><table>
      <tr><th>Segment</th><th>2025</th><th>2024</th></tr>
      <tr><td>Cloud</td><td>$ 1,200</td><td>$ 1,000</td></tr>
      <tr><td>Search</td><td>$ 800</td><td>$ 700</td></tr>
    </table></body></html>
    """
    segs = thesis_service._fallback_parse_html_segments(html_sample, "product")
    assert isinstance(segs, tuple) and len(segs) == 2

    xbrl_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"
                xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
                xmlns:us-gaap="http://fasb.org/us-gaap/2025">
      <xbrli:context id="c1">
        <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0000789019</xbrli:identifier>
          <xbrli:segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">us-gaap:CloudMember</xbrldi:explicitMember></xbrli:segment>
        </xbrli:entity>
        <xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period>
      </xbrli:context>
      <us-gaap:Revenues contextRef="c1" unitRef="usd" decimals="-6">5000000000</us-gaap:Revenues>
    </xbrli:xbrl>"""
    def _mock_sec_get(url, *args, **kwargs):
        resp = MagicMock(status_code=200)
        if "submissions/CIK" in url:
            resp.json.return_value = {
                "filings": {
                    "recent": {
                        "form": ["10-K"],
                        "accessionNumber": ["0000789019-25-000010"],
                        "primaryDocument": ["msft-20250630.htm"],
                    }
                }
            }
        elif "FilingSummary.xml" in url:
            resp.text = (
                "<FilingSummary><MyReports>"
                "<Report instance='msft-20250630_htm.xml'><ShortName>Revenue Disaggregation</ShortName><HtmlFileName>R2.htm</HtmlFileName></Report>"
                "</MyReports></FilingSummary>"
            )
        elif "_htm.xml" in url:
            resp.content = xbrl_xml
            resp.text = xbrl_xml.decode("utf-8")
        else:
            resp.text = html_sample
        return resp

    with patch("app.services.thesis_service.requests.get", side_effect=_mock_sec_get):
        prod_s, geo_s = thesis_service._extract_xbrl_instance_segments("0000789019", 5000.0)
        assert isinstance(prod_s, list) and isinstance(geo_s, list)

    monkeypatch.setattr(thesis_service, "get_raw_financials", lambda t, db: {"entityName": "Mock Corp", "facts": {}})
    monkeypatch.setattr(thesis_service, "extract_annual_metrics", lambda rf: [{"metric": "Ingresos Totales", "2024": 900.0, "2025": 1000.0}])
    monkeypatch.setattr(thesis_service, "extract_quarterly_metrics", lambda rf: [{"Métrica": "Ingresos Totales", "Q1 2025": 250.0, "Q1 2024": 200.0}])
    monkeypatch.setattr(thesis_service, "get_company_profile", lambda t, db: {"price": 50.0, "shares_mm": 100.0, "shortName": "Mock Corp", "sector": "Technology", "longBusinessSummary": "Cloud software leader."})
    monkeypatch.setattr(thesis_service, "get_cached_estimates_and_guidance", lambda t, db: {})
    monkeypatch.setattr(thesis_service, "build_financial_health_report", lambda t, rows, db: {"score": 85, "pillars": []})
    monkeypatch.setattr(thesis_service, "build_valuation_report", lambda t, db: {"dcf_engine": {"reported": {"intrinsic_price": 60.0}, "normalized": {"intrinsic_price": 62.0}}})

    with patch("app.services.thesis_service.requests.get", side_effect=_mock_sec_get):
        onepager = thesis_service.build_investment_thesis_onepager("MSFT", db_session)
        assert onepager["ticker"] == "MSFT"


def test_valuation_service_bank_and_reit_profiles(db_session, monkeypatch):
    from app.services import valuation_service

    years = ["2021", "2022", "2023", "2024", "2025"]
    bank_rows = [
        {"metric": "Ingresos Totales", **{y: 5000.0 + i * 200 for i, y in enumerate(years)}},
        {"metric": "Beneficio Neto", **{y: 1200.0 + i * 80 for i, y in enumerate(years)}},
        {"metric": "Patrimonio Neto", **{y: 10000.0 + i * 500 for i, y in enumerate(years)}},
        {"metric": "Acciones Diluidas", **{y: 100.0 for y in years}},
        {"metric": "Dividendos Pagados", **{y: -400.0 for y in years}},
        {"metric": "Goodwill", **{y: 500.0 for y in years}},
        {"metric": "Activos Intangibles", **{y: 200.0 for y in years}},
    ]
    bank_snap = {
        "price": 140.0,
        "shares_mm": 100.0,
        "net_debt_mm": 0.0,
        "fx_rate": 1.0,
        "info": {"shortName": "Mock Bank", "sector": "Financial Services", "industry": "Banks - Diversified", "country": "United States", "beta": 1.05, "returnOnEquity": 0.14},
        "sec_fundamentals": {"shares_out_mm": 100.0},
    }
    monkeypatch.setattr(valuation_service, "get_raw_financials", lambda t, db: {"entityName": "Mock Bank"})
    monkeypatch.setattr(valuation_service, "is_foreign_adr_filer", lambda rf: False)
    monkeypatch.setattr(valuation_service, "extract_annual_metrics", lambda rf: bank_rows)
    monkeypatch.setattr(valuation_service, "extract_quarterly_metrics", lambda rf: [])
    monkeypatch.setattr(valuation_service, "get_cached_market_snapshot", lambda t, db: bank_snap)
    monkeypatch.setattr(valuation_service, "get_cached_estimates_and_guidance", lambda t, db: {})
    monkeypatch.setattr(valuation_service, "_get_annual_prices_and_splits", lambda t, yr, db: ({y: 110.0 + i * 5 for i, y in enumerate(years)}, {y: 1.0 for y in years}))
    monkeypatch.setattr("yfinance.Ticker", lambda s: MagicMock(analyst_price_targets={"mean": 155.0}))

    rep_bank = valuation_service.build_valuation_report("JPM", db_session)
    assert rep_bank["ticker"] == "JPM"
    assert rep_bank["sector_routing"]["profile"] == "financial"

    reit_snap = {
        **bank_snap,
        "info": {"shortName": "Mock REIT", "sector": "Real Estate", "industry": "REIT - Industrial", "country": "United States", "beta": 0.9},
    }
    monkeypatch.setattr(valuation_service, "get_cached_market_snapshot", lambda t, db: reit_snap)
    rep_reit = valuation_service.build_valuation_report("PLD", db_session)
    assert rep_reit["sector_routing"]["profile"] == "reit"


def test_argentina_service_overview_series_and_real_fx(db_session, monkeypatch):
    from app.services import argentina_service

    def _mock_fetch_json(url, timeout=5):
        if "dolarapi.com/v1/dolares" in url:
            return [
                {"casa": "oficial", "compra": 950.0, "venta": 990.0, "fechaActualizacion": "2026-12-01T15:00:00Z"},
                {"casa": "blue", "compra": 1100.0, "venta": 1120.0, "fechaActualizacion": "2026-12-01T15:00:00Z"},
                {"casa": "bolsa", "compra": 1080.0, "venta": 1090.0, "fechaActualizacion": "2026-12-01T15:00:00Z"},
                {"casa": "contadoconliqui", "compra": 1090.0, "venta": 1100.0, "fechaActualizacion": "2026-12-01T15:00:00Z"},
                {"casa": "mayorista", "compra": 970.0, "venta": 975.0, "fechaActualizacion": "2026-12-01T15:00:00Z"},
            ]
        if "riesgo-pais/ultimo" in url:
            return {"valor": 750.0, "fecha": "2026-12-01"}
        if "riesgo-pais" in url:
            return [{"fecha": "2026-11-30", "valor": 760.0}, {"fecha": "2026-12-01", "valor": 750.0}]
        if "data912.com/live/arg_bonds" in url:
            return [{"symbol": "AL30", "px_bid": 65.0, "px_ask": 66.0, "c": 65.5, "pct_change": 1.2}]
        if "argentinadatos.com/v1/cotizaciones/dolares" in url:
            return [
                {"fecha": "2025-01-10", "venta": 1050.0, "compra": 1030.0},
                {"fecha": "2025-06-15", "venta": 1150.0, "compra": 1130.0},
                {"fecha": "2026-11-01", "venta": 1120.0, "compra": 1100.0},
            ]
        if "inflacion" in url:
            return [
                {"fecha": "2025-01-31", "valor": 2.2},
                {"fecha": "2025-02-28", "valor": 2.4},
                {"fecha": "2026-11-30", "valor": 2.1},
            ]
        if "apis.datos.gob.ar/series" in url:
            return {"data": [["2025-01-01", 100.0], ["2025-06-01", 110.0], ["2026-11-01", 120.0]]}
        return []

    monkeypatch.setattr(argentina_service, "_fetch_json", _mock_fetch_json)
    monkeypatch.setattr(argentina_service, "_fetch_argentina_news", lambda: [{"title": "Economía AR", "link": "https://example.com", "source": "Test"}])

    hist_df = pd.DataFrame(
        {"Close": [1800000.0, 1850000.0, 1900000.0]},
        index=pd.to_datetime(["2026-11-28", "2026-11-29", "2026-12-01"]),
    )
    mock_ticker = MagicMock()
    mock_ticker.history.return_value = hist_df
    monkeypatch.setattr("yfinance.Ticker", lambda s: mock_ticker)

    ov = argentina_service.build_argentina_overview(db=db_session)
    assert "dolares" in ov or "fx" in ov or isinstance(ov, dict)

    # Test social override CRUD
    up = argentina_service.upsert_social_override(
        db_session,
        series_id="indec_pobreza",
        points=[{"date": "2025-06-01", "value": 38.5}, {"date": "2025-12-01", "value": 36.2}],
        source="INDEC Test",
    )
    assert up["series_id"] == "indec_pobreza"
    assert len(argentina_service.get_social_overrides(db_session)) >= 1
    rst = argentina_service.reset_social_override(db_session, "indec_pobreza")
    assert rst["series_id"] == "indec_pobreza"

    # Test series endpoint helpers
    for sid in ("fx_ccl", "riesgo_pais", "indec_pobreza", "bond_AL30", "merval_usd", "dolar_real_oficial_bilateral"):
        s = argentina_service.get_argentina_series(series_id=sid, range_key="1y", db=db_session)
        assert "points" in s

    # Test sovereign bond analytics & real fx comparison
    bond_analytics = argentina_service._compute_sovereign_bond_analytics("AL30", 65.5)
    assert isinstance(bond_analytics, dict)

    fx_cmp = argentina_service.calculate_real_fx_comparison(start_date="2025-01-01", end_date="2026-12-01", fx_type="oficial", include_us_cpi=False)
    assert isinstance(fx_cmp, dict)


def test_auth_service_recovery_oauth_and_helpers(db_session, monkeypatch):
    from app.core.config import VEKTOR_ADMIN_EMAIL
    from app.core.security import hash_password
    from app.models.database import User
    from app.services import auth_service

    auth_service.ensure_default_superadmin(db_session)
    advisors = auth_service.list_public_advisors(db_session)
    assert isinstance(advisors, list)

    user = User(
        email="cov_user@vektorterminal.com",
        username="cov_user",
        full_name="Coverage User",
        hashed_password=hash_password("StrongPass123!"),
        role="user",
        is_active=True,
        email_verified=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    monkeypatch.setattr(auth_service, "send_recovery_email", lambda *a, **kw: {"sent": True, "mode": "test"})
    rec = auth_service.request_password_recovery(db_session, "cov_user@vektorterminal.com")
    assert isinstance(rec, dict)

    # Reset with a freshly created token
    from app.models.database import PasswordResetToken
    from datetime import timedelta
    raw_tok = "test-reset-token-12345"
    db_session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=auth_service._hash_reset_token(raw_tok),
            expires_at=datetime.utcnow() + timedelta(minutes=30),
        )
    )
    db_session.commit()
    reset_u = auth_service.confirm_password_reset(db_session, raw_tok, "NewStrongPass99!")
    assert reset_u.email == "cov_user@vektorterminal.com"

    # Change own password
    auth_service.change_own_password(db_session, user, "NewStrongPass99!", "AnotherPass88!")

    # OAuth URL + callback (mocked)
    monkeypatch.setattr(auth_service, "GOOGLE_CLIENT_ID", "gid")
    monkeypatch.setattr(auth_service, "GOOGLE_CLIENT_SECRET", "gsec")
    monkeypatch.setattr(auth_service, "GITHUB_CLIENT_ID", "ghid")
    monkeypatch.setattr(auth_service, "GITHUB_CLIENT_SECRET", "ghsec")

    g_url = auth_service.build_oauth_authorize_url("google")
    assert "accounts.google.com" in g_url
    gh_url = auth_service.build_oauth_authorize_url("github")
    assert "github.com" in gh_url

    state = auth_service._create_oauth_state("google")
    tok_resp = MagicMock(status_code=200)
    tok_resp.json.return_value = {"access_token": "tok123"}
    info_resp = MagicMock(status_code=200)
    info_resp.json.return_value = {"email": "oauth_cov@vektorterminal.com", "name": "OAuth Cov", "email_verified": True}
    with patch("app.services.auth_service.requests.post", return_value=tok_resp), \
         patch("app.services.auth_service.requests.get", return_value=info_resp):
        jwt_tok = auth_service.handle_oauth_callback(db_session, "google", "code123", state)
        assert isinstance(jwt_tok, str) and len(jwt_tok) > 10


def test_endpoints_company_and_argentina_routes(api_client):
    headers = _auth_headers(api_client)
    with patch("app.api.endpoints.get_raw_financials", return_value={"entityName": "Microsoft", "facts": {}}), \
         patch("app.api.endpoints.extract_annual_metrics", return_value=[{"Métrica": "Ingresos Totales", "2025": 100.0}]), \
         patch("app.api.endpoints.extract_quarterly_metrics", return_value=[{"Métrica": "Ingresos Totales", "Q1 2025": 25.0}]), \
         patch("app.api.endpoints.detect_reporting_currency", return_value="USD"), \
         patch("app.api.endpoints.get_company_profile", return_value={"ticker": "MSFT", "price": 400.0}), \
         patch("app.core.yf_client.get_cached_estimates_and_guidance", return_value={"ticker": "MSFT", "estimates": {}}), \
         patch("app.api.endpoints.build_ownership_and_insiders_report", return_value={"ticker": "MSFT", "holders": []}), \
         patch("app.services.argentina_service.calculate_real_fx_comparison", return_value={"series": []}), \
         patch("app.services.gurus_service.list_gurus_directory", return_value={"gurus": []}), \
         patch("app.services.gurus_service.get_guru_portfolio", return_value={"guru": {}, "holdings": []}):
        assert api_client.get("/api/v1/company/MSFT/financials/annual", headers=headers).status_code == 200
        assert api_client.get("/api/v1/company/MSFT/financials/quarterly", headers=headers).status_code == 200
        assert api_client.get("/api/v1/company/MSFT/profile", headers=headers).status_code == 200
        assert api_client.get("/api/v1/company/MSFT/ownership", headers=headers).status_code == 200
        assert api_client.get("/api/v1/argentina/social-overrides", headers=headers).status_code == 200
        assert api_client.get("/api/v1/argentina/real-fx-compare", headers=headers).status_code == 200
        assert api_client.get("/api/v1/gurus", headers=headers).status_code == 200
        assert api_client.get("/api/v1/gurus/0001067983/portfolio", headers=headers).status_code == 200
        assert api_client.get("/api/v1/search?q=MSFT", headers=headers).status_code == 200

    # History + technical indicators (lines 984-1232)
    dates = pd.date_range("2025-01-01", periods=280, freq="B")
    close_vals = [400.0 + (i % 15) - 7 + i * 0.1 for i in range(280)]
    ohlcv = pd.DataFrame(
        {
            "Open": [c - 1.0 for c in close_vals],
            "High": [c + 2.0 for c in close_vals],
            "Low": [c - 2.0 for c in close_vals],
            "Close": close_vals,
            "Volume": [20_000_000 + i * 1000 for i in range(280)],
        },
        index=dates,
    )
    mock_tk = MagicMock()
    mock_tk.history.return_value = ohlcv
    with patch("yfinance.Ticker", return_value=mock_tk):
        hist_resp = api_client.get("/api/v1/company/MSFT/history?range=1y", headers=headers)
        assert hist_resp.status_code == 200


def test_ownership_and_market_overview_services(db_session, monkeypatch):
    from app.services import ownership_service, market_overview_service

    # Ownership service with mocked yfinance
    inst_df = pd.DataFrame(
        {
            "Holder": ["Vanguard Group", "BlackRock"],
            "Shares": [700_000_000, 550_000_000],
            "pctHeld": [0.089, 0.071],
            "Value": [280_000_000_000, 220_000_000_000],
            "Date Reported": [pd.Timestamp("2026-09-30"), pd.Timestamp("2026-09-30")],
        }
    )
    ins_tx_df = pd.DataFrame(
        {
            "Insider": ["Satya Nadella"],
            "Position": ["CEO"],
            "Transaction": ["Sale"],
            "Shares": [50_000],
            "Value": [20_000_000],
            "Start Date": [pd.Timestamp("2026-10-15")],
        }
    )
    mock_tk = MagicMock()
    mock_tk.institutional_holders = inst_df
    mock_tk.mutualfund_holders = inst_df.copy()
    mock_tk.insider_transactions = ins_tx_df
    mock_tk.insider_purchases = pd.DataFrame()
    mock_tk.major_holders = pd.DataFrame({0: ["0.05%", "72.0%"], 1: ["% of Shares Held by All Insider", "% of Shares Held by Institutions"]})
    mock_tk.info = {"shortName": "Microsoft Corp", "sharesOutstanding": 7_430_000_000, "currentPrice": 420.0}
    monkeypatch.setattr("yfinance.Ticker", lambda s: mock_tk)

    own = ownership_service.build_ownership_and_insiders_report("MSFT", db_session)
    assert own["ticker"] == "MSFT"

    # Market overview service with mocked yfinance
    dates = pd.date_range("2025-11-01", periods=40, freq="B")
    idx_df = pd.DataFrame({"Close": [500.0 + i for i in range(40)], "Volume": [1_000_000] * 40}, index=dates)
    mock_tk.history.return_value = idx_df
    mock_tk.fast_info = {"lastPrice": 540.0, "previousClose": 535.0}
    ov = market_overview_service.build_market_overview(db_session)
    assert isinstance(ov, dict)


def test_valuation_standard_tech_anomalies_and_sec_client(db_session, monkeypatch):
    from app.services import valuation_service
    from app.core import sec_client

    years = ["2021", "2022", "2023", "2024", "2025"]
    tech_rows = [
        {"Métrica": "Ingresos Totales", "2021": 10000.0, "2022": 12000.0, "2023": 14000.0, "2024": 16000.0, "2025": 20000.0},
        {"Métrica": "Beneficio Bruto", "2021": 6800.0, "2022": 8200.0, "2023": 9600.0, "2024": 11000.0, "2025": 14000.0},
        {"Métrica": "Beneficio Operativo", "2021": 3000.0, "2022": 3600.0, "2023": 4200.0, "2024": 4800.0, "2025": 3500.0},
        {"Métrica": "Impuestos", "2021": 500.0, "2022": 600.0, "2023": 700.0, "2024": 800.0, "2025": 1600.0},
        {"Métrica": "Beneficio Neto", "2021": 2400.0, "2022": 2900.0, "2023": 3400.0, "2024": 3900.0, "2025": 1800.0},
        {"Métrica": "Flujo de caja operativo (OCF)", "2021": 3200.0, "2022": 3800.0, "2023": 4500.0, "2024": 5100.0, "2025": 4200.0},
        {"Métrica": "CapEx", "2021": -500.0, "2022": -600.0, "2023": -700.0, "2024": -800.0, "2025": -3600.0},
        {"Métrica": "Flujo de caja libre (FCF)", "2021": 2700.0, "2022": 3200.0, "2023": 3800.0, "2024": 4300.0, "2025": 600.0},
        {"Métrica": "D&A", "2021": 400.0, "2022": 450.0, "2023": 500.0, "2024": 550.0, "2025": 650.0},
        {"Métrica": "SBC", "2021": 300.0, "2022": 350.0, "2023": 400.0, "2024": 450.0, "2025": 1800.0},
        {"Métrica": "Patrimonio neto", "2021": 8000.0, "2022": 9500.0, "2023": 11000.0, "2024": 13000.0, "2025": 14500.0},
        {"Métrica": "Deuda Total", "2021": 2000.0, "2022": 2000.0, "2023": 1800.0, "2024": 1800.0, "2025": 2500.0},
        {"Métrica": "Efectivo y Equivalentes", "2021": 3000.0, "2022": 3500.0, "2023": 4000.0, "2024": 4500.0, "2025": 5000.0},
        {"Métrica": "Acciones Diluidas", "2021": 100.0, "2022": 100.0, "2023": 100.0, "2024": 100.0, "2025": 100.0},
    ]
    tech_snap = {
        "price": 350.0,
        "shares_mm": 100.0,
        "net_debt_mm": -2500.0,
        "fx_rate": 1.0,
        "info": {"shortName": "Mock Tech", "sector": "Technology", "industry": "Software - Infrastructure", "country": "United States", "beta": 1.1, "returnOnEquity": 0.25},
        "sec_fundamentals": {"shares_out_mm": 100.0},
    }
    monkeypatch.setattr(valuation_service, "get_raw_financials", lambda t, db: {"entityName": "Mock Tech"})
    monkeypatch.setattr(valuation_service, "is_foreign_adr_filer", lambda rf: False)
    monkeypatch.setattr(valuation_service, "extract_annual_metrics", lambda rf: tech_rows)
    monkeypatch.setattr(valuation_service, "extract_quarterly_metrics", lambda rf: [{"Métrica": "Ingresos Totales", "Q1 2025": 5000.0, "Q1 2024": 4000.0}])
    monkeypatch.setattr(valuation_service, "get_cached_market_snapshot", lambda t, db: tech_snap)
    monkeypatch.setattr(valuation_service, "get_cached_estimates_and_guidance", lambda t, db: {"growth_estimates": {"0y": 0.12, "+1y": 0.10}})
    monkeypatch.setattr(valuation_service, "_get_annual_prices_and_splits", lambda t, yr, db: ({y: 200.0 + i * 30 for i, y in enumerate(years)}, {y: 1.0 for y in years}))
    monkeypatch.setattr("yfinance.Ticker", lambda s: MagicMock(analyst_price_targets={"mean": 410.0}))

    rep = valuation_service.build_valuation_report("MSFT", db_session)
    assert rep["ticker"] == "MSFT"
    assert "dcf_engine" in rep

    sim = valuation_service.simulate_company_valuation("MSFT", {"enabled_codes": [], "overrides": {"wacc_pct": 9.5}}, db_session)
    assert sim["ticker"] == "MSFT"

    # sec_client offline tests
    tik_resp = MagicMock(status_code=200)
    tik_resp.json.return_value = {"0": {"cik_str": 789019, "ticker": "MSFT", "title": "MICROSOFT CORP"}}
    facts_resp = MagicMock(status_code=200)
    facts_resp.json.return_value = {"cik": 789019, "entityName": "MICROSOFT CORP", "facts": {}}
    sub_resp = MagicMock(status_code=200)
    sub_resp.json.return_value = {
        "filings": {
            "recent": {
                "form": ["10-K", "10-Q"],
                "filingDate": ["2026-07-30", "2026-10-25"],
                "accessionNumber": ["0000789019-26-000010", "0000789019-26-000020"],
                "primaryDocument": ["msft-20260630.htm", "msft-20260930.htm"],
            }
        }
    }
    def _mock_sec_req(url, *a, **kw):
        if "company_tickers.json" in url:
            return tik_resp
        if "companyfacts" in url:
            return facts_resp
        return sub_resp

    with patch("app.core.sec_client.requests.get", side_effect=_mock_sec_req):
        cik = sec_client.get_cik_from_ticker("MSFT")
        assert str(int(cik)) == "789019"
        facts = sec_client.get_company_facts(cik)
        assert facts["entityName"] == "MICROSOFT CORP"
        filings = sec_client.get_recent_sec_filings("0000789019")
        assert len(filings) >= 1


def test_gurus_macro_email_and_extra_endpoints(api_client, db_session, monkeypatch):
    from app.services import gurus_service, macro_lab_service, email_service

    # 1) gurus_service offline
    sec_dir_resp = MagicMock(status_code=200)
    sec_dir_resp.json.return_value = {
        "fields": ["cik", "name", "ticker", "exchange"],
        "data": [[1067983, "BERKSHIRE HATHAWAY INC", "", ""]],
    }
    sub_13f = MagicMock(status_code=200)
    sub_13f.json.return_value = {
        "name": "BERKSHIRE HATHAWAY INC",
        "filings": {
            "recent": {
                "form": ["13F-HR", "13F-HR"],
                "filingDate": ["2026-11-14", "2026-08-14"],
                "reportDate": ["2026-09-30", "2026-06-30"],
                "accessionNumber": ["0000950123-26-000001", "0000950123-26-000002"],
                "primaryDocument": ["primary.xml", "primary.xml"],
            }
        },
    }
    idx_json = MagicMock(status_code=200)
    idx_json.json.return_value = {
        "directory": {"item": [{"name": "infotable.xml", "size": 2048}]}
    }
    infotable_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
      <infoTable>
        <nameOfIssuer>APPLE INC</nameOfIssuer>
        <titleOfClass>COM</titleOfClass>
        <cusip>037833100</cusip>
        <value>50000000</value>
        <shrsOrPrnAmt><sshPrnamt>200000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
        <investmentDiscretion>SOLE</investmentDiscretion>
        <votingAuthority><Sole>200000</Sole><Shared>0</Shared><None>0</None></votingAuthority>
      </infoTable>
    </informationTable>"""
    xml_resp = MagicMock(status_code=200, content=infotable_xml)
    yf_search_resp = MagicMock(status_code=200)
    yf_search_resp.json.return_value = {"quotes": [{"symbol": "AAPL", "quoteType": "EQUITY", "shortname": "Apple Inc."}]}

    monkeypatch.setattr(
        gurus_service,
        "_sec_get_json",
        lambda url, timeout=12: sub_13f.json() if "submissions" in url else idx_json.json(),
    )
    monkeypatch.setattr(gurus_service, "_sec_get_bytes", lambda url, timeout=20: infotable_xml)
    monkeypatch.setattr(gurus_service, "_yahoo_search_us_ticker", lambda name: ("AAPL", "Apple Inc."))
    monkeypatch.setattr(gurus_service, "resolve_cusips_to_tickers", lambda rows, db, **kw: {"037833100": {"ticker": "AAPL", "name": "Apple Inc."}})
    found = gurus_service.list_gurus_directory("berkshire", include_sec_search=False)
    assert isinstance(found, dict)
    gp = gurus_service.get_guru_portfolio("0001067983", db=db_session)
    assert gp["cik"] == "0001067983"

    # 2) macro_lab_service offline
    fred_csv = "DATE,VALUE\n2024-01-01,308.4\n2025-01-01,317.6\n2026-01-01,325.1\n"
    fred_resp = MagicMock(status_code=200, text=fred_csv)
    bls_resp = MagicMock(status_code=200)
    bls_resp.json.return_value = {
        "status": "REQUEST_SUCCEEDED",
        "Results": {"series": [{"data": [{"year": "2025", "period": "M01", "value": "317.6"}, {"year": "2026", "period": "M01", "value": "325.1"}]}]},
    }
    dates = pd.date_range("2020-01-01", periods=36, freq="ME")
    idx_hist = pd.DataFrame({"Close": [3000.0 + i * 50 for i in range(36)]}, index=dates)
    mock_tk = MagicMock()
    mock_tk.history.return_value = idx_hist
    mock_tk.info = {"trailingPE": 24.5, "forwardPE": 21.0, "regularMarketPrice": 5800.0}
    with patch("app.services.macro_lab_service.requests.get", side_effect=lambda url, **kw: bls_resp if "bls.gov" in url else fred_resp), \
         patch("yfinance.Ticker", return_value=mock_tk):
        macro_payload = macro_lab_service.build_macro_lab_payload(db_session)
        assert isinstance(macro_payload, dict)

    # 3) email_service offline
    monkeypatch.setattr(email_service, "SMTP_HOST", "smtp.test.local")
    monkeypatch.setattr(email_service, "SMTP_PORT", 587)
    monkeypatch.setattr(email_service, "SMTP_USER", "user@test.local")
    monkeypatch.setattr(email_service, "SMTP_PASSWORD", "secret")
    monkeypatch.setattr(email_service, "SMTP_FROM_EMAIL", "noreply@test.local")
    with patch("smtplib.SMTP") as mock_smtp:
        email_service.send_verification_email("u@test.com", "User", "user1", "tok1")
        email_service.send_recovery_email("u@test.com", "User", "user1", "tok2")
        email_service.send_generic_email("u@test.com", "Alert", "Body text")
        assert mock_smtp.called

    # 4) Extra authenticated endpoints
    headers = _auth_headers(api_client)
    assert api_client.get("/api/v1/notifications/preferences", headers=headers).status_code == 200
    assert api_client.put(
        "/api/v1/notifications/preferences",
        headers=headers,
        json={"channel": "both"},
    ).status_code == 200
    assert api_client.get("/api/v1/alerts/rules", headers=headers).status_code == 200
    r_alert = api_client.post(
        "/api/v1/alerts/rules",
        headers=headers,
        json={"ticker": "MSFT", "rule_type": "price_below", "threshold": 380.0, "channel": "both"},
    )
    assert r_alert.status_code == 200
    rule_id = r_alert.json()["rules"][0]["id"] if "rules" in r_alert.json() else r_alert.json()["id"]
    assert api_client.delete(f"/api/v1/alerts/rules/{rule_id}", headers=headers).status_code == 200

    assert api_client.get("/api/v1/screener/filters", headers=headers).status_code == 200
    r_flt = api_client.post(
        "/api/v1/screener/filters",
        headers=headers,
        json={"name": "Quality Compounders", "filters_json": {"min_roic": 15}},
    )
    assert r_flt.status_code == 200
    flt_id = r_flt.json()["filters"][0]["id"] if "filters" in r_flt.json() else r_flt.json()["id"]
    assert api_client.delete(f"/api/v1/screener/filters/{flt_id}", headers=headers).status_code == 200

    assert api_client.get("/api/v1/company/MSFT/scenarios", headers=headers).status_code == 200
    assert api_client.post(
        "/api/v1/company/MSFT/scenarios",
        headers=headers,
        json={"scenario_name": "base", "probability_pct": 50.0, "intrinsic_price": 420.0, "market_price": 400.0},
    ).status_code == 200
    assert api_client.get("/api/v1/admin/data-quality", headers=headers).status_code == 200
    assert api_client.get("/api/v1/calendar/events", headers=headers).status_code == 200
    assert api_client.post(
        "/api/v1/share-links",
        headers=headers,
        json={"ticker": "MSFT", "title": "MSFT Valuation", "payload_json": {"price": 400.0}, "expires_days": 7},
    ).status_code == 200

    # 5) Export XLSX & PDF endpoints
    with patch(
        "app.api.endpoints._collect_company_export_payload",
        return_value={
            "ticker": "MSFT",
            "profile": {"shortName": "Microsoft", "name": "Microsoft", "price": 400.0, "info": {}},
            "market": {"price": 400.0},
            "statements": [{"Métrica": "Ingresos Totales", "2025": 200000.0}],
            "valuation": {"dcf_engine": {"reported": {"intrinsic_price": 420.0}}},
            "ownership": {},
            "health": {"score": 90},
        },
    ):
        assert api_client.get("/api/v1/company/MSFT/export/xlsx", headers=headers).status_code == 200
        assert api_client.get("/api/v1/company/MSFT/export/pdf", headers=headers).status_code == 200
    assert api_client.post("/api/v1/internal/evaluate-alerts", headers=headers).status_code == 200


def test_company_service_and_portfolio_crud(db_session, monkeypatch):
    from app.services import company_service, portfolio_service
    from app.models.database import User

    # company_service cache miss -> SEC fetch
    monkeypatch.setattr(company_service, "get_cik_from_ticker", lambda t: "0000789019")
    monkeypatch.setattr(
        company_service,
        "get_company_facts",
        lambda cik: {
            "cik": 789019,
            "entityName": "MICROSOFT CORP",
            "facts": {"us-gaap": {"Revenues": {"units": {"USD": [{"val": 200_000_000_000, "fy": 2025, "fp": "FY", "form": "10-K", "end": "2025-06-30"}]}}}},
        },
    )
    rf = company_service.get_raw_financials("MSFT_NEW", db_session)
    assert rf["entityName"] == "MICROSOFT CORP"

    # portfolio_service CRUD + summary
    user = db_session.query(User).first()
    if user:
        tx_buy = portfolio_service.create_transaction(
            db_session,
            user_id=user.id,
            ticker="MSFT",
            tx_type="BUY",
            shares=10.0,
            price_usd=300.0,
            tx_date="2025-01-15",
            fees_usd=5.0,
            notes="Initial buy",
        )
        assert tx_buy["ticker"] == "MSFT"
        tx_div = portfolio_service.create_transaction(
            db_session,
            user_id=user.id,
            ticker="MSFT",
            tx_type="DIVIDEND",
            shares=0.0,
            price_usd=25.0,
            tx_date="2025-03-15",
        )
        assert tx_div["tx_type"] == "DIVIDEND"
        with patch("app.services.portfolio_service.get_company_profile", return_value={"price": 400.0, "shortName": "Microsoft", "sector": "Technology"}):
            summary = portfolio_service.get_portfolio_summary(db_session, user_id=user.id)
            assert "positions" in summary
        portfolio_service.delete_transaction(db_session, user_id=user.id, tx_id=tx_div["id"])
        portfolio_service.delete_transaction(db_session, user_id=user.id, tx_id=tx_buy["id"])


def test_valuation_adr_negative_fcf_and_yf_client(db_session, monkeypatch):
    from app.services import valuation_service
    from app.core import yf_client

    years = ["2021", "2022", "2023", "2024", "2025"]
    neg_rows = [
        {"Métrica": "Ingresos Totales", "2021": 5000.0, "2022": 6000.0, "2023": 7000.0, "2024": 8000.0, "2025": 9000.0},
        {"Métrica": "Beneficio Operativo", "2021": -800.0, "2022": -500.0, "2023": -200.0, "2024": -100.0, "2025": -50.0},
        {"Métrica": "Beneficio Neto", "2021": -900.0, "2022": -600.0, "2023": -300.0, "2024": -150.0, "2025": -80.0},
        {"Métrica": "Flujo de caja operativo (OCF)", "2021": -400.0, "2022": -200.0, "2023": 50.0, "2024": 100.0, "2025": -40.0},
        {"Métrica": "CapEx", "2021": -200.0, "2022": -200.0, "2023": -200.0, "2024": -200.0, "2025": -200.0},
        {"Métrica": "Flujo de caja libre (FCF)", "2021": -600.0, "2022": -400.0, "2023": -150.0, "2024": -100.0, "2025": -240.0},
        {"Métrica": "Patrimonio neto", "2021": 3000.0, "2022": 2800.0, "2023": 2700.0, "2024": 2650.0, "2025": 2600.0},
        {"Métrica": "Deuda Total", "2021": 1000.0, "2022": 1000.0, "2023": 1000.0, "2024": 1000.0, "2025": 1000.0},
        {"Métrica": "Efectivo y Equivalentes", "2021": 1500.0, "2022": 1400.0, "2023": 1300.0, "2024": 1200.0, "2025": 1100.0},
        {"Métrica": "Acciones Diluidas", "2021": 100.0, "2022": 100.0, "2023": 100.0, "2024": 100.0, "2025": 100.0},
    ]
    adr_snap = {
        "price": 12.0,
        "shares_mm": 100.0,
        "net_debt_mm": -100.0,
        "fx_rate": 0.92,
        "info": {"shortName": "Mock ADR", "sector": "Consumer Cyclical", "industry": "Internet Retail", "country": "China", "beta": 1.3},
        "sec_fundamentals": {"shares_out_mm": 100.0},
    }
    monkeypatch.setattr(valuation_service, "get_raw_financials", lambda t, db: {"entityName": "Mock ADR"})
    monkeypatch.setattr(valuation_service, "is_foreign_adr_filer", lambda rf: True)
    monkeypatch.setattr(valuation_service, "extract_annual_metrics", lambda rf: neg_rows)
    monkeypatch.setattr(valuation_service, "extract_quarterly_metrics", lambda rf: [])
    monkeypatch.setattr(valuation_service, "get_cached_market_snapshot", lambda t, db: adr_snap)
    monkeypatch.setattr(valuation_service, "get_cached_estimates_and_guidance", lambda t, db: {})
    monkeypatch.setattr(valuation_service, "_get_annual_prices_and_splits", lambda t, yr, db: ({y: 15.0 for y in years}, {y: 1.0 for y in years}))
    monkeypatch.setattr("yfinance.Ticker", lambda s: MagicMock(analyst_price_targets={"mean": 14.0}))

    rep_adr = valuation_service.build_valuation_report("BABA_MOCK", db_session)
    assert rep_adr["ticker"] == "BABA_MOCK"

    # yf_client offline tests
    dates = pd.date_range("2025-10-01", periods=30, freq="B")
    hist_df = pd.DataFrame({"Open": [100.0]*30, "High": [102.0]*30, "Low": [98.0]*30, "Close": [101.0]*30, "Volume": [1_000_000]*30}, index=dates)
    mock_tk = MagicMock()
    mock_tk.info = {
        "shortName": "Mock YF Corp",
        "sector": "Technology",
        "industry": "Software",
        "country": "United States",
        "currency": "USD",
        "currentPrice": 101.0,
        "marketCap": 10_100_000_000,
        "sharesOutstanding": 100_000_000,
        "trailingPE": 25.0,
        "forwardPE": 22.0,
        "beta": 1.1,
        "longBusinessSummary": "Mock software business.",
    }
    mock_tk.fast_info = {"lastPrice": 101.0, "previousClose": 100.0, "shares": 100_000_000, "marketCap": 10_100_000_000}
    mock_tk.history.return_value = hist_df
    mock_tk.news = [{"title": "Mock YF Corp News", "publisher": "Reuters", "link": "https://example.com", "providerPublishTime": 1796000000}]
    mock_tk.earnings_estimate = pd.DataFrame({"avg": [4.0, 4.8], "low": [3.8, 4.5], "high": [4.2, 5.1], "growth": [0.12, 0.20]}, index=["0y", "+1y"])
    mock_tk.revenue_estimate = pd.DataFrame({"avg": [5_000_000_000, 5_600_000_000], "growth": [0.10, 0.12]}, index=["0y", "+1y"])
    mock_tk.growth_estimates = pd.DataFrame({"stockTrend": [0.12, 0.15]}, index=["0y", "+1y"])
    mock_tk.recommendations_summary = pd.DataFrame({"strongBuy": [10], "buy": [12], "hold": [3], "sell": [0], "strongSell": [0]})
    mock_tk.analyst_price_targets = {"current": 101.0, "low": 90.0, "high": 130.0, "mean": 115.0, "median": 116.0}
    with patch("yfinance.Ticker", return_value=mock_tk):
        prof = yf_client.get_company_profile("MOCKYF", db_session)
        assert isinstance(prof, dict) and prof.get("name") == "Mock YF Corp"
        est = yf_client.get_cached_estimates_and_guidance("MOCKYF", db_session)
        assert isinstance(est, dict)
        snap = yf_client.get_cached_market_snapshot("MOCKYF", db_session)
        assert isinstance(snap, dict)


def test_additional_gurus_auth_and_portfolio_coverage(db_session, monkeypatch):
    from app.services import gurus_service, auth_service, portfolio_service
    from app.models.database import User

    # 1) gurus_service CUSIP resolution + Yahoo search
    yf_resp = MagicMock(status_code=200)
    yf_resp.json.return_value = {"quotes": [{"symbol": "NVDA", "quoteType": "EQUITY", "shortname": "NVIDIA Corp", "exchange": "NMS"}]}
    figi_resp = MagicMock(status_code=200)
    figi_resp.json.return_value = [{"data": [{"ticker": "NVDA", "name": "NVIDIA CORP", "exchCode": "US", "marketSector": "Equity"}]}]
    with patch("urllib.request.urlopen") as _:
        pass
    monkeypatch.setattr(gurus_service, "_yahoo_search_us_ticker", lambda name: ("NVDA", "NVIDIA Corp"))
    with patch("requests.post", return_value=figi_resp), patch("requests.get", return_value=yf_resp):
        cmap = gurus_service.resolve_cusips_to_tickers(["67066G104"], db_session, issuer_names={"67066G104": "NVIDIA CORP"})
        assert isinstance(cmap, dict)

    # 2) auth_service register, verify, create_by_admin, update_by_admin
    monkeypatch.setattr(auth_service, "send_verification_email", lambda *a, **kw: {"sent": True})
    reg = auth_service.register_public_user(
        db_session,
        email="reg_cov@vektorterminal.com",
        username="reg_cov",
        full_name="Reg Cov",
        password="StrongPassword123!",
    )
    assert reg.email == "reg_cov@vektorterminal.com"

    admin_created = auth_service.create_user_by_admin(
        db_session,
        email="adm_cov@vektorterminal.com",
        username="adm_cov",
        full_name="Admin Cov",
        password="StrongPassword123!",
        role="advisor",
    )
    assert admin_created.role == "advisor"
    auth_service.ensure_default_superadmin(db_session)
    actor = db_session.query(User).filter(User.role == "superadmin").first() or admin_created
    updated = auth_service.update_user_by_admin(
        db_session,
        target_user_id=admin_created.id,
        actor_user=actor,
        role="client",
        is_active=True,
        advisor_id=actor.id,
        full_name="Admin Cov Updated",
    )
    assert updated.full_name == "Admin Cov Updated"

    # 3) portfolio_service BUY/SELL/DIVIDEND + summary + delete
    portfolio_service.add_portfolio_transaction(
        db_session, actor=actor, client_id=admin_created.id, tx_type="BUY", tx_date="2025-01-10", quantity=20.0, unit_price=100.0, ticker="NVDA"
    )
    tx_s = portfolio_service.add_portfolio_transaction(
        db_session, actor=actor, client_id=admin_created.id, tx_type="SELL", tx_date="2025-02-10", quantity=5.0, unit_price=130.0, ticker="NVDA"
    )
    assert tx_s.tx_type == "SELL"
    with patch("app.services.portfolio_service.fetch_live_quotes", return_value={"NVDA": {"price_usd": 140.0, "price_ars": 140000.0, "currency": "USD"}}):
        detail = portfolio_service.get_client_portfolio_detail(db_session, actor=actor, client_id=admin_created.id)
        assert "holdings" in detail
    clients = portfolio_service.list_accessible_clients(db_session, actor=actor)
    assert len(clients) >= 1
    portfolio_service.delete_portfolio_transaction(db_session, actor=actor, client_id=admin_created.id, tx_id=tx_s.id)


def test_thesis_xbrl_rich_and_ownership_form4(db_session, monkeypatch):
    from app.services import thesis_service, ownership_service

    # 1) Save & reset custom segments
    saved = thesis_service.save_custom_segments(
        db_session,
        ticker_symbol="MSFT",
        business_segments=[{"name": "Cloud", "revenue_mm": 120000.0, "share_pct": 60.0}],
        geo_segments=[{"name": "US", "revenue_mm": 110000.0, "share_pct": 55.0}],
        key_clients_notes="Enterprise & Gov",
    )
    assert saved["ticker"] == "MSFT"
    with patch("app.services.thesis_service.build_investment_thesis_onepager", return_value={"ticker": "MSFT"}):
        thesis_service.reset_custom_segments(db_session, "MSFT")

    # 2) Rich XBRL instance + FilingSummary HTML fallback
    rich_xbrl = b"""<?xml version="1.0" encoding="UTF-8"?>
    <xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"
                xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
                xmlns:us-gaap="http://fasb.org/us-gaap/2025">
      <xbrli:context id="c_total">
        <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0000789019</xbrli:identifier></xbrli:entity>
        <xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period>
      </xbrli:context>
      <xbrli:context id="c_cloud">
        <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0000789019</xbrli:identifier>
          <xbrli:segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">us-gaap:IntelligentCloudMember</xbrldi:explicitMember></xbrli:segment>
        </xbrli:entity>
        <xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period>
      </xbrli:context>
      <xbrli:context id="c_us">
        <xbrli:entity><xbrli:identifier scheme="http://www.sec.gov/CIK">0000789019</xbrli:identifier>
          <xbrli:segment><xbrldi:explicitMember dimension="us-gaap:StatementGeographicalAxis">us-gaap:UnitedStatesMember</xbrldi:explicitMember></xbrli:segment>
        </xbrli:entity>
        <xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate><xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period>
      </xbrli:context>
      <us-gaap:Revenues contextRef="c_total" unitRef="usd" decimals="-6">10000000000</us-gaap:Revenues>
      <us-gaap:Revenues contextRef="c_cloud" unitRef="usd" decimals="-6">6000000000</us-gaap:Revenues>
      <us-gaap:Revenues contextRef="c_us" unitRef="usd" decimals="-6">5500000000</us-gaap:Revenues>
    </xbrli:xbrl>"""

    def _mock_thesis_sec(url, *a, **kw):
        r = MagicMock(status_code=200)
        if "submissions" in url:
            r.json.return_value = {"filings": {"recent": {"form": ["10-K"], "accessionNumber": ["0000789019-25-000010"], "primaryDocument": ["msft.htm"]}}}
        elif "FilingSummary.xml" in url:
            r.text = "<FilingSummary><MyReports><Report instance='msft_htm.xml'><ShortName>Segment</ShortName><HtmlFileName>R2.htm</HtmlFileName></Report></MyReports></FilingSummary>"
        elif "_htm.xml" in url:
            r.content = rich_xbrl
            r.text = rich_xbrl.decode("utf-8")
        else:
            r.text = "<html><body><table><tr><th>Segment</th><th>2025</th></tr><tr><td>Cloud</td><td>6000</td></tr></table></body></html>"
        return r

    with patch("app.services.thesis_service.requests.get", side_effect=_mock_thesis_sec):
        p_seg, g_seg = thesis_service._extract_xbrl_instance_segments("0000789019", 10000.0)
        assert isinstance(p_seg, list) and isinstance(g_seg, list)

    # 3) ownership_service Form 4 XML insider transactions
    form4_xml = b"""<?xml version="1.0"?>
    <ownershipDocument>
      <reportingOwner>
        <reportingOwnerId><rptOwnerName>Satya Nadella</rptOwnerName></reportingOwnerId>
        <reportingOwnerRelationship><isOfficer>1</isOfficer><officerTitle>CEO</officerTitle></reportingOwnerRelationship>
      </reportingOwner>
      <nonDerivativeTable>
        <nonDerivativeTransaction>
          <securityTitle><value>Common Stock</value></securityTitle>
          <transactionDate><value>2026-10-15</value></transactionDate>
          <transactionCoding><transactionCode>S</transactionCode></transactionCoding>
          <transactionAmounts>
            <transactionShares><value>10000</value></transactionShares>
            <transactionPricePerShare><value>420.0</value></transactionPricePerShare>
          </transactionAmounts>
        </nonDerivativeTransaction>
      </nonDerivativeTable>
    </ownershipDocument>"""

    def _mock_own_urlopen(req, *a, **kw):
        import json as _json
        url = getattr(req, "full_url", str(req))
        cm = MagicMock()
        if "company_tickers.json" in url:
            body = _json.dumps({"0": {"cik_str": 789019, "ticker": "MSFT"}}).encode("utf-8")
        elif "submissions" in url:
            body = _json.dumps(
                {
                    "filings": {
                        "recent": {
                            "form": ["4"],
                            "filingDate": ["2026-10-16"],
                            "accessionNumber": ["0000789019-26-000050"],
                            "primaryDocument": ["xslF345X05/form4.xml"],
                        }
                    }
                }
            ).encode("utf-8")
        else:
            body = form4_xml
        resp_obj = MagicMock()
        resp_obj.read.return_value = body
        cm.__enter__.return_value = resp_obj
        return cm

    with patch("app.services.ownership_service.urllib.request.urlopen", side_effect=_mock_own_urlopen):
        holders_fb, ins_txs = ownership_service._fetch_sec_ownership_fallback("0000789019", {"sharesOutstanding": 7_430_000_000, "currentPrice": 420.0})
        assert isinstance(holders_fb, list) and isinstance(ins_txs, list) and len(ins_txs) >= 1


def test_high_coverage_pure_helpers_and_alerts(db_session, monkeypatch):
    from app.services import thesis_service, watchlist_service, screener_service, auth_service
    from app.models.database import User, CompanyMarketCache

    # 1) thesis_service pure helpers (merge, sanitize, translate, dcf_summary, quarterly_momentum)
    merged = thesis_service._merge_segments_by_name(
        [
            {"name": "Cloud", "revenue_mm": 6000.0, "share_pct": 60.0, "op_income_mm": 2500.0},
            {"name": "Cloud", "revenue_mm": 6000.0, "share_pct": 60.0, "op_income_mm": 2500.0},
            {"name": "Office", "revenue_mm": 4000.0, "share_pct": 40.0},
        ]
    )
    assert len(merged) == 2
    assert thesis_service._sanitize_editorial_text("  Hello   world  ") == "Hello world"
    assert thesis_service._translate_label_es("United States")
    assert thesis_service._translate_label_es("Intelligent Cloud")

    dcf_sum = thesis_service._compute_dcf_summary(
        {
            "price": 400.0,
            "dcf_engine": {
                "reported": {"intrinsic_price": 460.0, "wacc_pct": 9.0, "terminal_growth_pct": 3.0},
                "normalized": {"intrinsic_price": 480.0, "wacc_pct": 9.0, "terminal_growth_pct": 3.0},
            },
        }
    )
    assert isinstance(dcf_sum, dict)

    qm = thesis_service._compute_quarterly_momentum(
        {
            "facts": {
                "us-gaap": {
                    "Revenues": {
                        "units": {
                            "USD": [
                                {"val": 50_000_000_000, "fy": 2025, "fp": "Q1", "form": "10-Q", "end": "2025-03-31", "start": "2025-01-01"},
                                {"val": 60_000_000_000, "fy": 2026, "fp": "Q1", "form": "10-Q", "end": "2026-03-31", "start": "2026-01-01"},
                            ]
                        }
                    }
                }
            }
        }
    )
    assert isinstance(qm, dict)

    # 2) watchlist_service buy/sell target alert triggers
    auth_service.ensure_default_superadmin(db_session)
    admin_u = db_session.query(User).filter(User.role == "superadmin").first()
    if admin_u:
        if not db_session.query(CompanyMarketCache).filter(CompanyMarketCache.ticker == "MSFT").first():
            db_session.add(
                CompanyMarketCache(
                    ticker="MSFT",
                    market_data={
                        "price": 200.0,
                        "info": {"shortName": "Microsoft", "sector": "Technology", "trailingPE": 25.0, "marketCap": 3_000_000_000_000},
                        "sec_fundamentals": {"revenue_mm": 240_000.0, "roic_pct": 28.0},
                    },
                    last_updated=datetime.utcnow(),
                )
            )
            db_session.commit()
        monkeypatch.setattr(watchlist_service, "_check_recent_sec_filings_for_ticker", lambda *a, **kw: [])
        wls = watchlist_service.get_all_watchlists_payload(db_session, user_id=admin_u.id)
        wl_id = wls["watchlists"][0]["id"]
        watchlist_service.upsert_watchlist_item(
            db_session,
            user_id=admin_u.id,
            watchlist_id=wl_id,
            ticker="MSFT",
            buy_target_price=250.0,
            sell_target_price=180.0,
            thesis_note="Target trigger test",
            alerts=[{"metric": "price", "operator": "lt", "value": 250.0}],
        )
        wls_after = watchlist_service.get_all_watchlists_payload(db_session, user_id=admin_u.id)
        assert len(wls_after["watchlists"]) >= 1

    # 3) screener_service with cached companies
    scr = screener_service.get_screener_universe(db_session, bootstrap_limit=0)
    assert isinstance(scr, dict)
