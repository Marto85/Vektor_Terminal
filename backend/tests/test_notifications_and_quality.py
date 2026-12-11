"""Tests para Fase 6B: notificaciones multi-canal (N1) y centro de calidad de datos (N10)."""

from datetime import datetime
from app.core.config import VEKTOR_ADMIN_EMAIL, VEKTOR_ADMIN_PASSWORD
from app.models.database import CompanyMarketCache


def test_notifications_preferences_rules_and_data_quality(api_client, db_session, monkeypatch):
    from app.services import notifications_service

    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": VEKTOR_ADMIN_EMAIL, "password": VEKTOR_ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # 1. Preferencia de canal: email | push | both | none
    p0 = api_client.get("/api/v1/notifications/preferences", headers=headers)
    assert p0.status_code == 200
    assert p0.json()["channel"] in ("email", "push", "both", "none")

    p_both = api_client.put("/api/v1/notifications/preferences", headers=headers, json={"channel": "both"})
    assert p_both.status_code == 200
    assert p_both.json()["channel"] == "both"

    p_bad = api_client.put("/api/v1/notifications/preferences", headers=headers, json={"channel": "sms"})
    assert p_bad.status_code == 400

    # 2. Push subscription
    sub = api_client.post(
        "/api/v1/notifications/push-subscribe",
        headers=headers,
        json={"endpoint": "https://push.example.com/sub/abc", "p256dh": "k1", "auth": "a1"},
    )
    assert sub.status_code == 200
    assert sub.json()["status"] == "subscribed"

    # 3. Alert rule + evaluation
    db_session.add(
        CompanyMarketCache(
            ticker="MSFT",
            market_data={"price": 390.0, "info": {"trailingPE": 28.0}},
            last_updated=datetime.utcnow(),
        )
    )
    db_session.commit()

    rule_res = api_client.post(
        "/api/v1/alerts/rules",
        headers=headers,
        json={"ticker": "MSFT", "rule_type": "price_below", "threshold": 400.0, "channel": "both"},
    )
    assert rule_res.status_code == 200
    rule_id = rule_res.json()["id"]

    sent_emails = []
    monkeypatch.setattr(notifications_service, "send_generic_email", lambda **kw: sent_emails.append(kw) or {"delivery": "mock"})

    eval_res = api_client.post("/api/v1/internal/evaluate-alerts", headers=headers)
    assert eval_res.status_code == 200
    assert eval_res.json()["triggered"] == 1
    assert len(sent_emails) == 1

    rules_list = api_client.get("/api/v1/alerts/rules", headers=headers)
    assert rules_list.status_code == 200 and len(rules_list.json()["rules"]) == 1

    del_res = api_client.delete(f"/api/v1/alerts/rules/{rule_id}", headers=headers)
    assert del_res.status_code == 200

    # 4. Data Quality Center (N10)
    dq = api_client.get("/api/v1/admin/data-quality", headers=headers)
    assert dq.status_code == 200
    assert len(dq.json()["caches"]) == 5
