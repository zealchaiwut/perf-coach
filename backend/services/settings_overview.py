"""Settings → Data overview (#2392). One owner for every sentence and count on that section.

Plain words only: job types are named for people ("Strava, load, coach"), never as
snake_case, and jobs that ran together collapse into one row.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

_BKK = ZoneInfo("Asia/Bangkok")
GROUP_GAP = timedelta(minutes=20)

JOB_WORDS = {
    "strava_sync": "Strava",
    "stryd_sync": "Stryd",
    "garmin_sync": "Garmin",
    "precompute": "load",
    "precompute_nightly": "load",
    "backfill": "history",
    "form_metrics_backfill": "history",
    "banister_refit": "load model",
    "daily_coach": "coach",
    "weekly_coach": "coach",
    "week_draft": "plan",
    "axis_snapshot": "fitness",
    "race_predictions": "race times",
    "load_plan_snapshots": "load",
}
STATUS_WORDS = {"done": "Done", "failed": "Failed", "running": "Running", "queued": "Waiting"}


def job_word(job_type: Optional[str]) -> str:
    jt = (job_type or "").strip()
    if jt in JOB_WORDS:
        return JOB_WORDS[jt]
    return jt.replace("_", " ").strip() or "job"


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def when_words(dt: Optional[datetime], now: Optional[datetime] = None) -> str:
    """'today 08:46', 'yesterday 21:14', '3 Nov 08:46' in Bangkok time."""
    dt = _utc(dt)
    if dt is None:
        return ""
    now = _utc(now) or datetime.now(timezone.utc)
    local, today = dt.astimezone(_BKK), now.astimezone(_BKK).date()
    clock = local.strftime("%H:%M")
    if local.date() == today:
        return f"today {clock}"
    if local.date() == today - timedelta(days=1):
        return f"yesterday {clock}"
    return f"{local.day} {local.strftime('%b')} {clock}"


def group_jobs(rows: list[dict], now: Optional[datetime] = None) -> list[dict]:
    """Newest-first rows -> groups of jobs that ran within GROUP_GAP of each other."""
    groups: list[dict] = []
    for r in rows:
        at = _utc(r.get("created_at"))
        if at is None:
            continue
        g = groups[-1] if groups else None
        if g is not None and g["_oldest"] - at <= GROUP_GAP:
            g["_oldest"] = at
            g["_rows"].append(r)
        else:
            groups.append({"_oldest": at, "_newest": at, "_rows": [r]})
    out = []
    for g in groups:
        statuses = {x.get("status") for x in g["_rows"]}
        status = "failed" if "failed" in statuses else "running" if "running" in statuses else \
            "queued" if "queued" in statuses else "done"
        names: list[str] = []
        for x in reversed(g["_rows"]):
            w = job_word(x.get("job_type"))
            if w not in names:
                names.append(w)
        out.append({
            "when": when_words(g["_newest"], now),
            "names": ", ".join(names[:1]).capitalize() + (", " + ", ".join(names[1:]) if len(names) > 1 else ""),
            "status": status,
            "status_word": STATUS_WORDS[status],
        })
    return out


def data_summary(last_sync: Optional[datetime], last_recalc: Optional[datetime],
                 now: Optional[datetime] = None) -> dict[str, Any]:
    ls, lr = _utc(last_sync), _utc(last_recalc)
    if ls is None and lr is None:
        return {"title": "Nothing synced yet", "line": "Connect a service, then sync.", "up_to_date": False}
    if ls is not None and lr is not None and lr >= ls - timedelta(minutes=30):
        return {"title": "Your numbers are up to date",
                "line": f"Synced and recalculated {when_words(max(ls, lr), now)}", "up_to_date": True}
    parts = []
    if ls is not None:
        parts.append(f"Synced {when_words(ls, now)}")
    parts.append(f"recalculated {when_words(lr, now)}" if lr is not None else "not recalculated yet")
    return {"title": "Your numbers need a recalculation", "line": ", ".join(parts), "up_to_date": False}


def build_overview(session, user_id, now: Optional[datetime] = None) -> dict[str, Any]:
    from sqlalchemy import func

    from backend.models import TrainingLoadSnapshot
    from backend.services import dedupe, job_queue
    from backend.services.sync_provider_status import build_providers

    providers = build_providers(session, user_id)
    syncs = [p.get("last_success_at") for p in providers.values() if p.get("last_success_at")]
    parsed = []
    for s in syncs:
        if isinstance(s, str):
            try:
                s = datetime.fromisoformat(s.replace("Z", "+00:00"))
            except ValueError:
                continue
        parsed.append(_utc(s))
    last_sync = max(parsed) if parsed else None
    last_recalc = session.query(func.max(TrainingLoadSnapshot.computed_at)).filter(
        TrainingLoadSnapshot.user_id == user_id).scalar()
    found = dedupe.find_duplicates(session, user_id)
    pairs = len(found.get("likely", [])) + len(found.get("possible", []))
    try:
        jobs = group_jobs(job_queue.list_for_user(user_id, limit=60), now)
    except Exception:
        jobs = []
    return {
        **data_summary(last_sync, last_recalc, now),
        "duplicates": {"pairs": pairs,
                       "line": f"{pairs} pair{'s' if pairs != 1 else ''} to look at" if pairs else "None found"},
        "jobs": jobs,
    }
