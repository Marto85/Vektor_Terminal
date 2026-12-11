"""Tests unitarios del módulo Gurús de Inversión (Etapas 1-3)."""

from app.data.gurus_catalog import GURU_CATEGORIES, GURUS_BY_CIK, GURUS_CATALOG
from app.models.database import Base, CusipTickerMap, GuruPortfolioCache


def test_etapa1_gurus_catalog_integrity_and_db_models():
    assert len(GURUS_CATALOG) >= 50
    cat_ids = {c["id"] for c in GURU_CATEGORIES}
    assert cat_ids == {"garp", "value", "aggressive_growth", "other"}

    seen_ciks = set()
    for g in GURUS_CATALOG:
        assert len(g["cik"]) == 10 and g["cik"].isdigit()
        assert g["cik"] not in seen_ciks
        seen_ciks.add(g["cik"])
        assert g["category"] in cat_ids
        assert len(g["fund_name"].strip()) > 2
        assert len(g["manager_name"].strip()) > 2

    assert len(GURUS_BY_CIK) == len(GURUS_CATALOG)
    assert GURUS_BY_CIK["0002026053"]["manager_name"] == "Bill Ackman"
    assert GuruPortfolioCache.__tablename__ in Base.metadata.tables
    assert CusipTickerMap.__tablename__ in Base.metadata.tables


def test_13f_nt_redirect_single_vs_multi_manager(monkeypatch):
    from app.services import gurus_service

    submissions = {
        "filings": {
            "recent": {
                "form": ["13F-NT", "13F-HR"],
                "accessionNumber": ["0001172661-26-005428", "0001172661-26-002000"],
                "reportDate": ["2026-09-30", "2026-03-31"],
                "primaryDocument": ["primary_doc.xml", "primary_doc.xml"],
            }
        }
    }
    single_xml = b"""<edgarSubmission><formData><coverPage><otherManagersInfo>
        <otherManager><cik>0002026053</cik><name>PERSHING SQUARE INC.</name></otherManager>
    </otherManagersInfo></coverPage></formData></edgarSubmission>"""
    monkeypatch.setattr(gurus_service, "_sec_get_bytes", lambda url, timeout=10: single_xml)
    assert gurus_service._extract_13f_nt_redirect_cik("0001336528", submissions, "2026-03-31") == "0002026053"

    multi_xml = b"""<edgarSubmission><formData><coverPage><otherManagersInfo>
        <otherManager><cik>0001001085</cik><name>Brookfield</name></otherManager>
        <otherManager><cik>0001234567</cik><name>Russell</name></otherManager>
    </otherManagersInfo></coverPage></formData></edgarSubmission>"""
    monkeypatch.setattr(gurus_service, "_sec_get_bytes", lambda url, timeout=10: multi_xml)
    assert gurus_service._extract_13f_nt_redirect_cik("0000949509", submissions, "2026-06-30") is None


def test_etapa2_directory_searches_both_fund_and_manager():
    from app.services.gurus_service import list_gurus_directory

    res_ackman = list_gurus_directory(q="Ackman")
    assert res_ackman["total_matched"] == 1
    garp = next(c for c in res_ackman["categories"] if c["id"] == "garp")
    assert garp["items"][0]["fund_name"].startswith("Pershing Square")

    res_burry = list_gurus_directory(q="Burry")
    assert res_burry["total_matched"] == 1
    assert res_burry["categories"][1]["items"][0]["cik"] == "0001649339"


