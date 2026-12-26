"""Revamp Home — today hero, race-week plan panel, alert strip (P5-1)."""
from __future__ import annotations

import re
from backend.services import source_registry as _source_registry
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import Decision, PlannedSession, Race, UserPreferences, Workout
from backend.services.coach_block import checkin_state, fetch_coach_block, newest_due, review_lines
from backend.services.load_plan import ACWR_CEILING_MULT
from backend.services.perf_a_race import next_a_race
from backend.services.plan_match_payload import planned_tss_estimate
from backend.services.plan_matching import _planned_duration_seconds
from backend.services.plan_rules_engine import PlanSessionView, effective_plan_source_attr
from backend.services.revamp_load_plan import chronic_weekly_tss, revamp_week_load
from backend.services.race_finish_estimate import estimate_race_finish
from backend.services.week_view import week_payload as week_board
from backend.services.sync_provider_status import build_providers, dot_state, sync_word_label, sync_word_state
from backend.services.training_load import estimate_historical_pace_and_tss, estimate_planned_session_metrics
from backend.services.weekly_rollup import normalize_week_start
from backend.services.week_view import week_view
from backend.utils.time import today_bangkok

FUEL_DEFAULT = "Gels every 30 min from 40"
RACE_REMINDER_COPY = "Nothing new on race day. Same gels, same timing, same shoes."
FIRST_10K_PACE_BUFFER_SEC = 10
SYNC_STALE_HOURS = 48

_EFFORT_LABELS = {
    1: "Recovery",
    2: "Easy",
    3: "Easy",
    4: "Steady",
    5: "Moderate",
    6: "Threshold",
    7: "Hard",
    8: "Hard",
    9: "Hard",
    10: "Max",
}


def format_pace_seconds_per_km(sec: Optional[int]) -> Optional[str]:
    if sec is None or sec <= 0:
        return None
    m, s = divmod(int(sec), 60)
    return f"{m}:{s:02d} /km"


def _effort_label(structure: Optional[dict]) -> str:
    if not isinstance(structure, dict):
        return "—"
    raw = structure.get("effort") or structure.get("target_effort") or structure.get("zone")
    if isinstance(raw, str) and raw.strip():
        return raw.strip().title()
    try:
        return _EFFORT_LABELS.get(int(raw), "Moderate")
    except (TypeError, ValueError):
        return "Moderate"


def _duration_minutes(session_type: str, structure: Optional[dict]) -> Optional[int]:
    sec = _planned_duration_seconds(structure)
    if sec:
        return max(1, int(round(sec / 60)))
    from backend.services.training_load import _planned_duration_minutes

    dm = _planned_duration_minutes(session_type, structure)
    return int(round(dm)) if dm else None


def _session_tiles(session: Session, row: PlannedSession) -> dict[str, Any]:
    baseline = estimate_historical_pace_and_tss(row.user_id, session)
    est = estimate_planned_session_metrics(baseline, row.session_type, row.structure)
    return {
        "target_tss": planned_tss_display(session, row, est),
        "duration_min": _duration_minutes(row.session_type or "", row.structure if isinstance(row.structure, dict) else None),
        "effort": _effort_label(row.structure if isinstance(row.structure, dict) else None),
    }


def planned_tss_display(session: Session, row: PlannedSession, est: Optional[dict] = None) -> Optional[float]:
    val = planned_tss_estimate(session, row)
    if val is not None:
        return val
    if est and est.get("estimated_tss") is not None:
        return float(est["estimated_tss"])
    return None


def _source_subtitle(plan_source: str) -> str:
    if plan_source == "coach":
        return "From your coach"
    if plan_source == "support":
        return "Your support session"
    return "Planned in the app"


