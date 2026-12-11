"""Tests para Fase 6C: Escenarios DCF guardables (N2), filtros Screener (N5) y Renta Fija en carteras (N6)."""

from datetime import datetime
from app.core.config import VEKTOR_ADMIN_EMAIL, VEKTOR_ADMIN_PASSWORD
from app.models.database import CompanyMarketCache


def test_scenarios_and_saved_screener_filters(api_client):
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": VEKTOR_ADMIN_EMAIL, "password": VEKTOR_ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # N2: Guardar escenarios Bear (25%), Base (50%), Bull (25%)
    for scen, prob, px in [("bear", 25.0, 300.0), ("base", 50.0, 450.0), ("bull", 25.0, 600.0)]:
        r = api_client.post(
            "/api/v1/company/MSFT/scenarios",
            headers=headers,
            json={
                "scenario_name": scen,
                "probability_pct": prob,
                "intrinsic_price": px,
                "market_price": 440.0,
                "params_json": {"rev_growth_pct": 10.0},
            },
        )
        assert r.status_code == 200

    scens = api_client.get("/api/v1/company/MSFT/scenarios", headers=headers)
    assert scens.status_code == 200
    assert scens.json()["weighted_intrinsic_price"] == 450.0
    assert len(scens.json()["scenarios"]) == 3

    # N5: Guardar, listar y eliminar filtro de Screener
    f_res = api_client.post(
        "/api/v1/screener/filters",
        headers=headers,
        json={"name": "Quality Compounders", "filters_json": {"minRoe": 15, "maxPe": 25}},
    )
    assert f_res.status_code == 200
    fid = f_res.json()["id"]

    f_list = api_client.get("/api/v1/screener/filters", headers=headers)
    assert f_list.status_code == 200 and f_list.json()["filters"][0]["name"] == "Quality Compounders"

    f_del = api_client.delete(f"/api/v1/screener/filters/{fid}", headers=headers)
    assert f_del.status_code == 200


def test_portfolio_fixed_income_bond_enrichment(api_client, db_session):
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": VEKTOR_ADMIN_EMAIL, "password": VEKTOR_ADMIN_PASSWORD},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    cp = api_client.post(
        "/api/v1/portfolios/clients",
        headers=headers,
        json={"full_name": "Cartera Bonos", "email": "bonos@vektor.local"},
    )
    assert cp.status_code == 200
    cli_obj = cp.json().get("client") or cp.json()
    pid = cli_obj.get("client_id") or cli_obj.get("id")

    tx = api_client.post(
        f"/api/v1/portfolios/{pid}/transactions",
        headers=headers,
        json={
            "tx_type": "BUY",
            "ticker": "GD30",
            "tx_date": "2026-10-01",
            "quantity": 100.0,
            "unit_price": 62.0,
            "commission": 0.0,
        },
    )
    assert tx.status_code == 200

    db_session.add(
        CompanyMarketCache(
            ticker="GD30",
            market_data={"price": 65.0},
            last_updated=datetime.utcnow(),
        )
    )
    db_session.commit()

    res = api_client.get(f"/api/v1/portfolios/{pid}", headers=headers)
    assert res.status_code == 200
    h = res.json()["holdings"][0]
    assert h["ticker"] == "GD30"
    assert h["asset_class"] == "fixed_income"
    assert h["ytm_pct"] is not None
    assert h["parity_pct"] is not None
