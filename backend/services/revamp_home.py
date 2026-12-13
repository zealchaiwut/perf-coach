"""Revamp Home — today hero, race-week plan panel, alert strip (P5-1)."""
from __future__ import annotations

import re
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
from backend.services.sync_provider_status import build_providers, dot_state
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
    for source in ("strava", "stryd"):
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


def sync_alert_boundary(provider_rows: dict[str, Any], *, now: datetime) -> Optional[dict[str, Any]]:
    """Same as sync_alert but treats exactly 48h as fresh (strict boundary for tests)."""
    for source in ("strava", "stryd"):
        p = provider_rows.get(source) or {}
        if not p.get("connected"):
            continue
        if p.get("last_error"):
            return sync_alert(provider_rows, now=now)
        age_h = _sync_freshness_hours(p.get("last_success_at"), now)
        if age_h is None or age_h > SYNC_STALE_HOURS:
            return sync_alert(provider_rows, now=now)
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
        ex_row = session.get(PlannedSession, uuid.UUID(ex_id)) if ex_id else None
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


def format_duration_hms(seconds: Optional[int]) -> Optional[str]:
    if seconds is None or seconds <= 0:
        return None
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def format_race_time(seconds: Optional[int]) -> Optional[str]:
    return format_duration_hms(seconds)


def _relative_workout_date(workout_date: date, today: date) -> str:
    delta = (today - workout_date).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Yesterday"
    if delta < 7:
        return f"{delta} days ago"
    return workout_date.isoformat()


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


