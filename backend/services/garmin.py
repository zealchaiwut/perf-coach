"""Garmin source (read-only, official Personal API only) — #2396.

Holds the credential storage and the on/off flag. Connecting and pulling
activities is HH-2; until then `sync_garmin` raises and every caller guards on
`is_enabled()`. Nothing here ever contacts Garmin, and nothing is ever sent to
it. Exercise data only (no sleep, resting HR, HRV or steps).

The API key and token are encrypted with `crypto.py` and are never logged,
returned or put in an error message.
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Optional

from backend.services import crypto

GARMIN_SOURCE = "garmin"

STATES = ("not_connected", "connected", "expired", "error")


def is_enabled() -> bool:
    """Whether the Garmin source is turned on. Default off."""
    return os.getenv("GARMIN_SYNC_ENABLED", "0").strip().lower() in ("1", "true", "yes", "on")


class GarminNotConfigured(Exception):
    """Raised when Garmin sync is requested before the pull is built (HH-2)."""


def save_credentials(
    session,
    user_id,
    *,
    api_key: Optional[str] = None,
    token: Optional[str] = None,
    api_key_expires_at: Optional[datetime] = None,
    token_expires_at: Optional[datetime] = None,
):
    """Store (encrypted) the user's key/token; one row per user. Caller commits."""
    from backend.models import GarminCredentials

    row = session.query(GarminCredentials).filter(GarminCredentials.user_id == user_id).first()
    if row is None:
        row = GarminCredentials(user_id=user_id)
        session.add(row)
    if api_key is not None:
        row.api_key_encrypted = crypto.encrypt_value(api_key)
    if token is not None:
        row.token_encrypted = crypto.encrypt_value(token)
    row.api_key_expires_at = api_key_expires_at
    row.token_expires_at = token_expires_at
    row.state = "connected"
    row.last_error = None
    return row


def get_secrets(session, user_id) -> Optional[dict]:
    """Decrypted {api_key, token} for in-process use only; None when not stored."""
    from backend.models import GarminCredentials

    row = session.query(GarminCredentials).filter(GarminCredentials.user_id == user_id).first()
    if row is None:
        return None
    return {
        "api_key": crypto.decrypt_value(row.api_key_encrypted) if row.api_key_encrypted else None,
        "token": crypto.decrypt_value(row.token_encrypted) if row.token_encrypted else None,
    }


def record_error(session, user_id, message: str) -> None:
    """Keep a short error on the row; never the key or token."""
    from backend.models import GarminCredentials

    row = session.query(GarminCredentials).filter(GarminCredentials.user_id == user_id).first()
    if row is not None:
        row.state = "error"
        row.last_error = (message or "")[:300]


def sync_garmin(user_id: str, *, full: bool = False, recorder=None) -> dict:
    """Entry point for the `garmin_sync` job. The pull is HH-2; callers must
    guard on `is_enabled()` first."""
    raise GarminNotConfigured("Garmin sync is not connected yet.")
