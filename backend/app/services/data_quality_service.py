"""Servicio de Centro de Calidad de Datos para Superadmin (N10)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.models.database import (
    AlertRule,
    CompanyData,
    CompanyMarketCache,
    CompanyProfile,
    GuruPortfolioCache,
    MacroSeriesCache,
)


def build_data_quality_summary(db: Session) -> dict[str, Any]:
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    def _age_hours(dt: datetime | None) -> float | None:
        if not dt:
            return None
        return round((now - dt).total_seconds() / 3600.0, 1)

    comp_count = db.query(CompanyData).count()
    mkt_count = db.query(CompanyMarketCache).count()
    # Solo `report_date`: evita descargar el payload completo (13F) de cada gurú desde Neon
    guru_rows = db.query(GuruPortfolioCache.report_date).all()
    macro_row = db.query(MacroSeriesCache.last_updated).order_by(MacroSeriesCache.last_updated.desc()).first()
    profile_count = db.query(CompanyProfile).count()
    rules_count = db.query(AlertRule).filter(AlertRule.is_active == True).count()  # noqa: E712

    stale_gurus = 0
    for g in guru_rows:
        if g.report_date:
            try:
                rd = datetime.strptime(g.report_date[:10], "%Y-%m-%d").date()
                if (now.date() - rd).days > 140:
                    stale_gurus += 1
            except ValueError:
                pass

    return {
        "as_of": datetime.now(timezone.utc).isoformat(),
        "caches": [
            {
                "id": "company_sec_facts",
                "label": "Balances SEC EDGAR (CompanyData)",
                "count": comp_count,
                "status": "ok" if comp_count > 0 else "empty",
            },
            {
                "id": "company_market",
                "label": "Snapshots de Mercado (Yahoo Finance)",
                "count": mkt_count,
                "status": "ok" if mkt_count > 0 else "empty",
            },
            {
                "id": "macro_lab",
                "label": "Series Macro Lab (FRED / Shiller / Siblis)",
                "count": 1 if macro_row else 0,
                "age_hours": _age_hours(macro_row.last_updated if macro_row else None),
                "status": "ok" if macro_row else "empty",
            },
            {
                "id": "gurus_13f",
                "label": "Carteras 13F-HR (Gurús)",
                "count": len(guru_rows),
                "stale_count": stale_gurus,
                "status": "ok" if len(guru_rows) > 0 else "empty",
            },
            {
                "id": "profiles_screener",
                "label": "Perfiles y Universo Screener (Reglas activas: " + str(rules_count) + ")",
                "count": profile_count,
                "status": "ok" if profile_count > 0 else "empty",
            },
        ],
    }
