"""Servicio de notificaciones multi-canal (Email / Push / Ambas) y reglas de alerta (N1)."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.database import (
    AlertNotification,
    AlertRule,
    CompanyMarketCache,
    PushSubscription,
    User,
)
from app.services.email_service import send_generic_email

logger = logging.getLogger("vektor.notifications")

VALID_CHANNELS = ("email", "push", "both", "none")
VALID_RULE_TYPES = ("price_below", "price_above", "pe_below", "guru_buy", "new_filing")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_notification_preferences(user: User) -> dict[str, Any]:
    ch = str(getattr(user, "notification_channel", "email") or "email").lower()
    if ch not in VALID_CHANNELS:
        ch = "email"
    return {
        "channel": ch,
        "valid_channels": list(VALID_CHANNELS),
    }


def update_notification_preferences(db: Session, user: User, channel: str) -> dict[str, Any]:
    ch = str(channel or "").strip().lower()
    if ch not in VALID_CHANNELS:
        raise HTTPException(
            status_code=400,
            detail=f"Canal inválido. Valores permitidos: {', '.join(VALID_CHANNELS)}.",
        )
    user.notification_channel = ch
    db.commit()
    db.refresh(user)
    return get_notification_preferences(user)


def register_push_subscription(
    db: Session,
    user: User,
    endpoint: str,
    p256dh: str | None = None,
    auth: str | None = None,
) -> dict[str, Any]:
    clean_ep = str(endpoint or "").strip()
    if not clean_ep.startswith("https://"):
        raise HTTPException(status_code=400, detail="Endpoint push inválido (debe ser HTTPS).")
    existing = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == user.id, PushSubscription.endpoint == clean_ep)
        .first()
    )
    if existing:
        existing.p256dh = p256dh
        existing.auth = auth
    else:
        db.add(
            PushSubscription(
                user_id=int(user.id),
                endpoint=clean_ep,
                p256dh=p256dh,
                auth=auth,
            )
        )
    db.commit()
    return {"status": "subscribed", "endpoint": clean_ep}


def list_alert_rules(db: Session, user: User) -> list[dict[str, Any]]:
    rows = (
        db.query(AlertRule)
        .filter(AlertRule.user_id == user.id)
        .order_by(AlertRule.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "ticker": r.ticker,
            "rule_type": r.rule_type,
            "threshold": r.threshold,
            "channel": r.channel,
            "is_active": r.is_active,
            "last_triggered_at": r.last_triggered_at.isoformat() if r.last_triggered_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def create_alert_rule(
    db: Session,
    user: User,
    ticker: str,
    rule_type: str,
    threshold: float | None = None,
    channel: str | None = None,
) -> dict[str, Any]:
    sym = str(ticker or "").strip().upper()
    if not sym:
        raise HTTPException(status_code=400, detail="Ticker requerido.")
    rt = str(rule_type or "").strip().lower()
    if rt not in VALID_RULE_TYPES:
        raise HTTPException(status_code=400, detail="Tipo de regla inválido.")
    ch = str(channel or getattr(user, "notification_channel", "both") or "both").strip().lower()
    if ch not in ("email", "push", "both"):
        ch = "both"

    row = AlertRule(
        user_id=int(user.id),
        ticker=sym,
        rule_type=rt,
        threshold=float(threshold) if threshold is not None else None,
        channel=ch,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "ticker": row.ticker,
        "rule_type": row.rule_type,
        "threshold": row.threshold,
        "channel": row.channel,
        "is_active": row.is_active,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def delete_alert_rule(db: Session, user: User, rule_id: int) -> dict[str, Any]:
    row = (
        db.query(AlertRule)
        .filter(AlertRule.id == rule_id, AlertRule.user_id == user.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Regla de alerta no encontrada.")
    db.delete(row)
    db.commit()
    return {"status": "deleted", "id": rule_id}


def evaluate_alert_rules(db: Session) -> dict[str, Any]:
    """Evalúa reglas activas contra snapshots de mercado y despacha según preferencia (email / push / both)."""
    rules = db.query(AlertRule).filter(AlertRule.is_active == True).all()  # noqa: E712
    triggered = 0
    now = _utc_now()
    for rule in rules:
        user = db.query(User).filter(User.id == rule.user_id, User.is_active == True).first()  # noqa: E712
        if not user:
            continue
        pref = str(getattr(user, "notification_channel", "email") or "email").lower()
        if pref == "none":
            continue
        effective_channel = rule.channel if pref == "both" else pref

        mkt = db.query(CompanyMarketCache).filter(CompanyMarketCache.ticker == rule.ticker).first()
        md = mkt.market_data if (mkt and isinstance(mkt.market_data, dict)) else {}
        price = md.get("price")
        info = md.get("info") if isinstance(md.get("info"), dict) else {}
        pe = info.get("trailingPE")

        hit_msg = None
        if rule.rule_type == "price_below" and price is not None and rule.threshold is not None and float(price) <= float(rule.threshold):
            hit_msg = f"{rule.ticker} cotiza a US$ {float(price):.2f} (<= US$ {float(rule.threshold):.2f})."
        elif rule.rule_type == "price_above" and price is not None and rule.threshold is not None and float(price) >= float(rule.threshold):
            hit_msg = f"{rule.ticker} cotiza a US$ {float(price):.2f} (>= US$ {float(rule.threshold):.2f})."
        elif rule.rule_type == "pe_below" and pe is not None and rule.threshold is not None and float(pe) <= float(rule.threshold):
            hit_msg = f"{rule.ticker} cotiza a P/E {float(pe):.2f}x (<= {float(rule.threshold):.2f}x)."

        if not hit_msg:
            continue

        triggered += 1
        rule.last_triggered_at = now
        if effective_channel in ("push", "both"):
            db.add(
                AlertNotification(
                    rule_fingerprint=f"rule:{rule.id}:{rule.ticker}:{now.strftime('%Y-%m-%d')}",
                    watchlist_id=0,
                    watchlist_name="Alertas Automáticas",
                    ticker=rule.ticker,
                    company_name=rule.ticker,
                    alert_type="custom_metric",
                    title=f"Alerta {rule.ticker}",
                    detail=hit_msg[:250],
                    is_read=False,
                    triggered_at=now,
                )
            )
        if effective_channel in ("email", "both"):
            try:
                send_generic_email(
                    to_email=str(user.email),
                    subject=f"[Vektor Alert] {rule.ticker}",
                    body_text=hit_msg,
                )
            except Exception:
                logger.exception("Error enviando alerta por email a %s", user.email)
    db.commit()
    return {"evaluated": len(rules), "triggered": triggered}