def build_this_week(
    session: Session,
    user_id: uuid.UUID,
    today: date,
    board: dict[str, Any],
    *,
    hero: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    ws = normalize_week_start(today)
    wl = revamp_week_load(user_id, ws, session=session, today=today)
    rollup = week_view(session, user_id, ws, today=today)
    we = ws + timedelta(days=6)
    races = _races_in_week(session, user_id, ws, we)
    days_out: list[dict[str, Any]] = []
    for day in board.get("days") or []:
        iso = day["date"]
        d = date.fromisoformat(iso)
        race = races.get(iso)
        items_out: list[dict[str, Any]] = []
        if race is not None and not day.get("items"):
            items_out.append(
                {
                    "name": race.name,
                    "kind": "race",
                    "status": "planned",
                    "plan_source": "coach",
                    "estimated_tss": None,
                    "race_priority": (race.priority or "A").upper(),
                }
            )
        elif day.get("rest_placeholder") and not day.get("items"):
            items_out.append({"name": "Rest", "kind": "rest", "status": "planned", "plan_source": None, "estimated_tss": None})
        else:
            for it in day.get("items") or []:
                items_out.append(
                    {
                        "name": it.get("name"),
                        "kind": it.get("kind"),
                        "status": it.get("status"),
                        "plan_source": it.get("plan_source"),
                        "estimated_tss": it.get("estimated_tss"),
                        "notes": it.get("notes"),
                    }
                )
                if race is not None and (it.get("kind") or "") == "race":
                    items_out[-1]["race_priority"] = (race.priority or "A").upper()
        if race is not None and items_out and "race_priority" not in items_out[0]:
            for row in items_out:
                if (row.get("kind") or "") == "race" or race.name in (row.get("name") or ""):
                    row["race_priority"] = (race.priority or "A").upper()
        if not items_out and d == today and hero:
            st = hero.get("state")
            if st == "rest":
                items_out.append(
                    {"name": "Rest", "kind": "rest", "status": "planned", "plan_source": None, "estimated_tss": None}
                )
            elif hero.get("session"):
                s = hero["session"]
                items_out.append(
                    {
                        "name": s.get("name") or "Today",
                        "kind": s.get("kind") or "run",
                        "status": s.get("status") or "planned",
                        "plan_source": s.get("plan_source"),
                        "estimated_tss": (s.get("tiles") or {}).get("target_tss"),
                        "notes": s.get("notes"),
                    }
                )
        days_out.append(
            {
                "date": iso,
                "weekday": (day.get("label") or d.strftime("%a"))[:3].upper(),
                "day_of_month": d.day,
                "is_today": d == today,
                "is_race_day": race is not None,
                "items": items_out,
            }
        )
    load_bar = None
    subtitle = None
    view = board.get("view") or {}
    totals = view.get("totals") or {}
    if wl and totals:
        # #2051: one number everywhere — done TSS / target from week_view.
        wl = dict(wl)
        wl["logged_tss"] = totals.get("done_tss")
        wl["planned_tss"] = totals.get("planned_tss")
        if totals.get("target_tss") is not None:
            wl["target_tss"] = totals["target_tss"]
    if wl:
        target = float(wl.get("target_tss") or 0)
        logged = float(wl.get("logged_tss") or 0)
        planned = float(wl.get("planned_tss") or 0)
        base = target if target > 0 else 1.0
        logged_pct = round(100 * logged / base, 1)
        planned_pct = round(100 * planned / base, 1)
        remaining_pct = round(max(0.0, 100.0 - logged_pct - planned_pct), 1)
        load_bar = {
            "logged_pct": logged_pct,
            "planned_pct": planned_pct,
            "remaining_pct": remaining_pct,
            "target_tss": wl.get("target_tss"),
            "logged_tss": wl.get("logged_tss"),
            "planned_tss": wl.get("planned_tss"),
            "tss_label": f"{logged + planned:.0f} / {target:.0f}",
        }
        phase = (wl.get("phase") or "build").replace("_", " ")
        subtitle = f"{phase.title()} · {logged + planned:.0f} / {target:.0f} TSS"
    return {
        "week_start": ws.isoformat(),
        "subtitle": subtitle,
        "load_bar": load_bar,
        "rollup_partial": bool(rollup.get("partial")),
        "week_end": we.isoformat(),
        "totals": totals or None,
        "day_states": {d["date"]: d["state"] for d in view.get("days") or []},
        "next": view.get("next"),
        "days": days_out,
        "plan_href": "/v2/training/plan",
    }


def build_recent_sessions(session: Session, user_id: uuid.UUID, today: date, *, limit: int = 3) -> list[dict[str, Any]]:
    from backend.services.plan_match_payload import plan_match_map
    from backend.services.session_tss import session_tss
    from backend.services.plan_match_payload import session_kind_for_workout, who_label

    prefs = session.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    rows = (
        session.query(Workout)
        .filter(Workout.user_id == user_id)
        .order_by(Workout.workout_date.desc(), Workout.created_at.desc())
        .limit(limit)
        .all()
    )
    match_map = plan_match_map(session, [w.id for w in rows])
    out: list[dict[str, Any]] = []
    for w in rows:
        kind = session_kind_for_workout(w)
        match = match_map.get(str(w.id))
        source = (match or {}).get("source") or "unplanned"
        tss = session_tss(w, prefs=prefs, session=session).get("tss")
        out.append(
            {
                "id": str(w.id),
                "name": w.name or "Session",
                "kind": kind,
                "who": who_label(kind=kind, source=source, status="done"),
                "relative_date": _relative_workout_date(w.workout_date, today),
                "distance_km": float(w.distance_km) if w.distance_km is not None else None,
                "duration_min": round(w.duration_seconds / 60, 1) if w.duration_seconds else None,
                "tss": round(float(tss), 1) if tss is not None else None,
                "log_href": f"/v2/training/log?session={w.id}",
            }
        )
    return out


def build_focus_teaser(session: Session, user_id: uuid.UUID, today: date) -> dict[str, Any]:
    from backend.services import focus_ranking as fr
    from backend.services.radar_payload import build_radar

    race = next_a_race(session, user_id, today)
    km = float(race.distance_km) if race is not None and race.distance_km else None
    axes = build_radar(session, user_id, today)["axes"]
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


def build_next_race_card(session: Session, user_id: uuid.UUID, today: date) -> dict[str, Any]:
    from backend.services.race_hero import build_hero

    hero = build_hero(session, user_id, today)
    race = hero.get("race")
    if race is None:
        return {"available": False}
    est = hero.get("estimate") or {}
    goal = hero.get("goal") or {}
    range_label = None
    if est.get("available") and est.get("range_low_sec") is not None and est.get("range_high_sec") is not None:

        def _short(sec: int) -> str:
            h, rem = divmod(int(sec), 3600)
            m, s = divmod(rem, 60)
            if h:
                return f"{h}:{m:02d}"
            return f"{m:02d}:{s:02d}"

        range_label = f"{_short(est['range_low_sec'])}–{_short(est['range_high_sec'])}"
    return {
        "available": True,
        "race": race,
        "goal_time_label": format_race_time(goal.get("time_sec")),
        "estimate_time_label": format_race_time(est.get("est_sec")) if est.get("available") else None,
        "range_label": range_label,
        "days_to_race": race.get("days_to_race"),
        "href": "/v2/performance",
    }


def build_coach_card(session: Session, user_id: uuid.UUID, today: date) -> dict[str, Any]:
    block = fetch_coach_block(session, user_id, today)
    return {
        "checkin": block.get("checkin"),
        "review_due": block.get("review_due"),
        "consult_endpoint": "/api/coach/consult",
        "paste_link": block.get("paste_link"),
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


def home_payload(session: Session, user_id: uuid.UUID, *, today: Optional[date] = None) -> dict[str, Any]:
    from backend.services.request_memo import memo_scope

    with memo_scope(session):
        return _home_payload(session, user_id, today=today)


def _home_payload(session: Session, user_id: uuid.UUID, *, today: Optional[date] = None) -> dict[str, Any]:
    today = today or today_bangkok()
    board = week_board(user_id, normalize_week_start(today), session=session, today=today)
    hero = build_today_hero(session, user_id, today, board=board)
    race = next_a_race(session, user_id, today)
    show_race_plan = False
    race_plan = None
    if race is not None:
        days = (race.race_date - today).days
        if 0 <= days <= 7:
            show_race_plan = True
            race_plan = race_plan_panel(session, user_id, race, today)

    providers = build_providers(session, user_id)
    decisions = (
        session.query(Decision)
        .filter(Decision.user_id == user_id)
        .order_by(Decision.decided_on.desc(), Decision.created_at.desc())
        .all()
    )
    due = newest_due(decisions, today)
    checkin = checkin_state(decisions, today)
    ceiling_hit = week_planned_over_ceiling(session, user_id, today)
    alerts = build_alerts(
        provider_rows=providers,
        review_due=due,
        checkin=checkin,
        ceiling_hit=ceiling_hit,
    )

    from backend.models import User
    from backend.services.body_log_store import body_log_day_payload, _weight_rows
    from backend.services.body_log_weight_card import weight_card_payload

    user_row = session.get(User, user_id)
    name = (user_row.name if user_row else None) or None

    from backend.services.long_run_ladder import long_run_ladder_payload

    ladder = long_run_ladder_payload(session, user_id, today=today)
    fetch_from = today - timedelta(days=120)
    wrows = _weight_rows(session, user_id, fetch_from, today)
    next_race = build_next_race_card(session, user_id, today)
    header_race_pill = None
    if next_race.get("available") and next_race.get("race"):
        nr = next_race["race"]
        dtr = nr.get("days_to_race")
        if dtr is not None:
            unit = "day" if dtr == 1 else "days"
            header_race_pill = f"{nr.get('name', 'Race')} · {dtr} {unit}"

    result = {
        "as_of": today.isoformat(),
        "greeting_name": name,
        "header_race_pill": header_race_pill,
        "long_run_ladder": ladder,
        "hero": hero,
        "show_race_plan": show_race_plan,
        "race_plan": race_plan,
        "alerts": alerts,
        "sync_summary": {
            "strava": dot_state(providers.get("strava") or {}),
            "stryd": dot_state(providers.get("stryd") or {}),
        },
        "race_week": show_race_plan,
        "this_week": build_this_week(session, user_id, today, board, hero=hero),
        "next_race": next_race,
        "focus": build_focus_teaser(session, user_id, today),
        "recent_sessions": build_recent_sessions(session, user_id, today),
        "coach": build_coach_card(session, user_id, today),
        "daily_basics": body_log_day_payload(session, user_id, today),
        "weight_card": weight_card_payload(session, user_id, weight_rows=wrows, today=today),
    }
    result.update(build_home_v3(session, user_id, today, result))
    return result

# ---------------------------------------------------------------------------
# #2064 Home v3: one payload for every card (display names, chips, form, races)
# ---------------------------------------------------------------------------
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
    for source in ("strava", "stryd"):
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
        parts.append(f"{tiles['duration_min']} min" + (f" {effort.lower()}" if effort and effort != "—" else ""))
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


def build_home_v3(
    session: Session, user_id: uuid.UUID, today: date, payload: dict[str, Any], *, now: Optional[datetime] = None
) -> dict[str, Any]:
    """Extra keys the v3 Home needs; merged into the home_payload response."""
    board = week_board(user_id, normalize_week_start(today), session=session, today=today)
    phase = None
    try:
        wl = revamp_week_load(user_id, normalize_week_start(today), session=session, today=today)
        phase = (wl.get("phase") or "").replace("_", " ").title() or None
    except Exception:
        pass
    providers = build_providers(session, user_id)
    ws = normalize_week_start(today)
    return {
        "display_name": display_name(payload.get("greeting_name")),
        "date_label": f"{today.strftime('%A')} {fmt_day_short(today)}",
        "chips": build_chips(providers, payload.get("alerts") or [], now=now),
        "today_view": build_today_view(session, user_id, today, payload.get("hero") or {}, board),
        "week_label": f"{fmt_day_short(ws)} – {fmt_day_short(ws + timedelta(days=6))}",
        "form": build_form(user_id, today, phase),
        "races": build_races_list(session, user_id, today),
    }


# ---------------------------------------------------------------------------
# #2137 Home v4: one assembler that only selects, orders and maps the output of
# the functions that already own each number. No formula lives here.
# docs/revamp/home-v4-data.md is the section -> owner -> screen map.
# ---------------------------------------------------------------------------
import logging as _logging
import time as _time
from contextlib import contextmanager as _contextmanager

_v4_log = _logging.getLogger("perf_coach.home_v4")
HOME_V4_SECTIONS = (
    "header", "chips", "kpis", "your_days", "next_race", "week_strip", "checkin",
    "signal", "load_balance", "load_balance_trend", "run_mix", "trends", "anchors", "results", "lower_cards",
)
HOME_V4_TREND_WEEKS = 8


@_contextmanager
def _timed(section: str, user_id: uuid.UUID):
    from backend.utils import query_log

    t0 = _time.perf_counter()
    q0 = query_log._query_count.get()
    try:
        yield
    finally:
        q1 = query_log._query_count.get()
        queries = (q1 - q0) if (q0 is not None and q1 is not None) else -1  # -1: query log off
        _v4_log.info("home_v4 section=%s user=%s ms=%.1f queries=%d", section, user_id,
                     (_time.perf_counter() - t0) * 1000, queries)


def _safe(section: str, user_id: uuid.UUID, fn, default):
    """A failing section degrades to ``default``; Home never 500s on one card."""
    with _timed(section, user_id):
        try:
            return fn()
        except Exception:
            _v4_log.warning("home_v4 section=%s failed", section, exc_info=True)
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
        phase = (wl.get("phase") or "").replace("_", " ").title() or None
    except Exception:
        pass
    race = (kpis or {}).get("race") or {}
    tail = None
    d = race.get("days_to_race")
    if d is not None and d <= 1:
        tail = f"{race.get('name')} ({race.get('priority')}) " + ("today" if d == 0 else "tomorrow")
    return {
        "display_name": display_name(getattr(u, "name", None)),
        "date_label": f"{today.strftime('%A')} {fmt_day_short(today)}",
        "line": " · ".join(x for x in (f"{today.strftime('%A')} {fmt_day_short(today)}", phase, tail) if x),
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
        parts.append(format_duration_hms(int(item["duration_min"]) * 60) or "")
    return " · ".join(p for p in parts if p) or None


def _v4_item(it: dict[str, Any]) -> dict[str, Any]:
    """A week_view card, with only the formatted lines added; every value is the card's."""
    return {
        "id": it.get("id"), "workout_id": it.get("workout_id"), "planned_id": it.get("planned_id"),
        "date": it.get("date"), "kind": it.get("kind"), "name": it.get("name"),
        "state": it.get("state"), "status": it.get("status"),
        "run_subtype": it.get("run_subtype"), "type_label": it.get("type_label"),
        "session_effort": it.get("session_effort"),
        "tss": it.get("tss"), "tss_label": f"{it['tss']} TSS" if it.get("tss") is not None else None,
        "metrics_line": _v4_metrics_line(it), "counts_for": _v4_counts_for(it),
        "plan_source": it.get("plan_source"), "race_id": it.get("race_id"),
    }


def _v4_day_label(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%a')} {fmt_day_short(d)}"


def _v4_tomorrow(session: Session, uid: uuid.UUID, day: Optional[dict[str, Any]], today: date) -> Optional[dict[str, Any]]:
    from backend.services.race_day_tss import race_estimate
    from backend.services.race_hero import build_estimate_block

    items = [_v4_item(i) for i in (day or {}).get("items") or []]
    if not items:
        return None
    out: dict[str, Any] = {"items": items, "race": None}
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
    return out


def _v4_your_days(
    session: Session, uid: uuid.UUID, board: dict[str, Any], queue: list[dict[str, Any]], today: date,
    next_week: dict[str, Any], *, freshness: Any = None, daily_basics: Any = None,
) -> dict[str, Any]:
    """Ordered day groups. ``board`` / ``next_week`` are the one week_view result per week."""
    iso = today.isoformat()
    tomorrow_iso = (today + timedelta(days=1)).isoformat()
    days = board.get("days") or []
    done_days = [d for d in days if d["date"] < iso and any(i.get("status") == "done" for i in d.get("items") or [])]
    last = done_days[-1] if done_days else None
    last_items = [_v4_item(i) for i in (last or {}).get("items") or [] if i.get("status") == "done"]
    shown = {i["id"] for i in last_items}
    review = [
        {**q, "metrics_line": _v4_metrics_line({"distance_km": q.get("km"),
                                                "duration_min": round(q["duration_seconds"] / 60) if q.get("duration_seconds") else None}),
         "tss_label": f"{q['tss']} TSS" if q.get("tss") is not None else None}
        for q in queue if q["id"] not in shown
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
    today_items = [_v4_item(i) for i in (today_day or {}).get("items") or []]
    upcoming = [
        _v4_item(it) for d in (next_week.get("days") or []) for it in d.get("items") or []
        if it.get("status") == "planned" and it.get("kind") != "race"
    ] + [_v4_item({**dr, "state": "draft"}) for dr in next_week.get("drafts") or []]
    for it in upcoming:
        it["state"] = "draft" if it.get("status") == "draft" else "kept"
    upcoming.sort(key=lambda i: i["date"] or "")

    groups: list[dict[str, Any]] = []
    if last is not None:
        groups.append({"kind": "last_done", "date": last["date"], "label": _v4_day_label(last["date"]), "items": last_items})
    groups.append({"kind": "to_review", "label": "Still to review", "items": review,
                   "days": [{"date": k, "label": _v4_day_label(k), "items": v} for k, v in review_by_day.items()]})
    groups.append({
        "kind": "today", "date": iso, "label": _v4_day_label(iso),
        "state": "rest" if hero.get("state") == "rest" else today_view.get("state"),
        "items": today_items, "view": today_view, "freshness": freshness, "checkin": daily_basics,
    })
    tomorrow = _v4_tomorrow(session, uid, _day(tomorrow_iso), today)
    if tomorrow is not None:
        groups.append({"kind": "tomorrow", "date": tomorrow_iso, "label": _v4_day_label(tomorrow_iso), **tomorrow})
    groups.append({"kind": "next_week", "label": "Next week", "items": upcoming[:3]})
    return {"groups": groups}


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
        out.insert(0, {"state": "todo", "text": f"{race_name} week target {int(round(target_tss))} TSS"})
    return out[:4]


def _v4_next_race(session: Session, uid: uuid.UUID, today: date, next_board: dict[str, Any]) -> dict[str, Any]:
    """Next A/B race card. Selects from the Season functions; no new model."""
    from backend.services.race_list import canonical_race_km, upcoming_row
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
    if canon:
        done = (
            session.query(Race)
            .filter(Race.user_id == uid, Race.status == "done", Race.actual_time_seconds.isnot(None),
                    Race.distance_km.isnot(None), Race.race_date < today)
            .order_by(Race.race_date.desc())
            .all()
        )
        last = next((r for r in done if canonical_race_km(float(r.distance_km)) == canon), None)
        if last is not None:
            prev = {
                "id": str(last.id), "name": last.name, "date_label": fmt_day_short(last.race_date),
                "actual_sec": last.actual_time_seconds, "actual_label": format_race_time(last.actual_time_seconds),
            }

    season_line = []
    for r in listed:
        season_line.append({k: r[k] for k in ("id", "priority", "name", "date_label", "days_to_race")})
        if r["priority"] == "A":
            break

    next_ws = normalize_week_start(today) + timedelta(days=7)
    wk = week_target_and_phase(uid, next_ws, session=session, today=today)
    sessions = [
        {"date": d["date"], "id": it.get("id"), "kind": it.get("kind"), "name": it.get("name"),
         "tss": it.get("estimated_tss") if it.get("tss") is None else it.get("tss")}
        for d in (next_board or {}).get("days") or [] for it in d.get("items") or []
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
        "id": row["id"], "name": row["name"], "race_date": row["race_date"],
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
        "race_week": {"week_start": next_ws.isoformat(), "phase": (wk or {}).get("phase"),
                      "target_tss": (wk or {}).get("target_tss"), "sessions": sessions},
        "checklist": _v4_race_checklist(race.name, sessions, (wk or {}).get("target_tss"), today),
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


def build_home_v4(session: Session, user_id: uuid.UUID, today: date) -> dict[str, Any]:
    """One dict, one key per Home v4 section (``HOME_V4_SECTIONS``)."""
    from backend.services.request_memo import memo_scope

    with memo_scope(session):
        return _build_home_v4(session, user_id, today)


def _build_home_v4(session: Session, user_id: uuid.UUID, today: date) -> dict[str, Any]:
    from backend.models import User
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
    out: dict[str, Any] = {}

    board = week_board(uid, ws, session=session, today=today)
    next_board = _safe("next_week", uid, lambda: week_board(uid, ws + timedelta(days=7), session=session, today=today), {})
    queue = _safe("review_queue", uid, lambda: review_queue(session, uid, today), [])
    providers = _safe("providers", uid, lambda: build_providers(session, uid), {})
    ctx: dict[str, Any] = {}

    def _alerts():
        decisions = (
            session.query(Decision).filter(Decision.user_id == uid)
            .order_by(Decision.decided_on.desc(), Decision.created_at.desc()).all()
        )
        return build_alerts(
            provider_rows=providers,
            review_due=newest_due(decisions, today),
            checkin=checkin_state(decisions, today),
            ceiling_hit=week_planned_over_ceiling(session, uid, today),
        )

    alerts = _safe("alerts", uid, _alerts, [])
    out["chips"] = _safe("chips", uid, lambda: {
        "chips": build_chips(providers, alerts),
        "alerts": alerts,
        "sync": {s: dot_state(providers.get(s) or {}) for s in ("strava", "stryd")},
        "review_count": len(queue),
    }, {"chips": [], "alerts": [], "sync": {}, "review_count": 0})

    def _kpis():
        form = build_form(uid, today, None)
        trend = _v4_kpi_trends(uid, today)
        wk = board.get("view") or {}
        weight_rows = _weight_rows(session, uid, today - timedelta(days=120), today)
        return {
            "fitness": {"value": form["ctl"], "trend": trend["ctl"]},
            "fatigue": {"value": form["atl"], "trend": trend["atl"]},
            "freshness": {"value": form["tsb"], "line": form["line"], "trend": trend["tsb"]},
            "week": {
                "week_start": ws.isoformat(),
                "totals": wk.get("totals"),
                "race_items": wk.get("race_items"),
                "race_planned_tss": wk.get("race_planned_tss"),
            },
            "race": _v4_kpi_race(session, uid, today),
            "weight": weight_card_payload(session, uid, weight_rows=weight_rows, today=today),
        }

    out["kpis"] = _safe("kpis", uid, _kpis, {})
    out["header"] = _safe("header", uid, lambda: _v4_header(session, uid, today, out["kpis"]), {})
    if out["kpis"]:
        out["kpis"]["lines"] = _safe("kpi_lines", uid, lambda: kpi_lines(out["kpis"]), {})
    out["next_race"] = _safe("next_race", uid, lambda: _v4_next_race(session, uid, today, next_board), {"available": False})
    out["week_strip"] = _safe("week_strip", uid, lambda: week_strip_payload(board, today), {"sessions": [], "days": []})

    def _checkin():
        row, meta = get_or_create_checkin(session, uid, today)
        session.commit()
        daily = body_log_day_payload(session, uid, today)
        weekly = checkin_payload(session, row, meta, today)
        from backend.services.body_log_store import _weight_rows as _wr
        from backend.services.home_kpi_lines import checkin_card_payload
        return {
            "daily_basics": daily,
            "weekly": weekly,
            "card": checkin_card_payload(daily, _wr(session, uid, today - timedelta(days=30), today), meta, today),
        }

    out["checkin"] = _safe("checkin", uid, _checkin, {})
    out["your_days"] = _safe("your_days", uid, lambda: _v4_your_days(
        session, uid, board, queue, today, next_board,
        freshness=(out.get("kpis") or {}).get("freshness"),
        daily_basics=(out.get("checkin") or {}).get("daily_basics"),
    ), {"groups": []})

    def _signal():
        radar = get_radar_payload(session, uid, today)  # the precomputed v2 radar when warm
        latest = (
            session.query(Workout)
            .filter(Workout.user_id == uid, Workout.workout_date >= ws, Workout.workout_date <= today)
            .order_by(Workout.workout_date.desc(), Workout.start_time.desc().nullslast())
            .first()
        )
        rows = sas.session_axis_signal(session, latest, today) if latest is not None else []
        return {
            "radar": radar,
            "focus": build_focus_teaser(session, uid, today),
            "moved": sas.axis_signal_summary(rows),
            "axes": rows,
        }

    out["signal"] = _safe("signal", uid, _signal, {})
    out["load_balance"] = _safe(
        "load_balance", uid,
        lambda: compute_acwr([v for _, v in daily_tss_series(str(uid), today - timedelta(days=27), today)]), {},
    )
    out["load_balance_trend"] = _safe("load_balance_trend", uid, lambda: _v4_acwr_trend(uid, today, acwr_week_end_trend), [])
    out["run_mix"] = _safe("run_mix", uid, lambda: _v4_run_mix(session, uid, board, today), {})
    out["trends"] = _safe("trends", uid, lambda: {
        "range": trends_payload(session, uid, range_key="8w", today=today),
        "long_run_ladder": long_run_ladder_payload(session, uid, today=today),
    }, {})
    out["anchors"] = _safe("anchors", uid, lambda: axis_strength.get_anchors_view(session, uid, today), {})
    out["results"] = _safe("results", uid, lambda: build_race_list(session, uid, today)["completed"], [])

    def _lower_cards():
        from backend.services import axis_snapshot, home_kpi_lines as hk
        from backend.services.radar_payload import PERFORMANCE_AXES

        sig = out.get("signal") or {}
        row = axis_snapshot.snapshot_row_on_or_before(session, uid, today - timedelta(days=7))
        past = {n: (getattr(row, n, None) if row is not None else None) for n in PERFORMANCE_AXES}
        nr = out.get("next_race") or {}
        tr = out.get("trends") or {}
        return {
            "signal": hk.signal_card(sig.get("radar") or {}, sig.get("focus") or {}, sig.get("axes") or [], past),
            "load": hk.load_card(out.get("load_balance") or {}, out.get("load_balance_trend") or [], out.get("run_mix") or {}, nr.get("name")),
            "trend": hk.trend_card((tr.get("range") or {}).get("weekly_load"), tr.get("long_run_ladder"),
                                   ((out.get("kpis") or {}).get("week") or {}).get("totals")),
            "anchors": hk.anchors_card(out.get("anchors") or {}, today),
            "results": hk.results_card(out.get("results") or [], nr),
        }

    out["lower_cards"] = _safe("lower_cards", uid, _lower_cards, {})
    return {k: out[k] for k in HOME_V4_SECTIONS}
