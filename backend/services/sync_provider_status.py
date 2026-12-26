"""Per-provider sync status for revamp training toolbar (P1-2)."""
from __future__ import annotations

from backend.services import source_registry as _source_registry
from backend.services.request_memo import memoized
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import (
    StravaActivity,
    StravaToken,
    StrydActivity,
    StrydCredentials,
    SyncJob,
    WorkerJobRun,
)


# Rows left in pending/running after a crash (UAT has June 2026 Stryd
# zombies) must not paint the toolbar as "Syncing…" forever. Incremental
# pulls finish in seconds; 15 minutes is well past a live job.
RUNNING_MAX_AGE = timedelta(minutes=15)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def job_is_live(started_at: Optional[datetime], created_at: Optional[datetime], *, now: Optional[datetime] = None) -> bool:
    """True when a pending/running SyncJob is young enough to still be executing."""
    now = now or _utc_now()
    ts = _as_utc(started_at) or _as_utc(created_at)
    if ts is None:
        return False
    return (now - ts) < RUNNING_MAX_AGE


def _active_rows(session: Session, user_id: uuid.UUID) -> dict[str, list]:
    """#2215: one query for every pending/running job (both providers), newest first."""
    rows = session.execute(
        select(SyncJob.source, SyncJob.status, SyncJob.started_at, SyncJob.created_at)
        .where(SyncJob.user_id == user_id)
        .where(SyncJob.status.in_(("pending", "running")))
        .order_by(SyncJob.created_at.desc())
    ).all()
    out: dict[str, list] = {}
    for r in rows:
        out.setdefault(r.source, []).append(r)
    return out


