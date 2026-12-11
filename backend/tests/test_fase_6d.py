"""Tests para Fase 6D: Calendario unificado (N8), Enlaces compartibles (N9) y Asistente 10-K (N7)."""

from datetime import datetime
from app.core.config import VEKTOR_ADMIN_EMAIL, VEKTOR_ADMIN_PASSWORD
from app.models.database import CompanyData, CompanyMarketCache


def test_calendar_share_links_and_filing_qa(api_client, db_session):
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": VEKTOR_ADMIN_EMAIL, "password": VEKTOR_ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    db_session.add(
        CompanyMarketCache(
            ticker="MSFT",
            market_data={"price": 440.0, "info": {"exDividendDate": 1893456000}},
            last_updated=datetime.utcnow(),
        )
    )
    db_session.add(
        CompanyData(
            ticker="MSFT",
            cik="0000789019",
            raw_facts={"entityName": "MICROSOFT CORP", "cik": "0000789019"},
            last_updated=datetime.utcnow(),
        )
    )
    db_session.commit()

    # N8: Calendario unificado
    cal = api_client.get("/api/v1/calendar/events", headers=headers)
    assert cal.status_code == 200
    assert len(cal.json()["events"]) >= 1

    # N9: Share link + lectura pública sin token
    sl = api_client.post(
        "/api/v1/share-links",
        headers=headers,
        json={
            "ticker": "MSFT",
            "title": "Tesis MSFT Q4",
            "payload_json": {"fair_value": 520.0},
            "expires_days": 7,
        },
    )
    assert sl.status_code == 200
    tok = sl.json()["token"]

    pub = api_client.get(f"/api/v1/public/share/{tok}")
    assert pub.status_code == 200
    assert pub.json()["ticker"] == "MSFT"
    assert pub.json()["data"]["fair_value"] == 520.0

    # N7: Asistente 10-K/20-F
    qa = api_client.post(
        "/api/v1/company/MSFT/filing-qa",
        headers=headers,
        json={"question": "¿Cuál es el nombre oficial y CIK en SEC?"},
    )
    assert qa.status_code == 200
    assert "MICROSOFT CORP" in qa.json()["answer"]
    assert len(qa.json()["citations"]) >= 1