def test_etapa2_parse_13f_xml_scale_consolidation_and_qoq():
    from app.services.gurus_service import compute_qoq_holdings, parse_13f_infotable_xml

    # XML post-2023 (USD exactos) con 2 sub-managers para el mismo CUSIP de AAPL
    xml_curr = b"""<?xml version="1.0" encoding="UTF-8"?>
    <informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
      <infoTable>
        <nameOfIssuer>APPLE INC</nameOfIssuer>
        <titleOfClass>COM</titleOfClass>
        <cusip>037833100</cusip>
        <value>200000000</value>
        <shrsOrPrnAmt><sshPrnamt>1000000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
      <infoTable>
        <nameOfIssuer>APPLE INC</nameOfIssuer>
        <titleOfClass>COM</titleOfClass>
        <cusip>037833100</cusip>
        <value>100000000</value>
        <shrsOrPrnAmt><sshPrnamt>500000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
      <infoTable>
        <nameOfIssuer>ALPHABET INC</nameOfIssuer>
        <titleOfClass>CL A</titleOfClass>
        <cusip>02079K305</cusip>
        <value>50000000</value>
        <shrsOrPrnAmt><sshPrnamt>250000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
    </informationTable>"""

    # XML pre-2023 (en miles USD) con AAPL (1,200,000 sh -> add) y META (vendida -> exit)
    xml_prev = b"""<?xml version="1.0" encoding="UTF-8"?>
    <informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
      <infoTable>
        <nameOfIssuer>APPLE INC</nameOfIssuer>
        <titleOfClass>COM</titleOfClass>
        <cusip>037833100</cusip>
        <value>200000</value>
        <shrsOrPrnAmt><sshPrnamt>1200000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
      <infoTable>
        <nameOfIssuer>META PLATFORMS INC</nameOfIssuer>
        <titleOfClass>CL A</titleOfClass>
        <cusip>30303M102</cusip>
        <value>80000</value>
        <shrsOrPrnAmt><sshPrnamt>200000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
      </infoTable>
    </informationTable>"""

    curr = parse_13f_infotable_xml(xml_curr, filing_date="2026-11-14")
    prev = parse_13f_infotable_xml(xml_prev, filing_date="2022-11-14")

    assert len(curr) == 2
    aapl_c = next(r for r in curr if r["cusip"] == "037833100")
    assert aapl_c["shares"] == 1_500_000.0
    assert aapl_c["value_usd"] == 300_000_000.0
    assert prev[0]["value_usd"] == 200_000_000.0  # miles * 1000

    qoq = compute_qoq_holdings(
        curr,
        prev,
        cusip_map={"037833100": {"ticker": "AAPL"}, "02079K305": {"ticker": "GOOGL"}, "30303M102": {"ticker": "META"}},
    )
    assert qoq["total_value_usd"] == 350_000_000.0
    assert qoq["activity_counts"]["add"] == 1
    assert qoq["activity_counts"]["new"] == 1
    assert qoq["activity_counts"]["exit"] == 1

    aapl_h = next(h for h in qoq["holdings"] if h["ticker"] == "AAPL")
    assert aapl_h["action"] == "add"
    assert aapl_h["shares_delta"] == 300_000.0
    assert aapl_h["shares_delta_pct"] == 25.0

    googl_h = next(h for h in qoq["holdings"] if h["ticker"] == "GOOGL")
    assert googl_h["action"] == "new"

    assert len(qoq["exits"]) == 1
    assert qoq["exits"][0]["ticker"] == "META"
    assert qoq["exits"][0]["action"] == "exit"


def test_etapa3_gurus_endpoints_with_auth(api_client, monkeypatch):
    from app.core.security import create_access_token

    token = create_access_token(user_id=1, email="admin@vektorterminal.local", role="superadmin")
    headers = {"Authorization": f"Bearer {token}"}

    r_dir = api_client.get("/api/v1/gurus?q=Ackman", headers=headers)
    assert r_dir.status_code == 200
    body = r_dir.json()
    assert body["total_matched"] == 1
    assert body["categories"][0]["items"][0]["manager_name"] == "Bill Ackman"

    fake_portfolio = {
        "cik": "0001336528",
        "fund_name": "Pershing Square Capital Management, L.P.",
        "manager_name": "Bill Ackman",
        "category": "garp",
        "latest_filing": {"form": "13F-HR", "report_date": "2026-03-31", "filing_date": "2026-05-15", "accession": "0001336528-26-000001"},
        "previous_filing": {"form": "13F-HR", "report_date": "2025-12-31", "filing_date": "2026-02-14", "accession": "0001336528-25-000004"},
        "total_value_usd": 1000000000.0,
        "prev_total_value_usd": 900000000.0,
        "holdings_count": 1,
        "top10_concentration_pct": 100.0,
        "activity_counts": {"new": 1, "add": 0, "trim": 0, "hold": 0, "exit": 0},
        "holdings": [{"cusip": "594918104", "ticker": "MSFT", "issuer_name": "MICROSOFT CORP", "weight_pct": 100.0, "action": "new"}],
        "exits": [],
    }
    monkeypatch.setattr("app.services.gurus_service.get_guru_portfolio", lambda cik, db, force_refresh=False, report_date=None: fake_portfolio)

    r_port = api_client.get("/api/v1/gurus/0001336528/portfolio", headers=headers)
    assert r_port.status_code == 200
    p_json = r_port.json()
    assert p_json["manager_name"] == "Bill Ackman"
    assert p_json["holdings"][0]["ticker"] == "MSFT"

    r_bad = api_client.get("/api/v1/gurus/abc/portfolio", headers=headers)
    assert r_bad.status_code == 400
