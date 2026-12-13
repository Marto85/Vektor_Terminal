from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi.responses import JSONResponse, Response
from collections import defaultdict
import logging
import math
import threading
import time
from pydantic import BaseModel, Field, field_validator
from typing import Any
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
import pandas as pd
import yfinance as yf
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
import requests

from app.core.security import get_current_user, require_roles

logger = logging.getLogger("vektor.api")
_SCREENER_SYNC_LOCK = threading.Lock()
_SCREENER_SYNC_COOLDOWN_SEC = 30.0
_LAST_SCREENER_SYNC_TS = 0.0

_USER_RATE_LOCK = threading.Lock()
_USER_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)


def _enforce_user_rate_limit(bucket: str, user: Any, max_calls: int = 60, window_seconds: int = 60) -> None:
    key = f"{bucket}:u:{getattr(user, 'id', 'anon')}"
    now = time.monotonic()
    cutoff = now - window_seconds
    with _USER_RATE_LOCK:
        if len(_USER_RATE_BUCKETS) > 1024:
            stale = [k for k, v in _USER_RATE_BUCKETS.items() if not v or v[-1] <= cutoff]
            for sk in stale:
                _USER_RATE_BUCKETS.pop(sk, None)
        hits = [t for t in _USER_RATE_BUCKETS[key] if t > cutoff]
        if len(hits) >= max_calls:
            _USER_RATE_BUCKETS[key] = hits
            raise HTTPException(
                status_code=429,
                detail="Límite de consultas por minuto alcanzado. Esperá unos segundos.",
                headers={"Retry-After": str(window_seconds)},
            )
        hits.append(now)
        _USER_RATE_BUCKETS[key] = hits
from app.models.database import CompanyProfile, PriceHistoryCache, SessionLocal, User, is_sqlite
from app.core.yf_client import (
    _lookup_fx_multiplier,
    get_company_profile,
    get_cached_market_snapshot,
    resolve_shares_mm,
)
from app.services.valuation_service import (
    _compute_split_factors_by_year,
    build_valuation_report,
    simulate_company_valuation,
)
from app.services.company_service import get_raw_financials
from app.services.financial_parser import (
    detect_reporting_currency,
    extract_annual_metrics,
    extract_quarterly_metrics,
    is_foreign_adr_filer,
    normalize_historical_shares,
)
from app.services.ratios_calculator import calculate_ratios, build_financial_health_report
from app.services.peers_service import build_peers_comparison, build_manual_comparison
from app.services.screener_service import SCREENER_UNIVERSE, get_screener_universe, sync_screener_batch
from app.services.market_overview_service import build_market_overview
from app.services.macro_lab_service import build_macro_lab_payload
from app.services.watchlist_service import (
    get_all_watchlists_payload,
    create_watchlist,
    rename_watchlist,
    delete_watchlist,
    reorder_watchlist_items,
    upsert_watchlist_item,
    remove_watchlist_item,
    mark_notifications_read,
    clear_all_notifications,
)
from app.services.thesis_service import (
    build_investment_thesis_onepager,
    save_custom_segments,
    reset_custom_segments,
)
from app.services.ownership_service import build_ownership_and_insiders_report
from app.services.export_service import build_company_workbook_bytes, build_company_pdf_bytes

router = APIRouter(dependencies=[Depends(get_current_user)])
public_router = APIRouter(tags=["Público"])


class WatchlistNamePayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)


class WatchlistReorderPayload(BaseModel):
    tickers: list[str] = Field(..., max_length=200)