def _sync_freshness_hours(last_success_at: Optional[str], now: datetime) -> Optional[float]:
    if not last_success_at:
        return None
    try:
        last = datetime.fromisoformat(last_success_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return (now - last.astimezone(timezone.utc)).total_seconds() / 3600.0


def sync_alert(provider_rows: dict[str, Any], *, now: Optional[datetime] = None) -> Optional[dict[str, Any]]:
    """True when any connected provider is in error or last sync is >= 48h old."""
    now = now or datetime.now(timezone.utc)
    stale_sources: list[str] = []
    for source in _source_registry.active_sync_keys():
        p = provider_rows.get(source) or {}
        if not p.get("connected"):
            continue
        if p.get("last_error"):
            return {
                "rule_id": "sync_error",
                "message": f"{source.title()} sync failed — open Integrations to retry.",
                "href": "/v2/settings#integrations",
            }
        age_h = _sync_freshness_hours(p.get("last_success_at"), now)
        if age_h is None or age_h > SYNC_STALE_HOURS:
            stale_sources.append(source.title())
    if stale_sources:
        return {
            "rule_id": "sync_stale",
            "message": f"Last sync {' and '.join(stale_sources)} older than {SYNC_STALE_HOURS} hours.",
            "href": "/v2/settings#integrations",
        }
    return None




_GEL_LINE = re.compile(r"(gel|fuel)", re.I)


def _fuel_timing_line(session: Session, user_id: uuid.UUID, race: Race) -> str:
    """Race fuel line from today's or race-day plan notes, else default."""
    rows = (
        session.query(PlannedSession)
        .filter(
            PlannedSession.status != "draft",
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date == race.race_date,
        )
        .all()
    )
    for row in rows:
        for text in (row.notes, row.name):
            if text and _GEL_LINE.search(text):
                return text.strip()
        struct = row.structure if isinstance(row.structure, dict) else {}
        for key in ("fuel_note", "fuel", "notes"):
            val = struct.get(key)
            if isinstance(val, str) and _GEL_LINE.search(val):
                return val.strip()
    return FUEL_DEFAULT


RACE_SPLIT_KM = 5.0


def race_goal_splits(goal_sec: Optional[int], distance_km: Optional[float], pace_spk: Optional[int]) -> list[dict[str, Any]]:
    """Goal pace x 5 km; the last part is the remainder and ends on the goal time."""
    if not goal_sec or not distance_km or not pace_spk:
        return []
    out: list[dict[str, Any]] = []
    done = 0.0
    while done < distance_km - 1e-9:
        seg = min(RACE_SPLIT_KM, distance_km - done)
        end = done + seg
        last = end >= distance_km - 1e-9
        cum = int(goal_sec) if last else int(round(pace_spk * end))
        out.append({
            "from_km": round(done, 4), "to_km": round(end, 4), "km": round(seg, 4),
            "split_sec": cum - (out[-1]["cumulative_sec"] if out else 0),
            "cumulative_sec": cum, "cumulative_label": format_race_time(cum),
        })
        done = end
    return out


def race_plan_panel(session: Session, user_id: uuid.UUID, race: Race, today: date) -> dict[str, Any]:
    est = estimate_race_finish(user_id, race, today=today, db=session)
    distance = float(race.distance_km) if race.distance_km else None
    est_sec = est.get("est_sec")
    pace_spk = None
    if est_sec and distance:
        pace_spk = int(round(est_sec / distance))
    cap_spk = pace_spk + FIRST_10K_PACE_BUFFER_SEC if pace_spk is not None else None
    from backend.services.race_list import canonical_race_km, _pace as _race_pace

    _goal_raw = getattr(race, "goal_time_seconds", None)
    goal_sec = int(_goal_raw) if _goal_raw is not None else None
    goal_pace = _race_pace(goal_sec, distance) or getattr(race, "goal_pace_seconds_per_km", None)
    return {
        "race_id": str(race.id),
        "race_name": race.name,
        "days_to_race": (race.race_date - today).days,
        "goal_pace_seconds_per_km": goal_pace,
        "goal_pace_label": format_pace_seconds_per_km(goal_pace),
        "goal_splits": race_goal_splits(goal_sec, canonical_race_km(distance), goal_pace),
        "fuel_timing": _fuel_timing_line(session, user_id, race),
        "target_pace_seconds_per_km": pace_spk,
        "target_pace_label": format_pace_seconds_per_km(pace_spk),
        "first_10k_cap_seconds_per_km": cap_spk,
        "first_10k_cap_label": format_pace_seconds_per_km(cap_spk),
        "reminder_copy": RACE_REMINDER_COPY,
    }


def _today_day(board: dict[str, Any], today: date) -> Optional[dict[str, Any]]:
    iso = today.isoformat()
    for day in board.get("days") or []:
        if day.get("date") == iso:
            return day
    return None


def _uuid_or_none(raw: Any) -> Optional[uuid.UUID]:
    """Parse a planned-session id; race items (``race-<uuid>``) and junk give None."""
    try:
        return uuid.UUID(str(raw)) if raw else None
    except (ValueError, AttributeError, TypeError):
        return None


def _race_hero(primary: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    """Hero for a race day: the race card as given, never looked up as a planned session."""
    rid = primary.get("race_id") or str(primary.get("id") or "").removeprefix("race-")
    return {
        "state": "race",
        "session": {
            "id": primary.get("id"), "name": primary.get("name"), "kind": "race", "status": primary.get("status") or "planned",
            "race_id": rid, "workout_id": primary.get("workout_id"), "date": primary.get("date"), "distance_km": primary.get("distance_km"),
            "duration_min": primary.get("duration_min"), "tss": primary.get("tss"),
            "tiles": {}, "support_blocks": [], "mark_done_allowed": False,
        },
        "plan_link": "/v2/training/plan",
        "race_link": f"/v2/performance?tab=season&race={rid}" if rid else "/v2/performance?tab=season",
        "extra_items_count": max(0, len(items) - 1),
    }


def build_today_hero(
    session: Session,
    user_id: uuid.UUID,
    today: date,
    *,
    board: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    board = board or week_board(user_id, normalize_week_start(today), session=session, today=today)
    day = _today_day(board, today)
    if day is None:
        return {"state": "empty", "session": None, "plan_link": "/v2/training/plan"}

    items = list(day.get("items") or [])
    if day.get("rest_placeholder") and not items:
        return {"state": "rest", "session": None, "plan_link": "/v2/training/plan"}

    if not items:
        return {
            "state": "empty",
            "session": None,
            "plan_link": "/v2/training/plan",
            "empty_copy": "Nothing on the plan for today.",
        }

    primary = items[0]
    if (primary.get("kind") or "").lower() == "race" or _uuid_or_none(primary.get("id")) is None:
        return _race_hero(primary, items)
    # load full row for structure / mark-done
    ps_id = primary.get("id")
    row = session.get(PlannedSession, uuid.UUID(ps_id)) if ps_id else None
    status = primary.get("status") or "planned"
    src = primary.get("plan_source") or "support"
    kind = (primary.get("kind") or "").lower()
    is_run = kind.startswith("run") or (row and (row.session_type or "").lower() == "run")
    mark_done = bool(row) and not is_run and src in ("support", "user", "mine") and status == "planned"

    support_blocks: list[dict[str, Any]] = []
    for extra in items[1:]:
        ex_src = extra.get("plan_source") or "support"
        ex_kind = (extra.get("kind") or "").lower()
        ex_status = extra.get("status") or "planned"
        ex_id = extra.get("id")
        ex_uid = _uuid_or_none(ex_id)
        ex_row = session.get(PlannedSession, ex_uid) if ex_uid else None
        can_done = bool(ex_row) and not (ex_kind.startswith("run")) and ex_src in ("support", "user", "mine") and ex_status == "planned"
        support_blocks.append(
            {
                "id": ex_id,
                "name": extra.get("name"),
                "status": ex_status,
                "mark_done_allowed": can_done,
            }
        )

    session_block = {
        "id": ps_id,
        "name": primary.get("name"),
        "notes": primary.get("notes"),
        "plan_source": src,
        "status": status,
        "kind": kind,
        "source_subtitle": _source_subtitle(src),
        "tiles": _session_tiles(session, row) if row else {},
        "mark_done_allowed": mark_done,
        "run_auto_complete_note": "Ticks itself when Strava syncs" if is_run else None,
        "support_blocks": support_blocks,
    }
    state = "done" if status == "done" else "planned"
    if status == "planned" and len(items) > 1 and all(i.get("status") == "done" for i in items[1:]):
        pass
    return {
        "state": state,
        "session": session_block,
        "plan_link": "/v2/training/plan",
        "extra_items_count": max(0, len(items) - 1),
    }


def week_planned_over_ceiling(session: Session, user_id: uuid.UUID, today: date) -> Optional[dict[str, Any]]:
    ws = normalize_week_start(today)
    we = ws + timedelta(days=6)
    baseline = estimate_historical_pace_and_tss(user_id, session)
    rows = (
        session.query(PlannedSession)
        .filter(
            PlannedSession.status != "draft",
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= ws,
            PlannedSession.planned_date <= we,
            PlannedSession.status.notin_(("missed", "skipped")),
        )
        .all()
    )
    views: list[PlanSessionView] = []
    for p in rows:
        est = estimate_planned_session_metrics(baseline, p.session_type, p.structure)
        views.append(
            PlanSessionView(
                id=p.id,
                planned_date=p.planned_date,
                session_type=p.session_type,
                structure=p.structure if isinstance(p.structure, dict) else None,
                source=effective_plan_source_attr(p),
                estimated_tss=float(est.get("estimated_tss") or 0),
            )
        )
    chronic = chronic_weekly_tss(session, user_id, today)
    ceiling = round(ACWR_CEILING_MULT * chronic, 1)
    week_tss = sum(v.estimated_tss for v in views)
    if week_tss <= ceiling:
        return None
    return {
        "rule_id": "week_planned_ceiling",
        "message": f"Week planned load {week_tss:.0f} TSS exceeds the ceiling ({ceiling:.0f}).",
        "href": "/v2/training/plan",
        "week_planned_tss": round(week_tss, 1),
        "ceiling_tss": ceiling,
    }


from backend.services.score_format import display_tss, format_duration_hms, format_duration_min, short_race_name  # noqa: E402


def format_race_time(seconds: Optional[int]) -> Optional[str]:
    return format_duration_hms(seconds)




def _races_in_week(session: Session, user_id: uuid.UUID, ws: date, we: date) -> dict[str, Race]:
    rows = (
        session.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.race_date >= ws,
            Race.race_date <= we,
            Race.status == "planned",
        )
        .all()
    )
    return {r.race_date.isoformat(): r for r in rows}






def build_focus_teaser(session: Session, user_id: uuid.UUID, today: date, radar: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    from backend.services import focus_ranking as fr
    from backend.services.radar_payload import build_radar

    race = next_a_race(session, user_id, today)
    km = float(race.distance_km) if race is not None and race.distance_km else None
    axes = (radar if radar is not None else build_radar(session, user_id, today))["axes"]  # #2169: reuse the cached radar
    ranked = fr.rank_axes(axes, km)
    focus = ranked.get("focus")
    advice = None
    axis = None
    score = None
    if focus:
        axis = focus.get("axis")
        score = focus.get("score")
        advice = (ranked.get("advice") or {}).get(axis) or fr.WORK_MAP.get(axis or "", {}).get("advice")
    return {
        "axis": axis,
        "score": score,
        "advice": advice,
        "href": "/v2/performance",
    }






def build_alerts(
    *,
    provider_rows: dict[str, Any],
    review_due: Optional[Decision],
    checkin: dict[str, Any],
    ceiling_hit: Optional[dict[str, Any]],
    now: Optional[datetime] = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    sync = sync_alert(provider_rows, now=now)
    if sync:
        out.append(sync)
    if checkin.get("state") == "due":
        out.append(
            {
                "rule_id": "weekly_checkin",
                "message": "Weekly coach check-in is due.",
                "href": checkin.get("link") or "/coach",
            }
        )
    if review_due is not None:
        lines = review_lines(review_due.raw_text)
        snippet = lines[0] if lines else "A past decision needs your review."
        out.append(
            {
                "rule_id": "review_due",
                "message": snippet,
                "href": "/v2/performance#coach",
                "decision_id": str(review_due.id),
            }
        )
    if ceiling_hit:
        out.append({k: ceiling_hit[k] for k in ("rule_id", "message", "href")})
    return out





# ---------------------------------------------------------------------------
# #2064 Home v3: one payload for every card (display names, chips, form, races)
# ---------------------------------------------------------------------------
from backend.services.page_frame import fmt_date as _pf_fmt_date, phase_words as _pf_phase_words  # noqa: E402  #2381
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt_day_short(d: date) -> str:
    """6 Dec — never ISO or US dates on screen."""
    return f"{d.day} {_MONTHS[d.month - 1]}"


def display_name(raw: Optional[str]) -> Optional[str]:
    """Profile name with its first letter capitalised (zeal -> Zeal)."""
    name = (raw or "").strip()
    if not name:
        return None
    return name[:1].upper() + name[1:]


def _name_key(s: Optional[str]) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def activity_name_if_different(race_name: Optional[str], activity_name: Optional[str]) -> Optional[str]:
    """#2388: the activity name is shown under a race only when it really differs.
    "Bangsaen21" vs "Bangsaen21 2026" (one contains the other, ignoring case and
    punctuation) is the same name twice, so it returns None."""
    a, r = _name_key(activity_name), _name_key(race_name)
    if not a or a == r or a in r or r in a:
        return None
    return activity_name


def workout_display_name(w: Any, race: Any = None) -> dict[str, Optional[str]]:
    """#2221: the one display name for a workout. Race-linked: the race name, the source name as subtitle."""
    raw = getattr(w, "name", None)
    if race is not None and getattr(race, "name", None):
        return {"name": race.name, "subtitle": activity_name_if_different(race.name, raw)}
    return {"name": raw or "Session", "subtitle": None}


def form_meaning(tsb: Optional[float]) -> Optional[str]:
    if tsb is None:
        return None
    n = int(round(tsb))
    shown = f"−{abs(n)}" if n < 0 else str(n)
    if n >= 5:
        meaning = "fresh, ready for a quality day"
    elif n >= -5:
        meaning = "balanced"
    elif n >= -15:
        meaning = "normal in a build week"
    else:
        meaning = "heavy fatigue, keep it easy"
    return f"Freshness {shown}: {meaning}"


def build_form(user_id: uuid.UUID, today: date, phase: Optional[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"ctl": None, "atl": None, "tsb": None, "line": None, "phase": phase}
    try:
        from backend.services.training_load import current_load

        load = current_load(str(user_id), as_of=today)
        out["ctl"] = int(round(load["ctl"]))
        out["atl"] = int(round(load["atl"]))
        out["tsb"] = int(round(load["tsb"]))
        out["line"] = form_meaning(load["tsb"])
    except Exception:  # never block Home on the form card
        pass
    return out


def build_races_list(session: Session, user_id: uuid.UUID, today: date, *, limit: int = 3) -> list[dict[str, Any]]:
    """Upcoming races, always including the next A race."""
    rows = (
        session.query(Race)
        .filter(Race.user_id == user_id, Race.status != "done", Race.race_date >= today)
        .order_by(Race.race_date.asc())
        .all()
    )
    next_a = next((r for r in rows if (r.priority or "A").upper() == "A"), None)
    picked = rows[:limit]
    if next_a is not None and next_a not in picked:
        picked = rows[: limit - 1] + [next_a]
    return [
        {
            "id": str(r.id),
            "priority": (r.priority or "A").upper(),
            "name": r.name,
            "date_label": fmt_day_short(r.race_date),
            "days_to_race": (r.race_date - today).days,
        }
        for r in picked
    ]


def _stale_days(p: dict[str, Any], now: datetime) -> Optional[int]:
    h = _sync_freshness_hours(p.get("last_success_at"), now)
    return None if h is None else int(h // 24)


def build_chips(
    providers: dict[str, Any], alerts: list[dict[str, Any]], *, now: Optional[datetime] = None
) -> list[dict[str, Any]]:
    """One row of attention chips, each carrying its own action."""
    now = now or datetime.now(timezone.utc)
    chips: list[dict[str, Any]] = []
    for source in _source_registry.active_sync_keys():
        p = providers.get(source) or {}
        if not p.get("connected"):
            continue
        if p.get("last_error"):
            chips.append({"id": f"{source}_error", "label": f"{source.title()} sync failed",
                          "action": "Retry", "href": "/v2/settings#integrations"})
            continue
        days = _stale_days(p, now)
        if days is not None and days * 24 >= SYNC_STALE_HOURS:
            chips.append({"id": f"{source}_stale", "label": f"{source.title()} {days} days old",
                          "action": "Sync", "href": "/v2/settings#integrations", "sync": True})
    for a in alerts:
        rid = a.get("rule_id")
        if rid == "weekly_checkin":
            chips.append({"id": rid, "label": "Check-in due", "action": "Open", "href": a.get("href") or "/coach"})
        elif rid == "review_due":
            chips.append({"id": rid, "label": "Decision to review", "action": "Open", "href": a.get("href")})
        elif rid not in ("sync_stale", "sync_error"):
            chips.append({"id": rid or "alert", "label": (a.get("message") or "Needs attention")[:60],
                          "action": "Open", "href": a.get("href")})
    return chips


def _tomorrow_line(board_next: Optional[dict[str, Any]], board: dict[str, Any], today: date) -> str:
    iso = (today + timedelta(days=1)).isoformat()
    for day in board.get("days") or []:
        if day.get("date") == iso:
            items = day.get("items") or []
            if items:
                return items[0].get("name")
            return "Rest" if day.get("rest_placeholder") else "–"
    return "–"


def build_today_view(
    session: Session, user_id: uuid.UUID, today: date, hero: dict[str, Any], board: dict[str, Any]
) -> dict[str, Any]:
    """Today card: title, one summary line (20.0 km easy · 97 TSS), done state, tomorrow."""
    sess = hero.get("session") or {}
    state = hero.get("state")
    tomorrow = _tomorrow_line(None, board, today)
    if not sess:
        return {"state": state, "title": "Rest day" if state == "rest" else None,
                "summary": None, "done": False, "tomorrow": tomorrow}
    tiles = sess.get("tiles") or {}
    parts: list[str] = []
    effort = tiles.get("effort")
    if tiles.get("duration_min"):
        parts.append(__import__("backend.utils.duration", fromlist=["x"]).format_duration(tiles["duration_min"]) + (f" {effort.lower()}" if effort and effort != "—" else ""))
    if tiles.get("target_tss") is not None:
        parts.append(f"{int(round(float(tiles['target_tss'])))} TSS")
    done = sess.get("status") == "done"
    if done:
        w = (
            session.query(Workout)
            .filter(Workout.user_id == user_id, Workout.workout_date == today)
            .order_by(Workout.start_time.desc().nullslast())
            .first()
        )
        if w is not None:
            parts = []
            if w.distance_km:
                parts.append(f"{float(w.distance_km):.1f} km")
            if w.duration_seconds:
                parts.append(format_duration_hms(int(w.duration_seconds)) or "")
            if w.tss is not None:
                parts.append(f"{int(round(float(w.tss)))} TSS")
    blocks = [{"name": b.get("name"), "done": b.get("status") == "done"} for b in sess.get("support_blocks") or []]
    return {
        "state": state,
        "title": sess.get("name"),
        "summary": " · ".join(p for p in parts if p) or None,
        "done": done,
        "blocks": blocks,
        "tomorrow": tomorrow,
    }




# ---------------------------------------------------------------------------
# #2137 Home v4: one assembler that only selects, orders and maps the output of
# the functions that already own each number. No formula lives here.
# docs/revamp/home-v4-data.md is the section -> owner -> screen map.
# ---------------------------------------------------------------------------
import logging as _logging
import contextvars as _cv
import time as _time
from contextlib import contextmanager as _contextmanager

_v4_log = _logging.getLogger("perf_coach.home_v4")
# #2246: background warming sets this so per-section timing lines log at DEBUG, not INFO.
_v4_quiet: "_cv.ContextVar[bool]" = _cv.ContextVar("home_v4_quiet", default=False)
HOME_V4_SECTIONS = (
    "header", "chips", "kpis", "your_days", "next_race", "week_strip", "checkin",
    "signal", "load_balance", "load_balance_trend", "run_mix", "trends", "anchors", "results", "lower_cards", "errors",
)
HOME_V4_TREND_WEEKS = 8


@_contextmanager
def _timed(section: str, user_id: uuid.UUID):
    from backend.utils import query_log

    from backend import db as _db

    t0 = _time.perf_counter()
    q0 = query_log._query_count.get()
    p0 = _db.pool_stats() if section.startswith("total:") else None
    try:
        yield
    finally:
        q1 = query_log._query_count.get()
        queries = (q1 - q0) if (q0 is not None and q1 is not None) else -1  # -1: query log off
        extra = ""
        if p0 is not None:  # #2176: pool connect cost during the request (DB_POOL_TRACE=1)
            p1 = _db.pool_stats()
            extra = " connects=%d connect_ms=%.1f checkouts=%d" % (
                p1["connects"] - p0["connects"], p1["connect_ms"] - p0["connect_ms"],
                p1["checkouts"] - p0["checkouts"])
        _v4_log.log(_logging.DEBUG if _v4_quiet.get() else _logging.INFO,
                    "home_v4 section=%s user=%s ms=%.1f queries=%d%s", section, user_id,
                    (_time.perf_counter() - t0) * 1000, queries, extra)


_v4_errors: "_cv.ContextVar[Optional[list[str]]]" = _cv.ContextVar("home_v4_errors", default=None)


def _safe(section: str, user_id: uuid.UUID, fn, default):
    """A failing section degrades to ``default``; Home never 500s on one card.

    The section name is recorded so the payload can list it in ``errors``.
    """
    with _timed(section, user_id):
        try:
            return fn()
        except Exception:
            _v4_log.warning("home_v4 section=%s failed", section, exc_info=True)
            failed = _v4_errors.get()
            if failed is not None:
                failed.append(section)
            return default


def _v4_kpi_trends(user_id: uuid.UUID, today: date) -> dict[str, list[dict[str, Any]]]:
    """CTL/ATL/TSB per week from the snapshot series the Trends chart reads."""
    from backend.services.training_load import get_snapshot_series

    first = today - timedelta(days=7 * (HOME_V4_TREND_WEEKS - 1))
    rows = get_snapshot_series(str(user_id), first, today)
    by_date = {r["date"]: r for r in rows}
    out: dict[str, list[dict[str, Any]]] = {"ctl": [], "atl": [], "tsb": []}
    ws0 = normalize_week_start(first)
    for i in range(HOME_V4_TREND_WEEKS):
        week_end = min(ws0 + timedelta(days=7 * i + 6), today)
        r = by_date.get(week_end)
        if r is None:
            continue
        for k in out:
            out[k].append({"date": week_end.isoformat(), "value": r[k]})
    return out


def _v4_header(session: Session, uid: uuid.UUID, today: date, kpis: dict[str, Any]) -> dict[str, Any]:
    from backend.models import User

    u = session.get(User, uid)
    phase = None
    try:
        wl = revamp_week_load(uid, normalize_week_start(today), session=session, today=today)
        phase = _pf_phase_words(wl.get("phase"))
    except Exception:
        pass
    return {
        "display_name": display_name(getattr(u, "name", None)),
        "date_label": _pf_fmt_date(today),
        "line": " · ".join(x for x in (_pf_fmt_date(today), phase) if x),
        "phase": phase,
    }


def _v4_kpi_race(session: Session, user_id: uuid.UUID, today: date) -> Optional[dict[str, Any]]:
    pick = next((r for r in build_races_list(session, user_id, today) if r["priority"] in ("A", "B")), None)
    if pick is None:
        return None
    race = session.get(Race, uuid.UUID(pick["id"]))
    est = estimate_race_finish(user_id, race, today=today, db=session)
    from backend.services.race_hero import build_estimate_block

    return {
        **pick,
        "goal_sec": race.goal_time_seconds,
        "goal_label": format_race_time(race.goal_time_seconds),
        "estimate": build_estimate_block(est, float(race.distance_km) if race.distance_km else None),
    }


def _v4_counts_for(item: dict[str, Any]) -> Optional[str]:
    """The Log card's note (session-card.js noteHtml): which plan session this counts for."""
    name = item.get("plan_name")
    if not name:
        return None
    if item.get("state") == "instead_of":
        return f"instead of {name}"
    return f"counts for {name}" + (" (coach)" if item.get("plan_source") == "coach" else "")


def _v4_metrics_line(item: dict[str, Any]) -> Optional[str]:
    parts: list[str] = []
    if item.get("distance_km"):
        parts.append(f"{float(item['distance_km']):.1f} km")
    if item.get("duration_min"):
        parts.append(format_duration_min(int(item["duration_min"]) * 60) or "")
    return " · ".join(p for p in parts if p) or None


NIGHT_FROM_HOUR, NIGHT_BEFORE_HOUR = 19, 5  # a session starting in this window is a night session


def _v4_start(it: dict[str, Any]) -> dict[str, Any]:
    """Optional start time (#2167): Bangkok HH:MM label and night flag; all None when the item has no time."""
    raw = it.get("start_time")
    if not raw:
        return {"start_time": None, "start_label": None, "is_night": False}
    from backend.utils.time import to_bangkok

    try:
        dt = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)  # start_time is stored in UTC; SQLite drops the zone
        local = to_bangkok(dt)
    except (ValueError, TypeError):
        return {"start_time": None, "start_label": None, "is_night": False}
    return {"start_time": local.isoformat(), "start_label": local.strftime("%H:%M"),
            "is_night": local.hour >= NIGHT_FROM_HOUR or local.hour < NIGHT_BEFORE_HOUR}


def sort_day_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Time order: untimed race first, timed items by start, other untimed items last."""
    def key(i: dict[str, Any]):
        if i.get("start_time"):
            return (1, i["start_time"])
        return (0, "") if i.get("kind") == "race" else (2, "")
    return sorted(items, key=key)


def _v4_item(it: dict[str, Any]) -> dict[str, Any]:
    """A week_view card, with only the formatted lines added; every value is the card's."""
    return {
        **_v4_start(it),
        "id": it.get("id"), "workout_id": it.get("workout_id"), "planned_id": it.get("planned_id"),
        "date": it.get("date"), "kind": it.get("kind"), "name": it.get("name"),
        "state": it.get("state"), "status": it.get("status"),
        "run_subtype": it.get("run_subtype"), "type_label": it.get("type_label"),
        "session_effort": it.get("session_effort"),
        "tss": it.get("tss"), "tss_label": display_tss(it.get("tss")),
        "date_label": _v4_day_label(it["date"]) if it.get("date") else None,
        "metrics_line": _v4_metrics_line(it), "counts_for": _v4_counts_for(it),
        "plan_source": it.get("plan_source"), "race_id": it.get("race_id"),
        # #2185: race name/subtitle/result/suggested RPE are the Week card's, passed through
        "subtitle": it.get("subtitle"), "result_label": it.get("result_label"),
        "rpe_suggested": bool((it.get("review") or {}).get("rpe_suggested")),
        "suggested_rpe": (it.get("review") or {}).get("rpe") if (it.get("review") or {}).get("rpe_suggested") else None,
    }


def _v4_day_label(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%a')} {fmt_day_short(d)}"


def _v4_race_of(session: Session, uid: uuid.UUID, items: list[dict[str, Any]], today: date) -> Optional[dict[str, Any]]:
    from backend.services.race_day_tss import race_estimate
    from backend.services.race_hero import build_estimate_block

    out: dict[str, Any] = {"race": None}
    race_id = next((i["race_id"] for i in items if i.get("race_id")), None)
    race = session.get(Race, uuid.UUID(race_id)) if race_id else None
    if race is not None:
        est = estimate_race_finish(uid, race, today=today, db=session)
        dist = float(race.distance_km) if race.distance_km else None
        out["race"] = {
            "panel": race_plan_panel(session, uid, race, today),
            "estimate": build_estimate_block(est, dist),
            "tss": (race_estimate(session, race) or {}).get("tss"),
        }
        est_sec = est.get("est_sec") if est.get("available", True) else None
        tss = out["race"]["tss"]
        out["race"].update({
            "priority": race.priority,
            "line": " · ".join(p for p in (
                f"{dist:g} km" if dist else None,
                f"goal pace {out['race']['panel'].get('goal_pace_label')}" if out["race"]["panel"].get("goal_pace_label") else None,
            ) if p),
            "est_label": " · ".join(p for p in (
                f"est {format_race_time(est_sec)}" if est_sec else None, f"{tss} TSS" if tss is not None else None) if p) or None,
        })
    return out["race"]


NEXT_DAYS = 3  # Your days looks this many days past today (#2188)


def _v4_next_days(session: Session, uid: uuid.UUID, board: dict[str, Any], next_week: dict[str, Any], today: date) -> dict[str, Any]:
    """Planned / draft sessions for the next three days, from the two week_view boards already fetched.

    Tomorrow is simply the first day with items. Nothing is queried per day except the race estimate
    of a race card. With nothing planned, ``empty`` is set with the next planned day (if any)."""
    boards = (board, next_week)
    by_day: dict[str, list[dict[str, Any]]] = {}
    for b in boards:
        for d in b.get("days") or []:
            for it in d.get("items") or []:
                if it.get("status") == "planned" or it.get("kind") == "race" and it.get("status") != "done":
                    by_day.setdefault(d["date"], []).append(_v4_item(it))
        for dr in b.get("drafts") or []:
            by_day.setdefault(dr["date"], []).append(_v4_item({**dr, "state": "draft"}))
    for its in by_day.values():
        for it in its:
            if it.get("kind") != "race":
                it["state"] = "draft" if it.get("status") == "draft" else "kept"
    # #2389: Your days lists the same days as This week: through the end of the board's week.
    week_end = max([d["date"] for d in board.get("days") or []] or [""])
    first, last = (today + timedelta(days=1)).isoformat(), max((today + timedelta(days=NEXT_DAYS)).isoformat(), week_end)
    days = []
    for k in sorted(k for k in by_day if first <= k <= last):
        its = sort_day_items(by_day[k])
        days.append({"date": k, "label": _v4_day_label(k), "items": its, "race": _v4_race_of(session, uid, its, today)})
    later = sorted(k for k in by_day if k > last)
    out: dict[str, Any] = {
        "kind": "next_days", "days": days, "items": [i for d in days for i in d["items"]],
        "empty": not days, "until": later[0] if later else None,
        "until_label": _v4_day_label(later[0]) if later else None,
        "draft_week": (today + timedelta(days=1) - timedelta(days=(today + timedelta(days=1)).weekday())).isoformat(),
    }
    return out


def _v4_checkin_summary(daily_basics: Any) -> dict[str, Any]:
    """Logged yes/no, weight and feet for the today row, from the same daily_basics the card uses (#2198)."""
    d = daily_basics if isinstance(daily_basics, dict) else {}
    w, f = d.get("weight_kg"), d.get("feet")
    return {"logged": w is not None or f is not None, "weight_kg": w, "feet": f}


def _v4_your_days(
    session: Session, uid: uuid.UUID, board: dict[str, Any], queue: list[dict[str, Any]], today: date,
    next_week: dict[str, Any], *, freshness: Any = None, daily_basics: Any = None,
) -> dict[str, Any]:
    """Ordered day groups. ``board`` / ``next_week`` are the one week_view result per week."""
    iso = today.isoformat()
    days = board.get("days") or []
    done_days = [d for d in days if d["date"] < iso and any(i.get("status") == "done" for i in d.get("items") or [])]
    last = done_days[-1] if done_days else None
    # #2389: every done day of this week is listed, so Your days and This week hold the same sessions.
    done_groups = [(d, [_v4_item(i) for i in d.get("items") or [] if i.get("status") == "done"]) for d in done_days]
    shown = {i["id"] for _d, its in done_groups for i in its}
    # #2221: a session appears once. Today's done session lives under today; "still to review" is earlier days only.
    today_ids = {str(i.get("workout_id") or i.get("id")) for d in [next((d for d in days if d["date"] == iso), None)] if d
                 for i in d.get("items") or [] if i.get("status") == "done"}
    shown |= today_ids
    seen_q: set[str] = set()
    queue = [q for q in queue if q["id"] not in seen_q and not seen_q.add(q["id"])]
    review = [
        {**q, "metrics_line": _v4_metrics_line({"distance_km": q.get("km"),
                                                "duration_min": round(q["duration_seconds"] / 60) if q.get("duration_seconds") else None}),
         "tss_label": display_tss(q.get("tss"))}
        for q in queue if q["id"] not in shown and (q.get("date") or "") < iso
    ]
    review_by_day: dict[str, list[dict[str, Any]]] = {}
    for q in review:
        review_by_day.setdefault(q["date"], []).append(q)

    # Today / tomorrow may spill into next week's board (Sun -> Mon).
    def _day(d_iso: str) -> Optional[dict[str, Any]]:
        for b in (board, next_week):
            for d in b.get("days") or []:
                if d["date"] == d_iso:
                    return d
        return None

    today_day = _day(iso)
    hero = build_today_hero(session, uid, today, board=board)
    today_view = build_today_view(session, uid, today, hero, board)
    today_items = sort_day_items([_v4_item(i) for i in (today_day or {}).get("items") or []] + [
        _v4_item({**dr, "state": "draft"}) for b in (board, next_week) for dr in b.get("drafts") or []
        if dr.get("date") == iso and str(dr.get("id")) not in {str(x.get("id")) for x in (today_day or {}).get("items") or []}])
    upcoming = [
        _v4_item(it) for d in (next_week.get("days") or []) for it in d.get("items") or []
        if it.get("status") == "planned" and it.get("kind") != "race"
    ] + [_v4_item({**dr, "state": "draft"}) for dr in next_week.get("drafts") or []]
    for it in upcoming:
        it["state"] = "draft" if it.get("status") == "draft" else "kept"
    upcoming.sort(key=lambda i: i["date"] or "")

    groups: list[dict[str, Any]] = []
    for d, its in done_groups:
        groups.append({"kind": "last_done", "date": d["date"], "label": _v4_day_label(d["date"]), "items": its})
    groups.append({"kind": "to_review", "label": "Still to review", "items": review,
                   "days": [{"date": k, "label": _v4_day_label(k), "items": v} for k, v in review_by_day.items()]})
    groups.append({
        "kind": "today", "date": iso, "label": _v4_day_label(iso),
        "state": "rest" if hero.get("state") == "rest" else today_view.get("state"),
        "items": today_items, "view": today_view, "freshness": freshness, "checkin_summary": _v4_checkin_summary(daily_basics),
    })
    groups.append(_v4_next_days(session, uid, board, next_week, today))
    covered = (today + timedelta(days=NEXT_DAYS)).isoformat()
    groups.append({"kind": "next_week", "label": "Next week", "items": [i for i in upcoming if (i["date"] or "") > covered][:3]})
    return {"groups": groups}


def _v4_splits_even(splits: list[dict[str, Any]]) -> bool:
    """One pace all the way: every part is a full split and they all take the same time (#2389)."""
    return bool(splits) and len({x["split_sec"] for x in splits}) == 1 and all(abs(x["km"] - RACE_SPLIT_KM) < 1e-6 for x in splits)


def _v4_splits_line(splits: list[dict[str, Any]], pace_label: Optional[str]) -> Optional[str]:
    """6:24 /km · 32:00 every 5 km, only when the pace is even; otherwise None and the table shows."""
    if not _v4_splits_even(splits):
        return None
    km = f"{RACE_SPLIT_KM:g}"
    return (f"{pace_label} /km · " if pace_label else "") + f"{splits[0]['label']} every {km} km"


RACE_RING_DAYS = 28  # the countdown ring fills over the last four weeks


def _v4_ring_pct(days: Optional[int]) -> int:
    if days is None:
        return 0
    return int(round(100 * (1 - min(max(days, 0), RACE_RING_DAYS) / RACE_RING_DAYS)))


def _v4_distance_name(canon: Optional[float], label: Optional[str]) -> str:
    from backend.services.race_list import _FULL_KM, _HALF_KM

    if canon == _HALF_KM:
        return "Half marathon"
    if canon == _FULL_KM:
        return "Marathon"
    return f"{label} km" if label else "Race"


def _v4_gap_label(gap: Optional[int], pace: Optional[int]) -> Optional[str]:
    """3:20 · 9 s/km (the sign is carried by the wording on the page, as on Season)."""
    if gap is None:
        return None
    m, s = divmod(abs(int(gap)), 60)
    out = f"{m}:{s:02d}"
    return f"{out} · {abs(int(pace))} s/km" if pace is not None else out


def _v4_gap_bar(goal_sec: Optional[int], est_sec: Optional[int]) -> Optional[dict[str, Any]]:
    """Marker positions in % on the bar; the faster time sits left, with margin on both sides."""
    if not goal_sec or not est_sec:
        return None
    lo, hi = min(goal_sec, est_sec), max(goal_sec, est_sec)
    span = (hi - lo) or 1
    axis = span / 0.6

    def pos(v):
        return round(100 * (0.18 * axis + (v - lo)) / axis, 1)

    return {"goal_pct": pos(goal_sec), "est_pct": pos(est_sec), "from_pct": pos(lo), "to_pct": pos(hi)}


def _v4_race_checklist(race_name: str, sessions: list[dict[str, Any]], target_tss: Any, today: date) -> list[dict[str, Any]]:
    """Race-week lines from the plan: one per planned session, plus the week target. Selection only."""
    out: list[dict[str, Any]] = []
    for it in sessions:
        if not it.get("name") or not it.get("date"):
            continue
        d = date.fromisoformat(it["date"])
        out.append({"state": "done" if d < today else "todo", "text": f"{it['name']} {d.strftime('%a')} {d.day}"})
    if target_tss is not None:
        out.insert(0, {"state": "todo", "text": f"{race_name} week target {int(round(target_tss))} TSS (race not included)"})
    return out[:4]


def _v4_next_race(session: Session, uid: uuid.UUID, today: date, next_board: dict[str, Any]) -> dict[str, Any]:
    """Next A/B race card. Selects from the Season functions; no new model."""
    from backend.services.race_list import canonical_race_km, upcoming_row
    from backend.services.race_results import trend_baseline
    from backend.services.revamp_load_plan import week_target_and_phase

    listed = build_races_list(session, uid, today, limit=1000)
    pick = next((r for r in listed if r["priority"] in ("A", "B")), None)
    if pick is None:
        return {"available": False}
    race = session.get(Race, uuid.UUID(pick["id"]))
    row = upcoming_row(session, uid, race, today, None)
    panel = race_plan_panel(session, uid, race, today)
    est = row.get("estimate") or {}
    stored = row["distance_km"]
    canon = canonical_race_km(stored)

    prev = None
    base = trend_baseline(session, uid, today, canon, stored)
    if base is not None:
        last = base["race"]
        prev = {
            "id": str(last.id), "name": last.name, "date_label": fmt_day_short(last.race_date),
            "actual_sec": base["seconds"], "actual_label": format_race_time(base["seconds"]),
            "converted": base["converted"],
        }

    season_line = []
    for r in listed:
        season_line.append({**{k: r[k] for k in ("id", "priority", "name", "date_label", "days_to_race")},
                            "short_name": short_race_name(r["name"])})
        if r["priority"] == "A" or len(season_line) >= 4:
            break

    # Every race_week field (week_start, phase, target_tss, sessions) is sourced from the week
    # containing the race. The target is the same owner the Week header uses.
    race_ws = normalize_week_start(race.race_date)
    wk = week_target_and_phase(uid, race_ws, session=session, today=today)
    race_load = revamp_week_load(uid, race_ws, session=session, today=today)
    race_target = (race_load or {}).get("target_tss")
    if race_ws == normalize_week_start(today) + timedelta(days=7):
        race_board = next_board  # already built for next week; reuse
    else:
        race_board = week_board(uid, race_ws, session=session, today=today)
    sessions = [
        {"date": d["date"], "id": it.get("id"), "kind": it.get("kind"), "name": it.get("name"),
         "tss": it.get("estimated_tss") if it.get("tss") is None else it.get("tss")}
        for d in (race_board or {}).get("days") or [] for it in d.get("items") or []
    ]
    gap = row.get("goal_gap_sec")
    splits = [{**x, "label": format_race_time(x["split_sec"])} for x in panel["goal_splits"]]
    last_split = splits[-1] if splits and abs(splits[-1]["km"] - RACE_SPLIT_KM) > 1e-6 else None
    return {
        "available": True,
        "role_label": row.get("role_label"),
        "distance_name": _v4_distance_name(canon, row["distance_label"]),
        "ring_pct": _v4_ring_pct(row["days_to_race"]),
        "goal_gap_label": _v4_gap_label(gap, row.get("goal_gap_pace_seconds_per_km")),
        "gap_bar": _v4_gap_bar(row["goal_sec"], est.get("est_sec") if est.get("available") else None),
        "splits_note": ({"km": last_split["km"], "label": last_split["label"]} if last_split else None),
        "goal_splits_even": _v4_splits_even(splits),
        "goal_splits_line": _v4_splits_line(splits, panel["goal_pace_label"]),
        "id": row["id"], "name": row["name"], "race_date": row["race_date"],
        "workout_id": str(race.workout_id) if getattr(race, "workout_id", None) else None,
        "date_label": fmt_day_short(race.race_date),
        "date_long": f"{race.race_date.strftime('%a')} {fmt_day_short(race.race_date)}",
        "start_time": None,  # the Race row has no start-time column
        "distance_km": stored, "distance_label": row["distance_label"], "priority": row["priority"],
        "note": race.notes,
        "days_to_race": row["days_to_race"],
        "estimate": est,
        "estimate_label": format_race_time(est.get("est_sec")) if est.get("available") else None,
        "goal_sec": row["goal_sec"], "goal_label": format_race_time(row["goal_sec"]),
        "goal_gap_sec": gap,
        "goal_gap_pace_seconds_per_km": row.get("goal_gap_pace_seconds_per_km"),
        "status_chip": row.get("status_chip"),
        "goal_pace_label": panel["goal_pace_label"],
        "estimate_pace_label": format_pace_seconds_per_km(est.get("pace_seconds_per_km")) if est.get("available") else None,
        "goal_splits": splits,
        "same_distance_trend": {"last_race": prev, "current_estimate_sec": est.get("est_sec") if est.get("available") else None},
        "race_week": {"week_start": race_ws.isoformat(), "phase": (wk or {}).get("phase"),
                      "target_tss": race_target, "sessions": sessions},
        "checklist": _v4_race_checklist(race.name, sessions, race_target, today),
        "season_line": season_line,
        "season_today": fmt_day_short(today),
    }


def _v4_acwr_trend(uid: uuid.UUID, today: date, trend_fn) -> list[dict[str, Any]]:
    """8 weekly ACWR points: acwr.acwr_week_end_trend over one stored daily-load query."""
    from backend.services.training_load import daily_tss_series

    ws0 = normalize_week_start(today) - timedelta(days=7 * (HOME_V4_TREND_WEEKS - 1))
    ends = [min(ws0 + timedelta(days=7 * i + 6), today) for i in range(HOME_V4_TREND_WEEKS)]
    series = daily_tss_series(str(uid), ends[0] - timedelta(days=34), today)
    return trend_fn(series, ends)


def _v4_run_mix(session: Session, uid: uuid.UUID, board: dict[str, Any], today: date) -> dict[str, Any]:
    """Done runs in the last 14 days by the run_subtype week_view already assigns."""
    ws = normalize_week_start(today)
    prev = week_view(session, uid, ws - timedelta(days=7), today=today)
    first = today - timedelta(days=13)
    counts: dict[str, int] = {}
    days = list((board.get("view") or {}).get("days") or []) + list(prev.get("days") or [])
    for d in days:
        if not (first.isoformat() <= d["date"] <= today.isoformat()):
            continue
        for it in d.get("items") or []:
            if it.get("status") == "done" and it.get("kind") in ("run", "race") and it.get("run_subtype"):
                counts[it["run_subtype"]] = counts.get(it["run_subtype"], 0) + 1
    easy = counts.get("easy", 0)
    quality = counts.get("interval", 0) + counts.get("tempo", 0)
    return {"from": first.isoformat(), "to": today.isoformat(), "easy": easy, "quality": quality,
            "other": sum(counts.values()) - easy - quality, "by_subtype": counts}


HOME_V4_FAST = ("header", "chips", "kpis", "your_days", "next_race", "week_strip", "checkin", "errors")
HOME_V4_SLOW = (
    "signal", "load_balance", "load_balance_trend", "run_mix", "trends", "anchors", "results", "lower_cards", "errors",
)
HOME_V4_PARTS = {"all": HOME_V4_SECTIONS, "fast": HOME_V4_FAST, "slow": HOME_V4_SLOW}
HOME_V4_POOL = 10  # #2170: worker threads, one DB session each


def cached_home_v4(user_id: uuid.UUID, today: date, part: str = "all", *, session: Optional[Session] = None):
    """``(payload, age_seconds)`` for one Home part. The web route and the phone bundle both call this.

    A passed SQLite session (tests) computes on that session. Otherwise the compute opens its own
    session, which is what ``/api/home/revamp`` does, so a background refresh never uses a closed one.
    """
    from fastapi.encoders import jsonable_encoder

    from backend.services import home_cache

    if part not in HOME_V4_PARTS:
        raise ValueError(f"unknown Home part: {part}")

    def _compute():
        if session is not None and session.get_bind().dialect.name == "sqlite":
            return jsonable_encoder(build_home_v4(session, user_id, today, part))
        from backend.db import engine
        from sqlalchemy.orm import Session as _Session

        with _Session(engine) as db:
            return jsonable_encoder(build_home_v4(db, user_id, today, part))

    key = home_cache.PART_KEYS.get(part, home_cache.SNAPSHOT_KEY)
    day = today.isoformat()
    if session is not None and session.get_bind().dialect.name == "sqlite":
        return home_cache.get_or_compute(user_id, f"{key}|{day}|{id(session.get_bind())}", _compute), 0.0
    return home_cache.get_swr(user_id, day, _compute, key=key)


def merge_home_parts(*parts: dict[str, Any]) -> dict[str, Any]:
    """Fast + slow -> the one-part payload (same keys, same order, ``errors`` unioned)."""
    merged: dict[str, Any] = {}
    errors: list[str] = []
    for p in parts:
        merged.update({k: v for k, v in p.items() if k != "errors"})
        errors.extend(p.get("errors") or [])
    merged["errors"] = sorted(set(errors))
    return {k: merged[k] for k in HOME_V4_SECTIONS if k in merged}


def build_home_v4(
    session: Session, user_id: uuid.UUID, today: date, part: str = "all", parallel: Optional[bool] = None,
) -> dict[str, Any]:
    """Home v4 sections for ``part`` (``all`` | ``fast`` | ``slow``); keys follow ``HOME_V4_SECTIONS``.

    #2170: independent sections run on a thread pool, one session (and memo scope) per task;
    sections that share memoised work stay in one task.
    """
    if part not in HOME_V4_PARTS:
        raise ValueError(f"unknown Home part: {part}")
    if parallel is None:
        # SQLite (tests, local) cannot share uncommitted / in-memory data across connections.
        parallel = session.get_bind().dialect.name != "sqlite"
    failed: list[str] = []
    token = _v4_errors.set(failed)
    try:
        from backend.services.training_load import tss_window_scope

        # #2177: one daily-TSS query serves kpis / trends / load / acwr trend (was six).
        with _timed("total:" + part, user_id), tss_window_scope(
            user_id, today - timedelta(days=420), today,
        ):  # #2169: whole-request ms + queries
            out = _build_home_v4(session, user_id, today, part, parallel)
    finally:
        _v4_errors.reset(token)
    return out


def _run_tasks(session: Session, tasks: list, parallel: bool) -> dict[str, Any]:
    """Run ``(name, fn)`` tasks listed in dependency order; ``fn(session, dep)`` returns a dict of sections.

    ``dep(name)`` waits for an earlier task and returns a private copy of its result. Serial mode runs
    them in order on ``session`` (one memo scope) and is the reference the parallel run must equal.
    """
    import contextvars
    import copy
    from concurrent.futures import ThreadPoolExecutor

    from backend.services.request_memo import memo_scope

    if not parallel:
        done: dict[str, dict[str, Any]] = {}
        with memo_scope(session):
            for name, fn in tasks:
                done[name] = fn(session, lambda n: copy.deepcopy(done[n]))
        return {k: v for r in done.values() for k, v in r.items()}

    bind = session.get_bind()
    futures: dict[str, Any] = {}

    def dep(n: str) -> dict[str, Any]:
        return copy.deepcopy(futures[n].result())

    def run(fn):
        with Session(bind) as s, memo_scope(s):
            return fn(s, dep)

    with ThreadPoolExecutor(max_workers=HOME_V4_POOL, thread_name_prefix="home-v4") as pool:
        for name, fn in tasks:  # FIFO: a task's deps are always submitted before it, so waiting cannot deadlock
            futures[name] = pool.submit(contextvars.copy_context().run, run, fn)
        return {k: v for f in futures.values() for k, v in f.result().items()}


def _build_home_v4(session: Session, user_id: uuid.UUID, today: date, part: str = "all", parallel: bool = False) -> dict[str, Any]:
    from backend.services.home_kpi_lines import kpi_lines, week_strip_payload
    from backend.routers.performance_axes import get_weekly_check_in  # noqa: F401  (owner reference)
    from backend.services import axis_strength, radar_payload, session_axis_signal as sas
    from backend.services.acwr import acwr_week_end_trend, compute_acwr
    from backend.services.radar_cache import get_radar_payload
    from backend.services.body_log_store import _weight_rows, body_log_day_payload
    from backend.services.body_log_weight_card import weight_card_payload
    from backend.services.long_run_ladder import long_run_ladder_payload
    from backend.services.race_list import build_race_list
    from backend.services.review_queue import review_queue
    from backend.services.revamp_trends import trends_payload
    from backend.services.training_load import daily_tss_series
    from backend.services.weekly_checkin import checkin_payload, get_or_create_checkin

    ws = normalize_week_start(today)
    uid = user_id
    want_fast = part in ("all", "fast")
    want_slow = part in ("all", "slow")

    # Each task owns one session; sections that share memoised work live in the same task.
    def t_board(s, dep):
        return {"board": week_board(uid, ws, session=s, today=today), "week_target": _week_target(s)}

    def t_next_board(s, dep):
        return {"next_board": _safe("next_week", uid, lambda: week_board(uid, ws + timedelta(days=7), session=s, today=today), {})}

    def t_chips(s, dep):
        queue = _safe("review_queue", uid, lambda: review_queue(s, uid, today), [])
        providers = _safe("providers", uid, lambda: build_providers(s, uid), {})

        def _alerts():
            decisions = (
                s.query(Decision).filter(Decision.user_id == uid)
                .order_by(Decision.decided_on.desc(), Decision.created_at.desc()).all()
            )
            return build_alerts(
                provider_rows=providers,
                review_due=newest_due(decisions, today),
                checkin=checkin_state(decisions, today),
                ceiling_hit=week_planned_over_ceiling(s, uid, today),
            )

        alerts = _safe("alerts", uid, _alerts, [])
        chips = _safe("chips", uid, lambda: {
            "chips": build_chips(providers, alerts),
            "alerts": alerts,
            "sync": {n: dot_state(providers.get(n) or {}) for n in _source_registry.active_sync_keys()},
            "sync_words": {n: sync_word_label(sync_word_state(providers.get(n) or {})) for n in _source_registry.active_sync_keys()},
            "review_count": len(queue),
        }, {"chips": [], "alerts": [], "sync": {}, "review_count": 0})
        return {"queue": queue, "chips": chips}

    def t_kpis(s, dep):
        board = dep("board")["board"]
        res: dict[str, Any] = {}

        def _kpis():
            form = build_form(uid, today, None)
            trend = _v4_kpi_trends(uid, today)
            wk = board.get("view") or {}
            wt = dep("board").get("week_target")
            weight_rows = _weight_rows(s, uid, today - timedelta(days=120), today)
            return {
                "fitness": {"value": form["ctl"], "trend": trend["ctl"]},
                "fatigue": {"value": form["atl"], "trend": trend["atl"]},
                "freshness": {"value": form["tsb"], "line": form["line"], "trend": trend["tsb"]},
                "week": {
                    "week_start": ws.isoformat(),
                    "totals": {**(wk.get("totals") or {}), "target_tss": wt if wt is not None else (wk.get("totals") or {}).get("target_tss"),
                               "done_tss": (wk.get("totals") or {}).get("done_tss") or 0},
                    "race_items": wk.get("race_items"),
                    "race_planned_tss": wk.get("race_planned_tss"),
                },
                "race": _v4_kpi_race(s, uid, today),
                "weight": weight_card_payload(s, uid, weight_rows=weight_rows, today=today),
            }

        res["kpis"] = _safe("kpis", uid, _kpis, {})
        res["header"] = _safe("header", uid, lambda: _v4_header(s, uid, today, res["kpis"]), {})
        if res["kpis"]:
            res["kpis"]["lines"] = _safe("kpi_lines", uid, lambda: kpi_lines(res["kpis"]), {})
        return res

    def t_next_race(s, dep):
        nb = dep("next_board")["next_board"]
        return {"next_race": _safe("next_race", uid, lambda: _v4_next_race(s, uid, today, nb), {"available": False})}

    def _week_target(s):
        """Same owner as the Week board header: revamp_week_load (its target_tss, race excluded)."""
        try:
            wl = revamp_week_load(uid, ws, session=s, today=today)
        except Exception:  # fail soft: callers fall back to board view totals
            return None
        return (wl or {}).get("target_tss")

    def t_week_strip(s, dep):
        board = dep("board")["board"]
        def _strip():
            from backend.services.weekly_targets import weekly_targets_status

            strip = dict(week_strip_payload(board, today, dep("board").get("week_target")))
            strip["weekly_targets"] = _safe("weekly_targets", uid, lambda: weekly_targets_status(s, uid, ws), None)
            if strip["weekly_targets"]:  # base weeks only (#2295)
                from backend.services.aerobic_efficiency import aerobic_tile

                strip["aerobic_tile"] = _safe("aerobic_tile", uid, lambda: aerobic_tile(s, uid, ws), None)
            from backend.services.weight_guard import weight_guard_card  # V-4: None when off / no weigh-ins

            strip["weight_guard"] = _safe("weight_guard", uid, lambda: weight_guard_card(s, uid, today), None)
            return strip

        return {"week_strip": _safe("week_strip", uid, _strip, {"sessions": [], "days": []})}

    def t_checkin(s, dep):
        def _checkin():
            row, meta = get_or_create_checkin(s, uid, today)
            s.commit()
            daily = body_log_day_payload(s, uid, today)
            weekly = checkin_payload(s, row, meta, today)
            from backend.services.body_log_store import _weight_rows as _wr
            from backend.services.home_kpi_lines import checkin_card_payload
            return {
                "daily_basics": daily,
                "weekly": weekly,
                "card": checkin_card_payload(daily, _wr(s, uid, today - timedelta(days=30), today), meta, today),
            }

        return {"checkin": _safe("checkin", uid, _checkin, {})}

    def t_your_days(s, dep):
        board, nb = dep("board")["board"], dep("next_board")["next_board"]
        queue = dep("chips")["queue"]
        freshness = (dep("kpis")["kpis"] or {}).get("freshness")
        daily = (dep("checkin")["checkin"] or {}).get("daily_basics")
        return {"your_days": _safe("your_days", uid, lambda: _v4_your_days(
            s, uid, board, queue, today, nb, freshness=freshness, daily_basics=daily,
        ), {"groups": []})}

    def t_signal(s, dep):
        def _signal():
            radar = get_radar_payload(s, uid, today)  # the precomputed v2 radar when warm
            latest = (
                s.query(Workout)
                .filter(Workout.user_id == uid, Workout.workout_date >= ws, Workout.workout_date <= today)
                .order_by(Workout.workout_date.desc(), Workout.start_time.desc().nullslast())
                .first()
            )
            rows = sas.session_axis_signal(s, latest, today) if latest is not None else []
            return {
                "radar": radar,
                "focus": build_focus_teaser(s, uid, today, radar),
                "moved": sas.axis_signal_summary(rows),
                "axes": rows,
            }

        return {"signal": _safe("signal", uid, _signal, {})}

    def t_load(s, dep):
        return {
            "load_balance": _safe(
                "load_balance", uid,
                lambda: compute_acwr([v for _, v in daily_tss_series(str(uid), today - timedelta(days=27), today)]), {},
            ),
            "load_balance_trend": _safe("load_balance_trend", uid, lambda: _v4_acwr_trend(uid, today, acwr_week_end_trend), []),
        }

    def t_run_mix(s, dep):
        board = dep("board")["board"]
        return {"run_mix": _safe("run_mix", uid, lambda: _v4_run_mix(s, uid, board, today), {})}

    def t_trends(s, dep):
        return {"trends": _safe("trends", uid, lambda: {
            "range": trends_payload(s, uid, range_key="8w", today=today),
            "long_run_ladder": long_run_ladder_payload(s, uid, today=today),
        }, {})}

    def t_anchors(s, dep):
        return {"anchors": _safe("anchors", uid, lambda: axis_strength.get_anchors_view(s, uid, today), {})}

    def t_results(s, dep):
        return {"results": _safe("results", uid, lambda: build_race_list(s, uid, today, completed_only=True)["completed"], [])}

    def t_lower(s, dep):
        def _lower_cards():
            from backend.services import axis_snapshot, home_kpi_lines as hk, race_warning_actions
            from backend.services.radar_payload import PERFORMANCE_AXES

            sig = dep("signal")["signal"] or {}
            row = axis_snapshot.snapshot_row_on_or_before(s, uid, today - timedelta(days=7))
            past = {n: (getattr(row, n, None) if row is not None else None) for n in PERFORMANCE_AXES}
            nr = dep("next_race")["next_race"] or {}
            tr = dep("trends")["trends"] or {}
            totals = (dep("board")["board"].get("view") or {}).get("totals")
            return {
                "signal": hk.signal_card(sig.get("radar") or {}, sig.get("focus") or {}, sig.get("axes") or [], past),
                "load": hk.load_card(dep("load")["load_balance"] or {}, dep("load")["load_balance_trend"] or [],
                                     dep("run_mix")["run_mix"] or {}, nr.get("name"),
                                     _safe("ready_block", uid, lambda: race_warning_actions.home_ready_block(s, uid, today), None)),
                "trend": hk.trend_card((tr.get("range") or {}).get("weekly_load"), tr.get("long_run_ladder"), totals),
                "anchors": hk.anchors_card(dep("anchors")["anchors"] or {}, today),
                "results": hk.results_card(dep("results")["results"] or [], nr),
            }

        return {"lower_cards": _safe("lower_cards", uid, _lower_cards, {})}

    tasks: list = [("board", t_board), ("next_board", t_next_board)]
    if want_fast:
        tasks += [("chips", t_chips), ("checkin", t_checkin), ("kpis", t_kpis), ("next_race", t_next_race),
                  ("week_strip", t_week_strip), ("your_days", t_your_days)]
    if want_slow:
        if not want_fast:
            tasks += [("next_race", t_next_race)]  # lower cards name the next race
        tasks += [("signal", t_signal), ("load", t_load), ("run_mix", t_run_mix), ("trends", t_trends),
                  ("anchors", t_anchors), ("results", t_results), ("lower", t_lower)]
    # Dependency order: heavy independent tasks first so the pool starts them before cheap dependants.
    out = _run_tasks(session, tasks, parallel)
    out["errors"] = sorted(set(_v4_errors.get() or []))
    return {k: out[k] for k in HOME_V4_PARTS[part]}


# ── What now (#2239) ─────────────────────────────────────────────────────────
# One rule function. The phone bundle carries its output plus WHAT_NOW_RULES so the phone can
# re-run only the clock part offline (drop Check in after the cutoff); it holds no other rule.

WHAT_NOW_RULES = {"race_window_days": 2, "race_priorities": ["A", "B"], "checkin_before_hour": 11,
                  "timezone": "Asia/Bangkok"}
_GYM_TYPES = ("strength", "plyo", "mobility")


def what_now_rule(*, today: date, hour: int, race: Optional[dict[str, Any]], gym_today: Optional[dict[str, Any]],
                  review: list[dict[str, Any]], checked_in: bool, next_session: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Pure rule: primary action plus up to two ``then`` items, in the order of the board 17a rules."""
    cands: list[dict[str, Any]] = []
    if race is not None:
        cands.append({"action": "race_morning", "label": "Race morning", "race": race})
    if gym_today is not None:
        cands.append({"action": "start", "label": "Start", "item": gym_today})
    if review:
        newest = max(review, key=lambda q: q.get("date") or "")  # yesterday's run before older leftovers
        cands.append({"action": "review", "label": "Review", "item": newest, "count": len(review)})
    if not checked_in and hour < WHAT_NOW_RULES["checkin_before_hour"]:
        cands.append({"action": "check_in", "label": "Check in"})
    if next_session is not None:
        cands.append({"action": "next_session", "label": "Next session", "item": next_session})
    if not cands:
        cands.append({"action": "rest", "label": "Rest", "message": "Nothing planned. Rest today."})
    return {"primary": cands[0], "then": cands[1:3], "rules": WHAT_NOW_RULES, "date": today.isoformat(),
            "inputs": {"checked_in": checked_in, "has_check_in_candidate": not checked_in}}


def build_what_now(
    session: Session, uid: uuid.UUID, today: date, *, now: Optional[datetime] = None,
    review: Optional[list[dict[str, Any]]] = None, checked_in: bool = False,
    next_session: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    from backend.utils.time import now_bangkok, to_bangkok

    local = to_bangkok(now) if now is not None and now.tzinfo else (now or now_bangkok())
    lo = today
    hi = today + timedelta(days=WHAT_NOW_RULES["race_window_days"])
    r = (session.query(Race).filter(
        Race.user_id == uid, Race.priority.in_(WHAT_NOW_RULES["race_priorities"]), Race.status == "planned",
        Race.workout_id.is_(None), Race.race_date >= lo, Race.race_date <= hi,
    ).order_by(Race.race_date).first())
    race = None
    if r is not None:
        race = {"id": str(r.id), "name": r.name, "race_date": r.race_date.isoformat(), "priority": r.priority,
                "days_to_race": (r.race_date - today).days}
    g = (session.query(PlannedSession).filter(
        PlannedSession.user_id == uid, PlannedSession.planned_date == today, PlannedSession.status == "planned",
        PlannedSession.matched_workout_id.is_(None), PlannedSession.session_type.in_(_GYM_TYPES),
    ).order_by(PlannedSession.created_at).first())
    gym = {"id": str(g.id), "name": g.name, "session_type": g.session_type, "date": today.isoformat()} if g else None
    out = what_now_rule(today=today, hour=local.hour, race=race, gym_today=gym, review=review or [],
                        checked_in=checked_in, next_session=next_session)
    out["inputs"].update(race=race, gym_today=gym, review=[max(review, key=lambda q: q.get("date") or "")] if review else [], review_count=len(review or []),
                         next_session=next_session)
    return out
