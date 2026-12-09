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
    assert GURUS_BY_CIK["0001336528"]["manager_name"] == "Bill Ackman"
    assert GuruPortfolioCache.__tablename__ in Base.metadata.tables
    assert CusipTickerMap.__tablename__ in Base.metadata.tables