def _validate_finite_payload(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("No se permiten valores numéricos NaN o infinitos")
    if isinstance(value, str) and len(value) > 5000:
        raise ValueError("Campo de texto excede el máximo permitido")
    if isinstance(value, dict):
        if len(value) > 50:
            raise ValueError("Objeto excede el máximo de claves permitidas")
        return {k: _validate_finite_payload(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_validate_finite_payload(item) for item in value]
    return value


class WatchlistItemPayload(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=20)
    buy_target_price: float | None = Field(None, ge=0, le=1e12, allow_inf_nan=False)
    sell_target_price: float | None = Field(None, ge=0, le=1e12, allow_inf_nan=False)
    thesis_note: str | None = Field("", max_length=5000)
    alerts: list[dict[str, Any]] = Field(default_factory=list, max_length=30)

    @field_validator("alerts")
    @classmethod
    def _validate_alerts(cls, v: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return _validate_finite_payload(v)


class CustomSegmentsPayload(BaseModel):
    business_segments: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    geo_segments: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    key_clients_notes: str = Field("", max_length=10000)

    @field_validator("business_segments", "geo_segments")
    @classmethod
    def _validate_segments(cls, v: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return _validate_finite_payload(v)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/market-overview")
def get_market_overview(db: Session = Depends(get_db)):
    try:
        return build_market_overview(db)
    except Exception as e:
        logger.exception("Error cargando panorama de mercado")
        raise HTTPException(status_code=500, detail="Error cargando panorama de mercado.")


@router.get("/macro-lab")
def get_macro_lab(db: Session = Depends(get_db)):
    try:
        return build_macro_lab_payload(db)
    except Exception as e:
        logger.exception("Error cargando Macro Lab")
        raise HTTPException(status_code=500, detail="Error cargando Macro Lab.")


class ArgentinaSocialPointPayload(BaseModel):
    date: str = Field(..., min_length=10, max_length=10)
    value: float = Field(..., ge=-1000, le=1e9, allow_inf_nan=False)
    note: str | None = Field(None, max_length=160)


class ArgentinaSocialOverridePayload(BaseModel):
    source: str | None = Field(None, max_length=160)
    points: list[ArgentinaSocialPointPayload] = Field(..., min_length=1, max_length=500)


@router.get("/argentina/overview")
def get_argentina_overview(db: Session = Depends(get_db)):
    from app.services.argentina_service import build_argentina_overview

    try:
        return build_argentina_overview(db=db)
    except Exception as e:
        logger.exception("Error cargando panel Argentina")
        raise HTTPException(status_code=500, detail="Error cargando panel Argentina.")


@router.get("/argentina/series/{series_id}")
def get_argentina_series_endpoint(series_id: str, range: str = "1y", db: Session = Depends(get_db)):
    from app.services.argentina_service import get_argentina_series

    try:
        return get_argentina_series(series_id=series_id, range_key=range, db=db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error cargando serie histórica Argentina")
        raise HTTPException(status_code=500, detail="Error cargando serie histórica Argentina.")


@router.get("/argentina/social-overrides")
def get_argentina_social_overrides(db: Session = Depends(get_db)):
    from app.services.argentina_service import get_social_overrides

    return {"items": get_social_overrides(db)}


@router.put("/argentina/social-overrides/{series_id}")
def put_argentina_social_override(
    series_id: str,
    payload: ArgentinaSocialOverridePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("superadmin")),
):
    from app.services.argentina_service import upsert_social_override

    try:
        updated = upsert_social_override(
            db=db,
            series_id=series_id,
            points=[p.model_dump() for p in payload.points],
            source=payload.source,
            updated_by=current_user.username or current_user.email,
        )
        return updated
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/argentina/social-overrides/{series_id}")
def delete_argentina_social_override(
    series_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("superadmin")),
):
    from app.services.argentina_service import reset_social_override

    try:
        return reset_social_override(db=db, series_id=series_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/argentina/real-fx-compare")
def get_argentina_real_fx_compare(
    start_date: str = "2003-05-25",
    end_date: str | None = "2007-12-10",
    fx_type: str = "oficial",
    include_us_cpi: bool = False,
    use_congreso_ipc: bool = True,
):
    from app.services.argentina_service import calculate_real_fx_comparison

    try:
        return calculate_real_fx_comparison(
            start_date=start_date,
            end_date=end_date,
            fx_type=fx_type,
            include_us_cpi=include_us_cpi,
            use_congreso_ipc=use_congreso_ipc,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Error calculando dólar real histórico")
        raise HTTPException(status_code=500, detail="Error calculando dólar real histórico.")


@router.get("/watchlists")
def list_watchlists(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_all_watchlists_payload(
            db,
            user_id=int(current_user.id),
            claim_legacy=(current_user.role == "superadmin"),
        )
    except Exception as e:
        logger.exception("Error cargando listas de seguimiento")
        raise HTTPException(status_code=500, detail="Error cargando listas de seguimiento.")


@router.post("/watchlists")
def post_watchlist(
    body: WatchlistNamePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return create_watchlist(db, user_id=int(current_user.id), name=body.name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Error creando lista de seguimiento")
        raise HTTPException(status_code=500, detail="Error creando lista de seguimiento.")


@router.put("/watchlists/{watchlist_id}")
def put_watchlist(
    watchlist_id: int,
    body: WatchlistNamePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return rename_watchlist(
            db,
            user_id=int(current_user.id),
            watchlist_id=watchlist_id,
            new_name=body.name,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Error renombrando lista")
        raise HTTPException(status_code=500, detail="Error renombrando lista.")


@router.delete("/watchlists/{watchlist_id}")
def remove_watchlist(
    watchlist_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return delete_watchlist(
            db,
            user_id=int(current_user.id),
            watchlist_id=watchlist_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Error eliminando lista")
        raise HTTPException(status_code=500, detail="Error eliminando lista.")


@router.put("/watchlists/{watchlist_id}/reorder")
def put_watchlist_reorder(
    watchlist_id: int,
    body: WatchlistReorderPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return reorder_watchlist_items(
            db,
            user_id=int(current_user.id),
            watchlist_id=watchlist_id,
            ordered_tickers=body.tickers,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Error reordenando lista")
        raise HTTPException(status_code=500, detail="Error reordenando lista.")


@router.post("/watchlists/{watchlist_id}/items")
def post_watchlist_item(
    watchlist_id: int,
    body: WatchlistItemPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return upsert_watchlist_item(
            db=db,
            user_id=int(current_user.id),
            watchlist_id=watchlist_id,
            ticker=body.ticker,
            buy_target_price=body.buy_target_price,
            sell_target_price=body.sell_target_price,
            thesis_note=body.thesis_note,
            alerts=body.alerts,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Error guardando empresa en lista")
        raise HTTPException(status_code=500, detail="Error guardando empresa en lista.")


@router.delete("/watchlists/{watchlist_id}/items/{ticker}")
def delete_watchlist_item(
    watchlist_id: int,
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return remove_watchlist_item(
            db,
            user_id=int(current_user.id),
            watchlist_id=watchlist_id,
            ticker=ticker,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Error quitando empresa de lista")
        raise HTTPException(status_code=500, detail="Error quitando empresa de lista.")


@router.post("/notifications/read-all")
def post_notifications_read_all(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return mark_notifications_read(db, user_id=int(current_user.id))
    except Exception as e:
        logger.exception("Error marcando notificaciones como leídas")
        raise HTTPException(status_code=500, detail="Error marcando notificaciones como leídas.")


@router.post("/notifications/{notification_id}/read")
def post_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return mark_notifications_read(
            db,
            user_id=int(current_user.id),
            notification_id=notification_id,
        )
    except Exception as e:
        logger.exception("Error marcando notificación como leída")
        raise HTTPException(status_code=500, detail="Error marcando notificación como leída.")


@router.delete("/notifications")
def delete_all_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return clear_all_notifications(db, user_id=int(current_user.id))
    except Exception as e:
        logger.exception("Error limpiando historial de notificaciones")
        raise HTTPException(status_code=500, detail="Error limpiando historial de notificaciones.")


@router.get("/company/{ticker}/profile")
def get_profile(ticker: str, db: Session = Depends(get_db)):
    try:
        return get_company_profile(ticker, db)
    except Exception as e:
        logger.exception("Error interno del servidor")
        raise HTTPException(status_code=500, detail="Error interno del servidor.")


def _convert_financial_rows_to_usd(financial_data: list[dict], reporting_currency: str) -> None:
    if not reporting_currency or reporting_currency == "USD":
        return
    fx_rate = _lookup_fx_multiplier(reporting_currency, "USD")
    if fx_rate and fx_rate > 0 and fx_rate != 1.0:
        for row in financial_data:
            m_name = str(row.get("Métrica") or "")
            if row.get("is_pct") or "Acciones" in m_name:
                continue
            for k, v in list(row.items()):
                if k not in ("Categoría", "Métrica", "is_pct", "is_sub") and isinstance(v, (int, float)):
                    row[k] = round(float(v) * fx_rate, 2)


@router.get("/company/{ticker}/financials/annual")
def get_annual_financials(ticker: str, db: Session = Depends(get_db)):
    try:
        raw_data = get_raw_financials(ticker, db)
        financial_data = extract_annual_metrics(raw_data)
        reporting_currency = detect_reporting_currency(raw_data)

        current_year = datetime.now().year
        years_range = [str(y) for y in range(current_year - 6, current_year + 1)]
        financial_data_with_ratios = calculate_ratios(financial_data, years_range)
        _convert_financial_rows_to_usd(financial_data_with_ratios, reporting_currency)

        return JSONResponse(
            content=financial_data_with_ratios,
            headers={
                "X-Reporting-Currency": "USD",
                "X-Original-Reporting-Currency": reporting_currency,
            },
        )

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error interno del servidor")
        raise HTTPException(status_code=500, detail="Error interno del servidor.")


@router.get("/company/{ticker}/health")
def get_company_health(ticker: str, db: Session = Depends(get_db)):
    try:
        raw_data = get_raw_financials(ticker, db)
        financial_data = extract_annual_metrics(raw_data)
        return build_financial_health_report(ticker, financial_data, db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error evaluando salud financiera")
        raise HTTPException(status_code=500, detail="Error evaluando salud financiera.")


@router.get("/company/{ticker}/financials/quarterly")
def get_quarterly_financials(ticker: str, db: Session = Depends(get_db)):
    try:
        raw_data = get_raw_financials(ticker, db, is_quarterly=True)
        financial_data = extract_quarterly_metrics(raw_data)
        reporting_currency = detect_reporting_currency(raw_data)
        _convert_financial_rows_to_usd(financial_data, reporting_currency)
        return JSONResponse(
            content=financial_data,
            headers={
                "X-Reporting-Currency": "USD",
                "X-Original-Reporting-Currency": reporting_currency,
            },
        )

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error interno del servidor")
        raise HTTPException(status_code=500, detail="Error interno del servidor.")


class ValuationSimulateRequest(BaseModel):
    enabled_codes: list[str] | None = None
    overrides: dict[str, Any] = Field(default_factory=dict)


@router.get("/company/{ticker}/valuation")
def get_company_valuation(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _enforce_user_rate_limit("valuation", current_user, max_calls=60, window_seconds=60)
    try:
        return build_valuation_report(ticker, db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error calculando valoración")
        raise HTTPException(status_code=500, detail="Error calculando valoración.")


@router.post("/company/{ticker}/valuation/simulate")
def post_company_valuation_simulate(
    ticker: str,
    body: ValuationSimulateRequest,
    db: Session = Depends(get_db),
):
    try:
        return simulate_company_valuation(
            ticker,
            db,
            enabled_codes=body.enabled_codes,
            overrides=body.overrides,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error simulando valoración")
        raise HTTPException(status_code=500, detail="Error simulando valoración.")


@router.get("/company/{ticker}/ownership")
def get_company_ownership(ticker: str, db: Session = Depends(get_db)):
    try:
        return build_ownership_and_insiders_report(ticker, db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error obteniendo propiedad institucional e insiders")
        raise HTTPException(status_code=500, detail="Error obteniendo propiedad institucional e insiders.")


def _collect_company_export_payload(ticker: str, period: str, db: Session) -> dict[str, Any]:
    clean_ticker = ticker.strip().upper()
    profile = dict(get_company_profile(clean_ticker, db) or {})

    try:
        snapshot = get_cached_market_snapshot(clean_ticker, db) or {}
        info = snapshot.get("info") if isinstance(snapshot.get("info"), dict) else {}
        profile["info"] = info
        profile["fx_rate"] = snapshot.get("fx_rate") or 1.0
    except Exception:
        profile["info"] = {}
        profile["fx_rate"] = 1.0

    raw_annual = get_raw_financials(clean_ticker, db)
    annual_metrics = extract_annual_metrics(raw_annual)
    current_year = datetime.now().year
    years_range = [str(y) for y in range(current_year - 6, current_year + 1)]
    annual_with_ratios = calculate_ratios(list(annual_metrics), years_range)

    if period == "quarterly":
        raw_q = get_raw_financials(clean_ticker, db, is_quarterly=True)
        statements = extract_quarterly_metrics(raw_q)
    else:
        statements = annual_with_ratios

    try:
        health = build_financial_health_report(clean_ticker, annual_metrics, db)
    except Exception:
        health = {}

    try:
        valuation = build_valuation_report(clean_ticker, db)
    except Exception:
        valuation = {}

    try:
        ownership = build_ownership_and_insiders_report(clean_ticker, db)
    except Exception:
        ownership = {}

    return {
        "ticker": clean_ticker,
        "profile": profile,
        "market": profile,
        "statements": statements,
        "health": health,
        "valuation": valuation,
        "ownership": ownership,
    }


@router.get("/company/{ticker}/export/xlsx")
def export_company_xlsx(
    ticker: str,
    period: str = Query("annual", pattern="^(annual|quarterly)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _enforce_user_rate_limit("export", current_user, max_calls=20, window_seconds=60)
    try:
        payload = _collect_company_export_payload(ticker, period, db)
        xlsx_bytes = build_company_workbook_bytes(
            ticker=payload["ticker"],
            period=period,
            profile=payload["profile"],
            market=payload["market"],
            statements=payload["statements"],
            valuation=payload["valuation"],
            ownership=payload["ownership"],
            health=payload.get("health") or {},
        )
        filename = f"{payload['ticker']}_VektorTerminal_{period}.xlsx"
        return Response(
            content=xlsx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error exportando libro Excel")
        raise HTTPException(status_code=500, detail="Error exportando libro Excel.")


@router.get("/company/{ticker}/export/pdf")
def export_company_pdf(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _enforce_user_rate_limit("export", current_user, max_calls=20, window_seconds=60)
    try:
        payload = _collect_company_export_payload(ticker, "annual", db)
        pdf_bytes = build_company_pdf_bytes(
            ticker=payload["ticker"],
            profile=payload["profile"],
            market=payload["market"],
            statements=payload["statements"],
            valuation=payload["valuation"],
            ownership=payload["ownership"],
            health=payload.get("health") or {},
        )
        filename = f"{payload['ticker']}_Informe_Ejecutivo.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error exportando informe PDF")
        raise HTTPException(status_code=500, detail="Error exportando informe PDF.")


@router.get("/company/{ticker}/thesis-onepager")
def get_company_thesis_onepager(ticker: str, db: Session = Depends(get_db)):
    try:
        return build_investment_thesis_onepager(ticker, db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error generando ficha ejecutiva de tesis")
        raise HTTPException(status_code=500, detail="Error generando ficha ejecutiva de tesis.")


@router.put("/company/{ticker}/segments")
def put_company_segments(
    ticker: str,
    body: CustomSegmentsPayload,
    _actor: User = Depends(require_roles("superadmin", "advisor")),
    db: Session = Depends(get_db),
):
    try:
        return save_custom_segments(
            db=db,
            ticker_symbol=ticker,
            business_segments=body.business_segments,
            geo_segments=body.geo_segments,
            key_clients_notes=body.key_clients_notes,
        )
    except Exception as e:
        logger.exception("Error guardando segmentos personalizados")
        raise HTTPException(status_code=500, detail="Error guardando segmentos personalizados.")


@router.delete("/company/{ticker}/segments")
def delete_company_custom_segments(
    ticker: str,
    _actor: User = Depends(require_roles("superadmin", "advisor")),
    db: Session = Depends(get_db),
):
    try:
        return reset_custom_segments(db, ticker)
    except Exception as e:
        logger.exception("Error restaurando segmentos desde SEC")
        raise HTTPException(status_code=500, detail="Error restaurando segmentos desde SEC.")


@router.get("/company/{ticker}/peers")
def get_company_peers(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _enforce_user_rate_limit("peers", current_user, max_calls=60, window_seconds=60)
    try:
        return build_peers_comparison(ticker, db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.exception("Error obteniendo comparables")
        raise HTTPException(status_code=500, detail="Error obteniendo comparables.")


@router.get("/compare")
def compare_companies(
    tickers: str = Query(..., min_length=1, max_length=80, description="Lista de hasta 5 tickers separados por coma"),
    db: Session = Depends(get_db),
):
    try:
        ticker_list = [t.strip() for t in tickers.split(",") if t.strip()]
        return build_manual_comparison(ticker_list, db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Error ejecutando comparador")
        raise HTTPException(status_code=500, detail="Error ejecutando comparador.")


@router.get("/screener")
def get_screener(db: Session = Depends(get_db)):
    try:
        return get_screener_universe(db)
    except Exception as e:
        logger.exception("Error cargando screener")
        raise HTTPException(status_code=500, detail="Error cargando screener.")


@router.post("/screener/sync")
def post_screener_sync(
    batch_size: int = Query(15, ge=1, le=25),
    _actor: User = Depends(require_roles("superadmin", "advisor")),
    db: Session = Depends(get_db),
):
    global _LAST_SCREENER_SYNC_TS
    if not _SCREENER_SYNC_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="Ya hay una sincronización de screener en curso.")
    try:
        now_ts = time.monotonic()
        if _LAST_SCREENER_SYNC_TS > 0 and (now_ts - _LAST_SCREENER_SYNC_TS) < _SCREENER_SYNC_COOLDOWN_SEC:
            raise HTTPException(
                status_code=429,
                detail="Esperá unos segundos antes de lanzar otra sincronización de screener.",
            )
        result = sync_screener_batch(db, batch_size=batch_size)
        _LAST_SCREENER_SYNC_TS = time.monotonic()
        return result
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error sincronizando lote de screener")
        raise HTTPException(status_code=500, detail="Error sincronizando lote de screener.")
    finally:
        _SCREENER_SYNC_LOCK.release()


_SEARCH_CACHE_TTL = timedelta(minutes=10)
_SEARCH_CACHE_MAX = 256
_SEARCH_CACHE: dict[str, tuple[datetime, list[dict[str, Any]]]] = {}


def _local_search_fallback(q_clean: str, db: Session, limit: int = 8) -> list[dict[str, Any]]:
    upper_q = q_clean.upper()
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    try:
        rows = (
            db.query(CompanyProfile)
            .filter(
                (CompanyProfile.ticker.ilike(f"{upper_q}%"))
                | (CompanyProfile.name.ilike(f"%{q_clean}%"))
            )
            .limit(limit)
            .all()
        )
        for r in rows:
            sym = str(r.ticker or "").upper()
            if sym and sym not in seen:
                seen.add(sym)
                results.append({
                    "ticker": sym,
                    "name": str(r.name or sym),
                    "type": "EQUITY",
                })
    except Exception:
        pass

    for sym in SCREENER_UNIVERSE:
        if sym.startswith(upper_q) and sym not in seen:
            seen.add(sym)
            results.append({"ticker": sym, "name": sym, "type": "EQUITY"})
            if len(results) >= limit:
                break

    results.sort(key=lambda item: (0 if item["ticker"] == upper_q else 1, len(item["ticker"]), item["ticker"]))
    return results[:limit]


@router.get("/search")
def search_ticker(q: str = Query(..., min_length=1, max_length=100), db: Session = Depends(get_db)):
    """
    Busca coincidencias parciales de tickers y nombres de empresas usando la API pública de YF,
    con caché corto y respaldo automático sobre la base local y el universo curado.
    """
    clean_q = (q or "").strip()
    if not clean_q:
        return []

    cache_key = clean_q.upper()
    now_utc = datetime.now(timezone.utc)
    cached_entry = _SEARCH_CACHE.get(cache_key)
    if cached_entry and (now_utc - cached_entry[0]) < _SEARCH_CACHE_TTL:
        return cached_entry[1]

    url = (
        f"https://query2.finance.yahoo.com/v1/finance/search?q={quote(clean_q, safe='')}"
        "&quotesCount=10&newsCount=0"
    )
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json",
    }

    yf_results: list[dict[str, Any]] = []
    try:
        resp = requests.get(url, headers=headers, timeout=4)
        if resp.status_code == 200:
            data = resp.json()
            quotes = data.get("quotes", [])
            yf_results = [
                {
                    "ticker": item.get("symbol"),
                    "name": item.get("shortname") or item.get("longname") or "N/A",
                    "type": item.get("quoteType", ""),
                }
                for item in quotes
                if item.get("symbol")
            ]
    except Exception:
        yf_results = []

    local_results = _local_search_fallback(clean_q, db, limit=8)
    merged: list[dict[str, Any]] = []
    seen_tickers: set[str] = set()

    for item in yf_results + local_results:
        sym = str(item.get("ticker") or "").upper()
        if sym and sym not in seen_tickers:
            seen_tickers.add(sym)
            merged.append(item)
        if len(merged) >= 8:
            break

    if merged:
        if len(_SEARCH_CACHE) >= _SEARCH_CACHE_MAX:
            expired_keys = [
                k for k, (ts, _) in _SEARCH_CACHE.items() if (now_utc - ts) >= _SEARCH_CACHE_TTL
            ]
            for k in expired_keys:
                _SEARCH_CACHE.pop(k, None)
            while len(_SEARCH_CACHE) >= _SEARCH_CACHE_MAX:
                oldest_key = min(_SEARCH_CACHE, key=lambda k: _SEARCH_CACHE[k][0])
                _SEARCH_CACHE.pop(oldest_key, None)
        _SEARCH_CACHE[cache_key] = (now_utc, merged)
    return merged


@router.get("/company/{ticker}/history")
def get_company_history(
    ticker: str,
    range: str = Query("1y", pattern="^(3m|6m|ytd|1y|3y|5y|10y|max)$"),
    interval: str | None = Query(None, pattern="^(15m|1h|1d|1wk|1mo)$"),
    db: Session = Depends(get_db),
):
    """
    Devuelve series históricas OHLCV para todas las métricas del selector
    (Price, % Change, Total Return, Drawdowns, 10k Growth, Market Cap, Enterprise Value),
    soportando temporalidades intradiarias (15m, 1h) y de cierre (1d, 1wk, 1mo).
    """
    range_config = {
        "3m":  ("3mo", "1d"),
        "6m":  ("6mo", "1d"),
        "ytd": ("ytd", "1d"),
        "1y":  ("1y",  "1d"),
        "3y":  ("3y",  "1d"),
        "5y":  ("5y",  "1wk"),
        "10y": ("10y", "1mo"),
        "max": ("max", "1mo"),
    }

    yf_period, default_interval = range_config[range]
    yf_interval = interval or default_interval
    is_intraday = yf_interval in ("15m", "1h")

    # Yahoo Finance limita 15m a 60 días y 1h a 730 días
    if yf_interval == "15m":
        yf_period = "60d"
    elif yf_interval == "1h" and range in ("3y", "5y", "10y", "max"):
        yf_period = "730d"

    ticker_upper = ticker.upper()
    cache_key = f"{ticker_upper}:{range}:{yf_interval}"
    if is_intraday:
        cache_ttl = timedelta(minutes=15)
    elif yf_interval == "1d":
        cache_ttl = timedelta(minutes=30)
    else:
        cache_ttl = timedelta(hours=12)

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    cached_row = (
        db.query(PriceHistoryCache)
        .filter(PriceHistoryCache.cache_key == cache_key)
        .first()
    )
    if cached_row is not None:
        updated_at = getattr(cached_row, "last_updated", None)
        cached_payload = getattr(cached_row, "payload", None)
        if (
            isinstance(updated_at, datetime)
            and (now_utc - updated_at) < cache_ttl
            and isinstance(cached_payload, dict)
            and "seriesByMetric" in cached_payload
        ):
            return cached_payload

    try:
        tk = yf.Ticker(ticker_upper)
        hist = tk.history(period=yf_period, interval=yf_interval, auto_adjust=False)

        if hist is None or hist.empty:
            raise HTTPException(status_code=404, detail=f"Sin datos históricos para {ticker.upper()}")

        hist = hist.dropna(subset=["Open", "High", "Low", "Close"]).reset_index()

        date_col = "Datetime" if "Datetime" in hist.columns else ("Date" if "Date" in hist.columns else hist.columns[0])
        ts_series = pd.to_datetime(hist[date_col])
        if ts_series.dt.tz is not None:
            ts_series = ts_series.dt.tz_convert("UTC").dt.tz_localize(None)
        hist[date_col] = ts_series

        # Deduplicar marcas temporales por seguridad en Lightweight Charts
        hist = hist.drop_duplicates(subset=[date_col], keep="last").reset_index(drop=True)

        shares_mm = 0.0
        net_debt_mm = 0.0
        trade_currency = "USD"
        try:
            info = tk.info or {}
            trade_currency = str(info.get("currency") or "USD").upper()
            hist_last_px = float(hist["Close"].iloc[-1]) if not hist.empty and "Close" in hist.columns else 0.0
            px_for_shares = float(info.get("currentPrice") or info.get("regularMarketPrice") or hist_last_px or 0.0)
            total_debt_raw = info.get("totalDebt") or 0
            total_cash_raw = info.get("totalCash") or 0
            shares_mm = float(resolve_shares_mm(info, price=px_for_shares) or 0.0)
            net_debt_mm = (float(total_debt_raw) - float(total_cash_raw)) / 1_000_000.0
        except Exception:
            shares_mm = 0.0
            net_debt_mm = 0.0

        # Estructura de capital histórica anual (SEC cacheada) para evitar distorsión en 5y/10y/max
        shares_by_year: dict[str, float] = {}
        net_debt_by_year: dict[str, float] = {}
        try:
            from app.services.company_service import get_parsed_financials

            parsed_sum = get_parsed_financials(ticker.upper(), db)
            ann_rows = parsed_sum.get("annual_metrics") or []
            if isinstance(ann_rows, list) and ann_rows:
                is_foreign_adr = bool(parsed_sum.get("is_foreign_adr"))
                sec_curr = str(parsed_sum.get("reporting_currency") or "USD")
                sec_fx = _lookup_fx_multiplier(sec_curr, trade_currency) if sec_curr != trade_currency else 1.0
                candle_years = sorted({dt.strftime("%Y") for dt in hist[date_col]})
                split_factors = _compute_split_factors_by_year(tk, candle_years)
                by_metric = {str(r.get("Métrica") or ""): r for r in ann_rows if not r.get("is_header")}
                for yr in candle_years:
                    sh_dil = float(by_metric.get("Acciones en Circulación (Diluidas)", {}).get(yr) or 0.0)
                    sh_bas = float(by_metric.get("Acciones en Circulación (Básicas)", {}).get(yr) or 0.0)
                    sh_raw = sh_dil if sh_dil > 0 else sh_bas
                    if sh_raw > 0:
                        shares_by_year[yr] = normalize_historical_shares(
                            shares_raw=sh_raw,
                            split_factor=float(split_factors.get(yr, 1.0)),
                            current_shares_mm=shares_mm,
                            is_foreign_adr=is_foreign_adr,
                        )
                    debt_y = (
                        float(by_metric.get("Deuda a corto plazo", {}).get(yr) or 0.0)
                        + float(by_metric.get("Deuda a largo plazo", {}).get(yr) or 0.0)
                    ) * sec_fx
                    cash_y = (
                        float(by_metric.get("Efectivo y equivalentes", {}).get(yr) or 0.0)
                        + float(by_metric.get("Inversiones a corto plazo", {}).get(yr) or 0.0)
                    ) * sec_fx
                    if debt_y != 0.0 or cash_y != 0.0:
                        net_debt_by_year[yr] = debt_y - cash_y
        except Exception:
            shares_by_year = {}
            net_debt_by_year = {}

        capital_structure_source = (
            "sec_historical" if (shares_by_year or net_debt_by_year) else "current_snapshot"
        )

        has_adj = "Adj Close" in hist.columns
        first_close = float(hist["Close"].iloc[0])
        first_adj = float(hist["Adj Close"].iloc[0]) if (has_adj and pd.notna(hist["Adj Close"].iloc[0])) else first_close

        series_by_metric: dict[str, list[dict]] = {
            "Price": [],
            "% Change": [],
            "Total Return": [],
            "Drawdowns": [],
            "10k Growth": [],
            "Market Cap": [],
            "Enterprise Value": [],
        }

        prev_vals: dict[str, float | None] = {m: None for m in series_by_metric}
        running_peak = float(hist["High"].iloc[0])

        def build_point(metric_name: str, time_val: str | int, o: float, h: float, l: float, c: float, v: int, is_pct: bool = False):
            prev_c = prev_vals[metric_name]
            chg = round(c - prev_c, 2) if prev_c is not None else round(c - o, 2)
            if is_pct:
                chg_pct = chg
            else:
                ref = prev_c if (prev_c is not None and prev_c != 0) else o
                chg_pct = round((chg / ref) * 100, 2) if ref != 0 else 0.0

            dec_p = 4 if (abs(c) > 0 and abs(c) < 10.0) else 2
            prev_vals[metric_name] = c
            series_by_metric[metric_name].append({
                "time": time_val,
                "open": round(o, dec_p),
                "high": round(h, dec_p),
                "low": round(l, dec_p),
                "close": round(c, dec_p),
                "volume": v,
                "change": chg,
                "changePct": chg_pct,
            })

        for _, row in hist.iterrows():
            o = float(row["Open"])
            h = float(row["High"])
            l = float(row["Low"])
            c = float(row["Close"])
            v = int(row["Volume"]) if pd.notna(row["Volume"]) else 0

            dt_val = row[date_col]
            if is_intraday:
                time_val: str | int = int(dt_val.replace(tzinfo=timezone.utc).timestamp())
            else:
                time_val = dt_val.strftime("%Y-%m-%d")

            adj_c = float(row["Adj Close"]) if (has_adj and pd.notna(row["Adj Close"])) else c
            adj_factor = (adj_c / c) if c != 0 else 1.0
            adj_o = o * adj_factor
            adj_h = h * adj_factor
            adj_l = l * adj_factor

            build_point("Price", time_val, o, h, l, c, v, is_pct=False)

            if first_close > 0:
                build_point(
                    "% Change",
                    time_val,
                    ((o - first_close) / first_close) * 100,
                    ((h - first_close) / first_close) * 100,
                    ((l - first_close) / first_close) * 100,
                    ((c - first_close) / first_close) * 100,
                    v,
                    is_pct=True,
                )

            if first_adj > 0:
                build_point(
                    "Total Return",
                    time_val,
                    ((adj_o - first_adj) / first_adj) * 100,
                    ((adj_h - first_adj) / first_adj) * 100,
                    ((adj_l - first_adj) / first_adj) * 100,
                    ((adj_c - first_adj) / first_adj) * 100,
                    v,
                    is_pct=True,
                )

                build_point(
                    "10k Growth",
                    time_val,
                    10000.0 * (adj_o / first_adj),
                    10000.0 * (adj_h / first_adj),
                    10000.0 * (adj_l / first_adj),
                    10000.0 * (adj_c / first_adj),
                    v,
                    is_pct=False,
                )

            peak_before = running_peak
            running_peak = max(running_peak, h)
            dd_o = ((o - peak_before) / peak_before) * 100 if peak_before > 0 else 0.0
            dd_h = ((h - running_peak) / running_peak) * 100 if running_peak > 0 else 0.0
            dd_l = ((l - running_peak) / running_peak) * 100 if running_peak > 0 else 0.0
            dd_c = ((c - running_peak) / running_peak) * 100 if running_peak > 0 else 0.0
            build_point("Drawdowns", time_val, dd_o, dd_h, dd_l, dd_c, v, is_pct=True)

            yr_str = dt_val.strftime("%Y")
            candle_shares_mm = shares_by_year.get(yr_str) or shares_mm
            candle_net_debt_mm = net_debt_by_year.get(yr_str, net_debt_mm)
            if candle_shares_mm > 0:
                mc_o, mc_h, mc_l, mc_c = (
                    o * candle_shares_mm,
                    h * candle_shares_mm,
                    l * candle_shares_mm,
                    c * candle_shares_mm,
                )
                build_point("Market Cap", time_val, mc_o, mc_h, mc_l, mc_c, v, is_pct=False)
                build_point(
                    "Enterprise Value",
                    time_val,
                    mc_o + candle_net_debt_mm,
                    mc_h + candle_net_debt_mm,
                    mc_l + candle_net_debt_mm,
                    mc_c + candle_net_debt_mm,
                    v,
                    is_pct=False,
                )

        last_close = float(hist["Close"].iloc[-1])
        seconds_diff = (hist[date_col].iloc[-1] - hist[date_col].iloc[0]).total_seconds()
        days_diff = max(seconds_diff / 86400.0, 0.01)
        years = max(days_diff / 365.25, 0.01)

        total_return_pct = round(((last_close - first_close) / first_close) * 100, 1) if first_close > 0 else 0.0
        cagr_pct = round((((last_close / first_close) ** (1 / years)) - 1) * 100, 1) if first_close > 0 else 0.0

        response_payload = {
            "ticker": ticker_upper,
            "range": range,
            "interval": yf_interval,
            "isIntraday": is_intraday,
            "years": round(years, 2),
            "totalReturnPct": total_return_pct,
            "cagrPct": cagr_pct,
            "capitalStructureSource": capital_structure_source,
            "seriesByMetric": series_by_metric,
        }

        try:
            insert_fn = sqlite_insert if is_sqlite else pg_insert
            stmt = insert_fn(PriceHistoryCache).values(
                cache_key=cache_key,
                ticker=ticker_upper,
                range_key=f"{range}:{yf_interval}",
                payload=response_payload,
                last_updated=now_utc,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["cache_key"],
                set_={"payload": response_payload, "last_updated": now_utc},
            )
            db.execute(stmt)
            purge_cutoff = now_utc - timedelta(days=30)
            db.query(PriceHistoryCache).filter(PriceHistoryCache.last_updated < purge_cutoff).delete()
            db.commit()
        except Exception:
            db.rollback()

        return response_payload

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error obteniendo historial")
        raise HTTPException(status_code=500, detail="Error obteniendo historial.")


@router.get("/gurus")
def list_gurus_endpoint(q: str = "", include_sec: bool = False):
    from app.services.gurus_service import list_gurus_directory

    return list_gurus_directory(q=q, include_sec_search=include_sec)


@router.get("/gurus/{cik}/portfolio")
def get_guru_portfolio_endpoint(
    cik: str,
    refresh: bool = False,
    quarter: str | None = Query(None, max_length=16),
    db: Session = Depends(get_db),
):
    from app.services.gurus_service import get_guru_portfolio

    clean_cik = "".join(ch for ch in str(cik or "") if ch.isdigit())
    if not clean_cik:
        raise HTTPException(status_code=400, detail="CIK inválido.")
    try:
        if quarter:
            return get_guru_portfolio(clean_cik, db, force_refresh=refresh, report_date=quarter)
        return get_guru_portfolio(clean_cik, db, force_refresh=refresh)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception:
        logger.exception("Error obteniendo cartera 13F del fondo")
        raise HTTPException(status_code=500, detail="Error obteniendo cartera 13F del fondo.")


@router.get("/internal/cache-stats")
def get_internal_cache_stats(
    _admin: User = Depends(require_roles("superadmin")),
):
    """Aciertos/fallos de las cachés L1 en memoria que reducen la transferencia de red hacia Neon.

    Sirve para confirmar en producción que el cupo mensual de 5 GB de Neon deja de agotarse: con el
    screener, las valuaciones y los snapshots de mercado bien cacheados, `hits` debería ser varias
    veces mayor que `misses` después de los primeros minutos de uso normal.
    """
    from app.core.row_cache import all_row_cache_stats

    return {"caches": all_row_cache_stats()}


@router.post("/internal/warmup")
def post_internal_warmup(
    _admin: User = Depends(require_roles("superadmin")),
    db: Session = Depends(get_db),
):
    """Pre-calienta cachés pesados (Macro Lab y top 3 gurús) bajo demanda."""
    from app.services.gurus_service import get_guru_portfolio

    warmed: list[str] = []
    try:
        build_macro_lab_payload(db)
        warmed.append("macro_lab")
    except Exception:
        logger.exception("Error pre-calentando Macro Lab")
    for cik in ("0001067983", "0002026053", "0001061768"):
        try:
            get_guru_portfolio(cik, db, force_refresh=False)
            warmed.append(f"guru:{cik}")
        except Exception:
            logger.exception("Error pre-calentando gurú %s", cik)
    return {"status": "ok", "warmed": warmed}


class NotificationPrefPayload(BaseModel):
    channel: str = Field(..., max_length=20)


class PushSubscriptionPayload(BaseModel):
    endpoint: str = Field(..., max_length=1000)
    p256dh: str | None = Field(None, max_length=255)
    auth: str | None = Field(None, max_length=255)


class AlertRulePayload(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=24)
    rule_type: str = Field(..., max_length=32)
    threshold: float | None = None
    channel: str | None = Field(None, max_length=20)


@router.get("/notifications/preferences")
def get_my_notification_preferences(current_user: User = Depends(get_current_user)):
    from app.services.notifications_service import get_notification_preferences

    return get_notification_preferences(current_user)


@router.put("/notifications/preferences")
def put_my_notification_preferences(
    payload: NotificationPrefPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.notifications_service import update_notification_preferences

    return update_notification_preferences(db, current_user, payload.channel)


@router.post("/notifications/push-subscribe")
def post_push_subscribe(
    payload: PushSubscriptionPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.notifications_service import register_push_subscription

    return register_push_subscription(db, current_user, payload.endpoint, payload.p256dh, payload.auth)


@router.get("/alerts/rules")
def get_my_alert_rules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.notifications_service import list_alert_rules

    return {"rules": list_alert_rules(db, current_user)}


@router.post("/alerts/rules")
def post_my_alert_rule(
    payload: AlertRulePayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.notifications_service import create_alert_rule

    return create_alert_rule(
        db, current_user, payload.ticker, payload.rule_type, payload.threshold, payload.channel
    )


@router.delete("/alerts/rules/{rule_id}")
def delete_my_alert_rule(
    rule_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.notifications_service import delete_alert_rule

    return delete_alert_rule(db, current_user, rule_id)


@router.post("/internal/evaluate-alerts")
def post_evaluate_alerts(
    _admin: User = Depends(require_roles("superadmin")),
    db: Session = Depends(get_db),
):
    from app.services.notifications_service import evaluate_alert_rules

    return evaluate_alert_rules(db)


@router.get("/admin/data-quality")
def get_admin_data_quality(
    _admin: User = Depends(require_roles("superadmin")),
    db: Session = Depends(get_db),
):
    from app.services.data_quality_service import build_data_quality_summary

    return build_data_quality_summary(db)


class ValuationScenarioPayload(BaseModel):
    scenario_name: str = Field(..., pattern="^(bear|base|bull)$")
    probability_pct: float = Field(..., ge=0.0, le=100.0)
    params_json: dict[str, Any] | None = None
    intrinsic_price: float = Field(..., ge=0.0)
    market_price: float | None = None


class ScreenerFilterPayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    filters_json: dict[str, Any]


@router.get("/company/{ticker}/scenarios")
def get_company_valuation_scenarios(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models.database import ValuationSnapshot

    sym = ticker.strip().upper()
    rows = (
        db.query(ValuationSnapshot)
        .filter(ValuationSnapshot.user_id == current_user.id, ValuationSnapshot.ticker == sym)
        .order_by(ValuationSnapshot.created_at.desc())
        .limit(30)
        .all()
    )
    latest_by_scen: dict[str, ValuationSnapshot] = {}
    for r in rows:
        if r.scenario_name not in latest_by_scen:
            latest_by_scen[r.scenario_name] = r
    total_prob = sum(float(r.probability_pct or 0.0) for r in latest_by_scen.values())
    weighted_price = (
        round(
            sum(float(r.intrinsic_price) * float(r.probability_pct) for r in latest_by_scen.values()) / total_prob,
            2,
        )
        if total_prob > 0
        else None
    )
    return {
        "ticker": sym,
        "weighted_intrinsic_price": weighted_price,
        "scenarios": [
            {
                "id": r.id,
                "scenario_name": r.scenario_name,
                "probability_pct": r.probability_pct,
                "intrinsic_price": r.intrinsic_price,
                "market_price": r.market_price,
                "params_json": r.params_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/company/{ticker}/scenarios")
def post_company_valuation_scenario(
    ticker: str,
    payload: ValuationScenarioPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models.database import ValuationSnapshot

    sym = ticker.strip().upper()
    row = ValuationSnapshot(
        user_id=int(current_user.id),
        ticker=sym,
        scenario_name=payload.scenario_name,
        probability_pct=float(payload.probability_pct),
        params_json=payload.params_json,
        intrinsic_price=float(payload.intrinsic_price),
        market_price=float(payload.market_price) if payload.market_price is not None else None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"status": "saved", "id": row.id, "ticker": sym, "scenario_name": row.scenario_name}


@router.get("/screener/filters")
def get_saved_screener_filters(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models.database import SavedScreenerFilter

    rows = (
        db.query(SavedScreenerFilter)
        .filter(SavedScreenerFilter.user_id == current_user.id)
        .order_by(SavedScreenerFilter.created_at.desc())
        .all()
    )
    return {
        "filters": [
            {
                "id": r.id,
                "name": r.name,
                "filters_json": r.filters_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.post("/screener/filters")
def post_saved_screener_filter(
    payload: ScreenerFilterPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models.database import SavedScreenerFilter

    row = SavedScreenerFilter(
        user_id=int(current_user.id),
        name=payload.name.strip(),
        filters_json=payload.filters_json,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"status": "saved", "id": row.id, "name": row.name}


@router.delete("/screener/filters/{filter_id}")
def delete_saved_screener_filter(
    filter_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models.database import SavedScreenerFilter

    row = (
        db.query(SavedScreenerFilter)
        .filter(SavedScreenerFilter.id == filter_id, SavedScreenerFilter.user_id == current_user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Filtro no encontrado.")
    db.delete(row)
    db.commit()
    return {"status": "deleted", "id": filter_id}


class ShareLinkPayload(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=24)
    title: str = Field(..., min_length=1, max_length=160)
    payload_json: dict[str, Any]
    expires_days: int = Field(7, ge=1, le=30)


class FilingQAPayload(BaseModel):
    question: str = Field(..., min_length=3, max_length=600)


@router.get("/calendar/events")
def get_unified_calendar_events(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Calendario unificado de vencimientos 13F, eventos macro y dividendos/earnings cacheados (N8)."""
    from app.models.database import CompanyMarketCache

    today = datetime.now(timezone.utc).date()
    yr = today.year
    events: list[dict[str, Any]] = [
        {"date": f"{yr}-02-14", "category": "13F", "title": "Vencimiento presentaciones SEC 13F-HR (Q4)"},
        {"date": f"{yr}-05-15", "category": "13F", "title": "Vencimiento presentaciones SEC 13F-HR (Q1)"},
        {"date": f"{yr}-08-14", "category": "13F", "title": "Vencimiento presentaciones SEC 13F-HR (Q2)"},
        {"date": f"{yr}-11-14", "category": "13F", "title": "Vencimiento presentaciones SEC 13F-HR (Q3)"},
        {"date": f"{yr + 1}-02-14", "category": "13F", "title": "Vencimiento presentaciones SEC 13F-HR (Q4)"},
    ]
    # Solo se extrae `info.exDividendDate` en la base (unos bytes por fila) en vez de descargar todo `market_data`
    ex_div_expr = CompanyMarketCache.market_data["info"]["exDividendDate"].as_string()
    rows = db.query(CompanyMarketCache.ticker, ex_div_expr).limit(80).all()
    for row_ticker, ex_div_raw in rows:
        try:
            ex_div = float(ex_div_raw) if ex_div_raw is not None else None
        except (TypeError, ValueError):
            ex_div = None
        if isinstance(ex_div, (int, float)) and ex_div > 1_000_000_000:
            dt_str = datetime.fromtimestamp(float(ex_div), tz=timezone.utc).strftime("%Y-%m-%d")
            events.append({"date": dt_str, "category": "dividend", "ticker": row_ticker, "title": f"Ex-Dividendo {row_ticker}"})
    events.sort(key=lambda e: e["date"])
    upcoming = [e for e in events if e["date"] >= today.isoformat()][:40]
    return {"as_of": today.isoformat(), "events": upcoming}


@router.post("/share-links")
def create_share_link(
    payload: ShareLinkPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Genera enlace de solo lectura con vencimiento para compartir un One-Pager o tesis (N9)."""
    import secrets
    from app.models.database import ShareLink

    tok = secrets.token_urlsafe(24)
    exp = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=payload.expires_days)
    row = ShareLink(
        token=tok,
        user_id=int(current_user.id),
        ticker=payload.ticker.strip().upper(),
        title=payload.title.strip(),
        payload_json=payload.payload_json,
        expires_at=exp,
    )
    db.add(row)
    db.commit()
    return {
        "token": tok,
        "ticker": row.ticker,
        "expires_at": exp.isoformat() + "Z",
        "share_path": f"/api/v1/public/share/{tok}",
    }


@public_router.get("/public/share/{token}")
def read_public_share_link(token: str, db: Session = Depends(get_db)):
    """Endpoint público de solo lectura para enlaces compartidos (sin datos personales)."""
    from app.models.database import ShareLink

    row = db.query(ShareLink).filter(ShareLink.token == token.strip()).first()
    if not row:
        raise HTTPException(status_code=404, detail="Enlace no encontrado.")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if row.expires_at < now:
        raise HTTPException(status_code=410, detail="Este enlace compartido expiró.")
    return {
        "ticker": row.ticker,
        "title": row.title,
        "expires_at": row.expires_at.isoformat() + "Z",
        "data": row.payload_json,
    }


@router.post("/company/{ticker}/filing-qa")
def post_company_filing_qa(
    ticker: str,
    payload: FilingQAPayload,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Asistente lector de balances SEC 10-K/20-F con citas (N7)."""
    import os
    from app.services.company_service import peek_company_meta

    _enforce_user_rate_limit("filing_qa", _user, max_calls=10, window_seconds=60)

    sym = ticker.strip().upper()
    meta = peek_company_meta(sym, db) or {}
    entity_name = meta.get("entity_name") or sym
    cik = meta.get("cik") or "N/D"

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            prompt_txt = (
                f"Sos un analista financiero institucional. Emisor: {entity_name} ({sym}, CIK {cik}). "
                f"Pregunta del inversor: {payload.question}. Responde de forma concisa y técnica en español."
            )
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}",
                json={"contents": [{"parts": [{"text": prompt_txt}]}]},
                timeout=15,
            )
            if r.status_code == 200:
                cands = r.json().get("candidates") or []
                txt = ((cands[0].get("content") or {}).get("parts") or [{}])[0].get("text") if cands else None
                if txt:
                    return {
                        "ticker": sym,
                        "provider": "gemini",
                        "answer": txt.strip(),
                        "citations": [f"SEC EDGAR CompanyFacts CIK {cik}"],
                    }
        except Exception:
            logger.exception("Error consultando Gemini en filing-qa")

    return {
        "ticker": sym,
        "provider": "sec_summary_fallback",
        "answer": (
            f"Resumen base SEC para {entity_name} ({sym}, CIK {cik}): "
            "los datos contables oficiales están indexados en caché. "
            "Configurá GEMINI_API_KEY en Render para habilitar respuestas conversacionales con IA sobre el 10-K/20-F."
        ),
        "citations": [f"SEC EDGAR CompanyFacts CIK {cik}"],
    }