def _provider_running(session: Session, user_id: uuid.UUID, source: str) -> bool:
    row = session.execute(
        select(SyncJob)
        .where(SyncJob.user_id == user_id)
        .where(SyncJob.source == source)
        .where(SyncJob.status.in_(("pending", "running")))
        .order_by(SyncJob.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if row is None:
        return False
    return job_is_live(row.started_at, row.created_at)


def _last_completed(session: Session, user_id: uuid.UUID, source: str) -> Optional[SyncJob]:
    return session.execute(
        select(SyncJob)
        .where(SyncJob.user_id == user_id)
        .where(SyncJob.source == source)
        .where(SyncJob.status == "completed")
        .order_by(SyncJob.completed_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def _last_failed(session: Session, user_id: uuid.UUID, source: str) -> Optional[SyncJob]:
    return session.execute(
        select(SyncJob)
        .where(SyncJob.user_id == user_id)
        .where(SyncJob.source == source)
        .where(SyncJob.status == "failed")
        .order_by(SyncJob.completed_at.desc(), SyncJob.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()


def _pending_count(session: Session, user_id: uuid.UUID, source: str) -> int:
    return int(
        session.execute(
            select(func.count(SyncJob.id))
            .where(SyncJob.user_id == user_id)
            .where(SyncJob.source == source)
            .where(SyncJob.status == "pending")
        ).scalar()
        or 0
    )


_TOOLBAR_SYNC_JOB_TYPES = frozenset({"strava_sync", "stryd_sync"})
_NON_SYNC_JOB_TYPES = frozenset({
    "backfill",
    "precompute",
    "banister_refit",
    "daily_coach",
    "weekly_coach",
    "garmin_sync",
})


def _parse_snapshot_ts(raw: Any) -> Optional[datetime]:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return _as_utc(raw)
    try:
        return _as_utc(datetime.fromisoformat(str(raw).replace("Z", "+00:00")))
    except (TypeError, ValueError):
        return None


def snapshot_is_live_sync(job_snapshot: Optional[dict], *, now: Optional[datetime] = None) -> bool:
    """True when a status payload is an in-flight Strava/Stryd pull, not a stale backfill."""
    if not job_snapshot:
        return False
    st = (job_snapshot.get("status") or "").lower()
    if st not in ("running", "pending"):
        return False
    job_type = (job_snapshot.get("job_type") or "").lower()
    if job_type in _NON_SYNC_JOB_TYPES:
        return False
    if job_type and job_type not in _TOOLBAR_SYNC_JOB_TYPES and not job_type.endswith("_sync"):
        return False
    now = now or _utc_now()
    ts = (
        _parse_snapshot_ts(job_snapshot.get("started_at"))
        or _parse_snapshot_ts(job_snapshot.get("enqueued_at"))
        or _parse_snapshot_ts(job_snapshot.get("created_at"))
    )
    if ts is not None and not job_is_live(ts, ts, now=now):
        return False
    return True


_REAUTH_HINTS = (
    "unauthorized",
    "401",
    "credentials",
    "login failed",
    "reauth",
    "password",
    "reconnect",
)
_TEMP_UNAVAILABLE = "temporarily unavailable"


def _snapshot_source(job_snapshot: Optional[dict]) -> Optional[str]:
    """Which provider an in-memory / worker snapshot belongs to, if any."""
    if not job_snapshot:
        return None
    job_type = (job_snapshot.get("job_type") or "").lower()
    if job_type in _NON_SYNC_JOB_TYPES:
        return None
    if job_type in ("strava_sync", "strava"):
        return "strava"
    if job_type in ("stryd_sync", "stryd"):
        return "stryd"
    phase = (job_snapshot.get("phase") or "").lower()
    if phase == "pulling_strava":
        return "strava"
    if phase == "pulling_stryd":
        return "stryd"
    provider = (job_snapshot.get("provider") or "").lower()
    if provider in _source_registry.synced_keys():
        return provider
    return None


def _snapshot_running(job_snapshot: Optional[dict], source: str) -> bool:
    """True when the in-memory / worker snapshot is actively pulling this source."""
    if not job_snapshot:
        return False
    st = (job_snapshot.get("status") or "").lower()
    if st not in ("running", "pending"):
        return False
    return _snapshot_source(job_snapshot) == source


def _snapshot_success_at(job_snapshot: Optional[dict], source: str) -> Optional[datetime]:
    """finished_at from a successful in-memory / worker snapshot for this source."""
    if _snapshot_source(job_snapshot) != source:
        return None
    st = (job_snapshot.get("status") or "").lower()
    if st not in ("success", "completed", "ok"):
        return None
    return _parse_snapshot_ts((job_snapshot or {}).get("finished_at"))


def _later(*dts: Optional[datetime]) -> Optional[datetime]:
    present = [d for d in (_as_utc(x) for x in dts) if d is not None]
    return max(present) if present else None


def _last_worker_success_at(
    session: Session, user_id: uuid.UUID, source: str
) -> Optional[datetime]:
    try:
        val = session.execute(
            select(WorkerJobRun.finished_at)
            .where(WorkerJobRun.user_id == user_id)
            .where(WorkerJobRun.job_type == f"{source}_sync")
            .where(WorkerJobRun.status == "success")
            .where(WorkerJobRun.finished_at.isnot(None))
            .order_by(WorkerJobRun.finished_at.desc())
            .limit(1)
        ).scalar_one_or_none()
    except Exception:
        return None
    return _as_utc(val) if isinstance(val, datetime) else None


def _last_activity_synced_at(
    session: Session, user_id: uuid.UUID, source: str
) -> Optional[datetime]:
    model = StravaActivity if source == "strava" else StrydActivity
    try:
        val = session.execute(
            select(func.max(model.synced_at)).where(model.user_id == user_id)
        ).scalar()
    except Exception:
        return None
    return _as_utc(val) if isinstance(val, datetime) else None


def record_provider_sync_outcome(
    user_id: uuid.UUID,
    source: str,
    *,
    ok: bool,
    error: Optional[str] = None,
    items_synced: int = 0,
    started_at: Optional[datetime] = None,
    job_type: str = "incremental",
) -> None:
    """Write a completed/failed SyncJob so the toolbar last-synced clock persists.

    The in-process Strava pull (``run_strava_sync``) previously only updated the
    in-memory job registry. The toolbar reads last_success_at from this table,
    so a successful Sync now still showed "last synced unknown".
    """
    from backend.db import engine

    now = _utc_now()
    uid = uuid.UUID(str(user_id))
    with Session(engine) as session:
        session.add(
            SyncJob(
                user_id=uid,
                source=source,
                job_type=job_type,
                status="completed" if ok else "failed",
                started_at=_as_utc(started_at) or now,
                completed_at=now,
                activities_fetched=int(items_synced or 0),
                error_message=None if ok else (error or "Sync failed"),
            )
        )
        session.commit()


def _needs_reauth(source: str, last_error: Optional[str]) -> bool:
    if not last_error:
        return False
    blob = last_error.lower()
    if source == "strava":
        return STRAVA_REAUTH_MARKER in blob
    if source != "stryd":
        return False
    return any(hint in blob for hint in _REAUTH_HINTS)


# Matches the StravaReauthRequired message recorded in the sync log (#2055).
STRAVA_REAUTH_MARKER = "reconnect strava"
STRAVA_CATCHUP_AFTER = timedelta(hours=6)


def strava_catchup_needed(last_success_at: Optional[datetime], *, now: Optional[datetime] = None) -> bool:
    """On app open: sync if the last Strava sync is older than 6 hours (or never ran)."""
    last = _as_utc(last_success_at)
    if last is None:
        return True
    return ((now or _utc_now()) - last) > STRAVA_CATCHUP_AFTER


def stryd_state(
    *,
    connected: bool,
    running: bool = False,
    auth_failed: bool = False,
    token_usable: bool = False,
    unreachable: bool = False,
    last_success_at: Optional[str] = None,
    now: Optional[datetime] = None,
) -> str:
    """Single source of truth for Stryd: ok | syncing | stale | reauth | unreachable.

    ``auth_failed`` (StrydCredentials.auth_failed_at set) only means reauth when
    the cached session token can no longer be used; while the token works the
    flag is stale and Sync new must stay available.
    """
    if not connected:
        return "reauth"
    if running:
        return "syncing"
    if auth_failed and not token_usable:
        return "reauth"
    if unreachable:
        return "unreachable"
    if not last_success_at:
        return "stale"
    try:
        last = datetime.fromisoformat(str(last_success_at).replace("Z", "+00:00"))
    except ValueError:
        return "stale"
    if ((now or _utc_now()) - _as_utc(last)) >= timedelta(hours=48):
        return "stale"
    return "ok"


def _one_provider(
    session: Session,
    user_id: uuid.UUID,
    source: str,
    *,
    connected: bool,
    job_snapshot: Optional[dict] = None,
    active: Optional[list] = None,
) -> dict[str, Any]:
    if active is None:
        active = _active_rows(session, user_id).get(source, [])
    running = _snapshot_running(job_snapshot, source) or (
        bool(active) and job_is_live(active[0].started_at, active[0].created_at)
    )
    last_ok = _last_completed(session, user_id, source)
    last_fail = _last_failed(session, user_id, source)
    last_success_dt = _later(
        last_ok.completed_at if last_ok is not None else None,
        _snapshot_success_at(job_snapshot, source),
        _last_worker_success_at(session, user_id, source),
        _last_activity_synced_at(session, user_id, source),
    )
    last_error = None
    fail_at = None
    if last_fail is not None:
        fail_at = _as_utc(last_fail.completed_at) or _as_utc(last_fail.created_at)
    if fail_at is not None and (last_success_dt is None or fail_at >= last_success_dt):
        last_error = last_fail.error_message or "Sync failed"
    last_success_at = last_success_dt.isoformat() if last_success_dt is not None else None

    return {
        "provider": source,
        "connected": connected,
        "last_success_at": last_success_at,
        "pending_count": sum(1 for r in active if r.status == "pending"),
        "last_error": last_error,
        "running": running,
        "needs_reauth": _needs_reauth(source, last_error),
    }


@memoized("build_providers")
def build_providers(
    session: Session,
    user_id: uuid.UUID,
    *,
    job_snapshot: Optional[dict] = None,
) -> dict[str, Any]:
    """Strava + Stryd provider rows for ``GET /api/sync/status``."""
    uid = uuid.UUID(str(user_id))
    strava_connected = (
        session.query(StravaToken).filter(StravaToken.user_id == uid).first() is not None
    )
    stryd_cred = session.query(StrydCredentials).filter(StrydCredentials.user_id == uid).first()
    stryd_connected = stryd_cred is not None
    from backend.services.stryd import cached_token_usable

    stryd_auth_failed = stryd_cred is not None and getattr(stryd_cred, "auth_failed_at", None) is not None
    stryd_token_ok = stryd_cred is not None and cached_token_usable(stryd_cred)
    active_by_source = _active_rows(session, uid)
    strava = _one_provider(
        session,
        uid,
        "strava",
        connected=strava_connected,
        job_snapshot=job_snapshot,
        active=active_by_source.get("strava", []),
    )
    stryd = _one_provider(
        session,
        uid,
        "stryd",
        connected=stryd_connected,
        job_snapshot=job_snapshot,
        active=active_by_source.get("stryd", []),
    )
    if stryd_auth_failed:
        if stryd_token_ok:
            # Token still works: the flag is stale. Do not show Needs password.
            stryd["needs_reauth"] = False
            if stryd["last_error"] and _needs_reauth("stryd", stryd["last_error"]):
                stryd["last_error"] = None
        else:
            stryd["needs_reauth"] = True
    return {"strava": strava, "stryd": stryd}


def dot_state(provider: dict[str, Any], *, now: Optional[datetime] = None) -> str:
    """green | amber | red for UI tests."""
    now = now or _utc_now()
    if not provider.get("connected"):
        return "red"
    if provider.get("needs_reauth"):
        return "amber"
    err = provider.get("last_error") or ""
    if err:
        if _TEMP_UNAVAILABLE in str(err).lower():
            return "amber"
        return "red"
    ts = provider.get("last_success_at")
    if not ts:
        return "amber"
    try:
        last = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return "amber"
    age = now - last
    if age >= timedelta(hours=48):
        return "amber"
    return "green"


def provider_ui_state(provider: dict[str, Any], *, now: Optional[datetime] = None) -> str:
    """syncing | failed | stale | ok — Log toolbar pills. Nav uses nav_ui_state."""
    if provider.get("running"):
        return "syncing"
    if provider.get("needs_reauth"):
        return "failed"
    err = str(provider.get("last_error") or "")
    if err and _TEMP_UNAVAILABLE not in err.lower():
        return "failed"
    if not provider.get("connected"):
        return "failed"
    colour = dot_state(provider, now=now)
    if colour == "red":
        return "failed"
    if colour == "amber":
        return "stale"
    return "ok"


_BKK = ZoneInfo("Asia/Bangkok")
_PROVIDER_NAMES = {k: _source_registry.name(k) for k in _source_registry.synced_keys()}


def format_sync_clock(iso: Optional[str], *, now: Optional[datetime] = None) -> str:
    """06:58 same Bangkok day; Yesterday 21:14; 3 Nov otherwise."""
    if not iso:
        return ""
    try:
        last = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return ""
    last = _as_utc(last)
    if last is None:
        return ""
    last_bkk = last.astimezone(_BKK)
    now_bkk = (now or _utc_now()).astimezone(_BKK)
    clock = last_bkk.strftime("%H:%M")
    last_d = last_bkk.date()
    today = now_bkk.date()
    if last_d == today:
        return clock
    if last_d == today - timedelta(days=1):
        return f"Yesterday {clock}"
    return f"{last_bkk.day} {last_bkk.strftime('%b')}"


def nav_ui_state(provider: dict[str, Any], *, now: Optional[datetime] = None) -> str:
    """ok | syncing | attention | failed — ring colour. Maps dot_state amber to attention."""
    if provider.get("running"):
        return "syncing"
    colour = dot_state(provider, now=now)
    if colour == "red":
        return "failed"
    if colour == "amber":
        return "attention"
    return "ok"


def nav_ui_action(provider: dict[str, Any], state: str) -> Optional[str]:
    if state == "syncing":
        return None
    if not provider.get("connected"):
        return "reconnect"
    if provider.get("needs_reauth"):
        return "reauth"
    if state == "failed":
        return "retry"
    return None


def nav_ui_label(provider: dict[str, Any], state: str, *, now: Optional[datetime] = None) -> str:
    if state == "syncing":
        return "Syncing…"
    action = nav_ui_action(provider, state)
    if action == "reauth":
        return "Reconnect" if provider.get("provider") == "strava" else "Sign in again"
    if action == "reconnect":
        return "Reconnect"
    if action == "retry":
        return "Retry"
    clock = format_sync_clock(provider.get("last_success_at"), now=now)
    return clock or "Never"


SIGN_IN_AGAIN = "Sign in again"


def provider_sync_state(provider: dict[str, Any]) -> str:
    """Canonical status every surface reads (#2122): ok | syncing | failed | needs_signin.

    Home pill, gear tooltip, Training and the drawer's Source and sync all
    derive their wording from this one value (plus ``status_reason``).
    """
    if provider.get("running"):
        return "syncing"
    if provider.get("connected") and provider.get("needs_reauth"):
        return "needs_signin"
    err = str(provider.get("last_error") or "")
    if not provider.get("connected"):
        return "failed"
    if err and _TEMP_UNAVAILABLE not in err.lower():
        return "failed"
    return "ok"


def provider_status_reason(provider: dict[str, Any], state: str) -> Optional[str]:
    if state == "needs_signin":
        return SIGN_IN_AGAIN
    if state == "failed":
        if not provider.get("connected"):
            return "Not connected"
        return str(provider.get("last_error") or "Sync failed").strip().splitlines()[0][:160]
    return None


# #2375: four states, fixed words, on every page (Home, Training, Settings, phone).
SYNC_WORDS = {"up_to_date": "Up to date", "syncing": "Syncing", "sign_in_again": "Sign in again",
              "not_connected": "Not connected"}


def sync_word_state(provider: dict[str, Any]) -> str:
    """up_to_date | syncing | sign_in_again | not_connected: the one state every surface shows."""
    if provider.get("running"):
        return "syncing"
    if not provider.get("connected"):
        return "not_connected"
    if provider.get("needs_reauth"):
        return "sign_in_again"
    return "up_to_date"


def sync_word_label(state: str) -> str:
    """The one label function. Unknown state falls back to Not connected."""
    return SYNC_WORDS.get(state, SYNC_WORDS["not_connected"])


def annotate_provider(provider: dict[str, Any], *, now: Optional[datetime] = None) -> dict[str, Any]:
    out = dict(provider)
    sync_state = provider_sync_state(out)
    out["sync_state"] = sync_state
    out["status_reason"] = provider_status_reason(out, sync_state)
    state = nav_ui_state(out, now=now)
    out["ui_state"] = state
    out["ui_action"] = nav_ui_action(out, state)
    out["ui_label"] = nav_ui_label(out, state, now=now)
    out["sync_word_state"] = sync_word_state(out)
    out["sync_word"] = sync_word_label(out["sync_word_state"])
    return out


def overall_state(
    providers: dict[str, Any],
    *,
    job_status: Optional[str] = None,
    now: Optional[datetime] = None,
) -> str:
    """Worst of the two providers. A live job paints syncing ahead of failed/attention."""
    st = (job_status or "").lower()
    states = [nav_ui_state(providers.get(k) or {}, now=now) for k in _source_registry.active_sync_keys()]
    if st in ("running", "pending") or "syncing" in states:
        return "syncing"
    if "failed" in states:
        return "failed"
    if "attention" in states:
        return "attention"
    return "ok"


def overall_label(
    providers: dict[str, Any],
    overall: str,
    *,
    now: Optional[datetime] = None,
) -> str:
    if overall == "syncing":
        return "Settings · syncing"
    if overall == "ok":
        latest = None
        for p in providers.values():
            ts = (p or {}).get("last_success_at")
            if ts and (latest is None or str(ts) > str(latest)):
                latest = ts
        clock = format_sync_clock(latest, now=now)
        return f"Settings · all synced {clock}".rstrip() if clock else "Settings · all synced"
    for key in _source_registry.active_sync_keys():
        p = providers.get(key) or {}
        name = _PROVIDER_NAMES[key]
        if overall == "attention" and p.get("ui_state") == "attention":
            if key == "strava" and (p.get("needs_reauth") or p.get("ui_action") == "reauth"):
                return "Settings · Strava needs reconnecting"
            if p.get("needs_reauth") or p.get("ui_action") == "reauth":
                return f"Settings · {name} · {SIGN_IN_AGAIN}"
            return f"Settings · {name} needs attention"
        if overall == "failed" and p.get("sync_state") == "needs_signin":
            return f"Settings · {name} · {SIGN_IN_AGAIN}"
        if overall == "failed" and p.get("ui_state") == "failed":
            if not p.get("connected"):
                return f"Settings · {name} not connected"
            return f"Settings · {name} sync failed"
    return "Settings"


def decorate_sync_status(payload: dict[str, Any], *, now: Optional[datetime] = None) -> dict[str, Any]:
    """Add ui_state / ui_label / ui_action per provider plus top-level overall."""
    now = now or _utc_now()
    raw = payload.get("providers") or {}
    providers = {
        key: annotate_provider(raw.get(key) or {}, now=now) for key in _source_registry.active_sync_keys()
    }
    payload["providers"] = providers
    payload["overall"] = overall_state(providers, job_status=payload.get("status"), now=now)
    payload["overall_label"] = overall_label(providers, payload["overall"], now=now)
    return payload

# --- Scheduled-sync health (#2084) -------------------------------------------
SCHEDULED_SYNC_STALE_AFTER = timedelta(hours=6)
_BKK = ZoneInfo("Asia/Bangkok")


def scheduled_sync_health(run: Any, *, now: Optional[datetime] = None) -> dict[str, Any]:
    """Health of the worker's scheduled Strava sync from its latest worker_job_runs row.

    ``run`` is a row-like (status/error/started_at/finished_at) or None. ``stale``
    is True when the last run is older than 6 hours, or there never was one.
    """
    now = now or _utc_now()
    if run is None:
        return {"state": "never", "last_run_at": None, "error": None, "stale": True,
                "line": "Scheduled sync · never run"}
    when = _as_utc(run.finished_at) or _as_utc(run.started_at)
    local, local_now = when.astimezone(_BKK), now.astimezone(_BKK)
    stamp = local.strftime("%H:%M")
    if local.date() != local_now.date():
        stamp = f"{local.day} {local.strftime('%b')} {stamp}"
    status = (run.status or "").lower()
    if status == "error":
        reason = (run.error or "unknown error").strip().splitlines()[0][:160]
        state, tail = "failed", f"failed: {reason}"
    elif status == "running":
        state, tail = "running", "running"
    else:
        state, tail = "ok", "ok"
    return {
        "state": state,
        "last_run_at": when.isoformat(),
        "error": run.error if state == "failed" else None,
        "stale": (now - when) > SCHEDULED_SYNC_STALE_AFTER,
        "line": f"Scheduled sync · last run {stamp} · {tail}",
    }
