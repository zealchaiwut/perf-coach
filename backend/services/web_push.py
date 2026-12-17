"""Web Push for the phone PWA (#2241).

Optional and off by default: without VAPID keys nothing is sent and nothing errors.
The message is fixed text; the phone computes nothing.
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import date
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from backend.models import PushSubscription, Workout

log = logging.getLogger(__name__)

NEW_RUN_TITLE = "New run synced"
NEW_RUN_BODY = "Review it (20 s)"
NEW_RUN_URL = "/m/log/review"


def vapid_config(env=None) -> Optional[dict]:
    env = os.environ if env is None else env
    pub = (env.get("VAPID_PUBLIC_KEY") or "").strip()
    priv = (env.get("VAPID_PRIVATE_KEY") or "").strip()
    if not pub or not priv:
        return None
    return {"public": pub, "private": priv, "subject": (env.get("VAPID_SUBJECT") or "mailto:admin@example.com").strip()}


def push_enabled(env=None) -> bool:
    return vapid_config(env) is not None


def save_subscription(db: Session, user_id, sub: dict) -> None:
    endpoint = sub.get("endpoint")
    keys = sub.get("keys") or {}
    if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
        raise ValueError("subscription needs endpoint, keys.p256dh and keys.auth")
    row = db.query(PushSubscription).filter(PushSubscription.endpoint == endpoint).one_or_none()
    if row is None:
        db.add(PushSubscription(user_id=user_id, endpoint=endpoint, p256dh=keys["p256dh"], auth=keys["auth"]))
    else:
        row.user_id, row.p256dh, row.auth = user_id, keys["p256dh"], keys["auth"]
    db.flush()


def remove_subscription(db: Session, user_id, endpoint: str) -> int:
    n = db.query(PushSubscription).filter(
        PushSubscription.user_id == user_id, PushSubscription.endpoint == endpoint
    ).delete()
    db.flush()
    return n


def _webpush_send(subscription_info: dict, data: str, cfg: dict) -> None:
    from pywebpush import webpush

    webpush(
        subscription_info=subscription_info,
        data=data,
        vapid_private_key=cfg["private"],
        vapid_claims={"sub": cfg["subject"]},
        ttl=3600,
    )


def send_to_user(
    db: Session,
    user_id,
    payload: dict[str, Any],
    *,
    sender: Optional[Callable[[dict, str, dict], None]] = None,
    env=None,
) -> int:
    """Send to every subscription of the user. Returns the count delivered. Never raises."""
    cfg = vapid_config(env)
    if cfg is None:
        return 0
    send = sender or _webpush_send
    sent = 0
    try:
        subs = db.query(PushSubscription).filter(PushSubscription.user_id == user_id).all()
        for s in subs:
            info = {"endpoint": s.endpoint, "keys": {"p256dh": s.p256dh, "auth": s.auth}}
            try:
                send(info, json.dumps(payload), cfg)
                sent += 1
            except Exception as exc:  # noqa: BLE001
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (404, 410):
                    db.delete(s)
                else:
                    log.warning("web push failed for user %s: %s", user_id, exc)
        db.flush()
    except Exception:  # noqa: BLE001
        log.warning("web push lookup failed for user %s", user_id, exc_info=True)
    return sent


def notify_new_runs(
    db: Session,
    user_id,
    run_ids_before: set,
    *,
    sender: Optional[Callable[[dict, str, dict], None]] = None,
    env=None,
) -> int:
    """After a sync: push once if a run exists that was not there before it."""
    if not push_enabled(env):
        return 0
    if not (run_ids_snapshot(db, user_id) - set(run_ids_before)):
        return 0
    payload = {"title": NEW_RUN_TITLE, "body": NEW_RUN_BODY, "url": NEW_RUN_URL}
    return send_to_user(db, user_id, payload, sender=sender, env=env)


def run_ids_snapshot(db: Session, user_id) -> set:
    return {r[0] for r in db.query(Workout.id).filter(Workout.user_id == user_id, Workout.workout_type == "run").all()}
