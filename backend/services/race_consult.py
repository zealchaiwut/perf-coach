"""Race-scoped clipboard export for a Claude consult.

Last 90 days of training and scores, plus the race and PB efforts that
sit on the status chart. No LLM call — the athlete pastes this themselves.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PerformanceScoreHistory, Race, TrainingLoadSnapshot, Workout
from backend.services.performance_scores import _PERF_FORMULA_VERSION, _latest_race_perf
from backend.services.race_roles import ROLE_LABELS, race_role
from backend.services.riegel import riegel_project
from backend.utils.time import today_bangkok

WINDOW_DAYS = 90
STATUS_ROLES = frozenset({"a_race", "pb"})


def _clock(seconds: Optional[int]) -> Optional[str]:
    if seconds is None:
        return None
    sec = max(0, int(seconds))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _km(value: Any) -> Optional[str]:
    if value is None:
        return None
    n = float(value)
    if abs(n - 42.195) < 0.05 or abs(n - 42.2) < 0.05:
        return "42.2 km"
    if abs(n - 21.0975) < 0.05 or abs(n - 21.1) < 0.05:
        return "21.1 km"
    if abs(n - round(n)) < 0.05:
        return f"{int(round(n))} km"
    return f"{n:.1f} km"


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _gap(estimate_sec: Optional[int], goal_sec: Optional[int]) -> Optional[str]:
    if estimate_sec is None or goal_sec is None:
        return None
    delta = int(estimate_sec) - int(goal_sec)
    sign = "+" if delta >= 0 else "−"
    return sign + (_clock(abs(delta)) or "0:00")


def _point_line(row: Race, target_km: Optional[float]) -> str:
    role = race_role(row)
    kind = "PB" if role == "pb" else ("A race" if role == "a_race" else ROLE_LABELS.get(role, role))
    bits = [row.race_date.isoformat(), kind, row.name or ""]
    dist = _km(row.distance_km)
    if dist:
        bits.append(dist)
    if row.status == "done" and row.actual_time_seconds is not None:
        bits.append(_clock(int(row.actual_time_seconds)) or "")
        if target_km and row.distance_km is not None:
            eq = riegel_project(int(row.actual_time_seconds), float(row.distance_km), float(target_km))
            eq_clock = _clock(eq)
            if eq_clock and abs(float(row.distance_km) - float(target_km)) > 0.3:
                bits.append(f"as this race {eq_clock}")
    else:
        bits.append("no result")
    if role in STATUS_ROLES:
        bits.append("recalibrates")
    return "- " + " · ".join(b for b in bits if b)


def _before_line(row: Race) -> str:
    role = race_role(row)
    bits = [row.race_date.isoformat(), str(row.priority or "—"), ROLE_LABELS.get(role, role), row.name or ""]
    dist = _km(row.distance_km)
    if dist:
        bits.append(dist)
    goal = _clock(row.goal_time_seconds)
    if goal:
        bits.append(f"goal {goal}")
    if row.planned_rpe is not None:
        bits.append(f"RPE {row.planned_rpe}")
    bits.append(row.status or "planned")
    return "- " + " · ".join(b for b in bits if b)


def render_race_consult(
    race: Race,
    *,
    today: date,
    estimate_sec: Optional[int],
    points: list[Race],
    score_anchor: Optional[Race],
    weeks: list[dict[str, Any]],
    scores: list[dict[str, Any]],
    sessions: list[Workout],
    before: Optional[list[Race]] = None,
) -> str:
    start = today - timedelta(days=WINDOW_DAYS - 1)
    target_km = float(race.distance_km) if race.distance_km is not None else None
    role = race_role(race)
    lines = [
        f"# Race consult — {race.name}",
        "",
        "Paste this into Claude. The numbers are canonical — do not recompute them.",
        "Talk about this race against the last 90 days, the race/PB status points,",
        "and the races scheduled before it.",
        "Ask me what you need, then wait before proposing changes.",
        "",
        f"Window: {start.isoformat()} to {today.isoformat()} ({WINDOW_DAYS} days).",
        "",
        "## This race",
        f"- Date: {race.race_date.isoformat()}",
        f"- Distance: {_km(race.distance_km) or '—'}",
        f"- Priority: {race.priority or '—'}",
        f"- Role: {ROLE_LABELS.get(role, role)}",
        f"- Status: {race.status or '—'}",
        f"- Goal: {_clock(race.goal_time_seconds) or '—'}",
        f"- Estimate: {_clock(estimate_sec) or '—'}",
        f"- Gap: {_gap(estimate_sec, race.goal_time_seconds) or '—'}",
        f"- Planned RPE: {race.planned_rpe if race.planned_rpe is not None else '—'}",
        "",
        "## Races before this one",
        "From today through the day before this race.",
    ]
    ahead = before or []
    if ahead:
        lines.extend(_before_line(row) for row in ahead)
    else:
        lines.append("- None.")
    lines.extend([
        "",
        "## Status points (race and PB)",
        "Done A races and PB attempts in the window. These are the points that recalibrate the projection.",
    ])
    if points:
        lines.extend(_point_line(p, target_km) for p in points)
    else:
        lines.append("- None in this window.")
    if score_anchor is not None and all(p.id != score_anchor.id for p in points):
        when = "in this window" if start <= score_anchor.race_date <= today else "older than this window"
        lines.append(f"Score anchor ({when}):")
        lines.append(_point_line(score_anchor, target_km))
    lines.append("")
    lines.append("## Score history (week ending)")
    if scores:
        for row in scores:
            end = row.get("endurance")
            spd = row.get("speed")
            lines.append(
                f"- {row['week_end']} · Endurance {end if end is not None else '—'} · Speed {spd if spd is not None else '—'}"
            )
    else:
        lines.append("- No score history in this window.")
    lines.append("")
    lines.append("## Training (week ending)")
    if weeks:
        for w in weeks:
            lines.append(
                f"- {w['week_end']} · {w['sessions']} sessions · {w['distance_km']:.1f} km · "
                f"TSS {w['tss']} · CTL {w['ctl'] if w['ctl'] is not None else '—'} · "
                f"ATL {w['atl'] if w['atl'] is not None else '—'} · TSB {w['tsb'] if w['tsb'] is not None else '—'}"
            )
    else:
        lines.append("- No sessions in this window.")
    lines.append("")
    lines.append("## Sessions")
    if sessions:
        for w in sessions:
            km = f"{float(w.distance_km):.2f} km" if w.distance_km is not None else "—"
            dur = _clock(w.duration_seconds) or "—"
            tss = str(int(round(float(w.tss)))) if w.tss is not None else "—"
            kind = w.workout_type or "session"
            if getattr(w, "run_subtype", None):
                kind = f"{kind}/{w.run_subtype}"
            lines.append(f"- {w.workout_date.isoformat()} · {w.name} · {kind} · {km} · {dur} · TSS {tss}")
    else:
        lines.append("- None.")
    lines.append("")
    return "\n".join(lines)


def _latest_by_week(rows: list[tuple[date, Any]]) -> dict[date, Any]:
    out: dict[date, Any] = {}
    for d, row in rows:
        key = _week_start(d) + timedelta(days=6)
        prev = out.get(key)
        if prev is None or d >= prev[0]:
            out[key] = (d, row)
    return out


def build_race_consult(session: Session, user_id: uuid.UUID, race_id: uuid.UUID, today: Optional[date] = None) -> str:
    today = today or today_bangkok()
    race = session.get(Race, race_id)
    if race is None or race.user_id != user_id:
        raise LookupError("race not found")
    start = today - timedelta(days=WINDOW_DAYS - 1)

    before = (
        session.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.id != race.id,
            Race.race_type == "race",
            Race.status != "abandoned",
            Race.race_date >= today,
            Race.race_date < race.race_date,
        )
        .order_by(Race.race_date.asc(), Race.name.asc())
        .all()
    )

    points = (
        session.query(Race)
        .filter(
            Race.user_id == user_id,
            Race.race_type == "race",
            Race.role.in_(tuple(STATUS_ROLES)),
            Race.status != "abandoned",
            Race.race_date >= start,
            Race.race_date <= today,
        )
        .order_by(Race.race_date.asc())
        .all()
    )

    anchor = None
    perf = _latest_race_perf(session, user_id, as_of=today)
    if perf and perf.get("date"):
        anchor_day = date.fromisoformat(perf["date"])
        anchor = (
            session.query(Race)
            .filter(
                Race.user_id == user_id,
                Race.status == "done",
                Race.actual_time_seconds.isnot(None),
                Race.race_date == anchor_day,
            )
            .order_by(Race.updated_at.desc())
            .first()
        )

    workouts = (
        session.query(Workout)
        .filter(
            Workout.user_id == user_id,
            Workout.workout_date >= start,
            Workout.workout_date <= today,
        )
        .order_by(Workout.workout_date.asc(), Workout.start_time.asc())
        .all()
    )
    snaps = (
        session.query(TrainingLoadSnapshot)
        .filter(
            TrainingLoadSnapshot.user_id == user_id,
            TrainingLoadSnapshot.snapshot_date >= start,
            TrainingLoadSnapshot.snapshot_date <= today,
        )
        .order_by(TrainingLoadSnapshot.snapshot_date.asc())
        .all()
    )
    by_day: dict[date, TrainingLoadSnapshot] = {}
    for snap in snaps:
        by_day[snap.snapshot_date] = snap

    week_keys = sorted({_week_start(w.workout_date) for w in workouts})
    weeks = []
    for ws in week_keys:
        we = ws + timedelta(days=6)
        chunk = [w for w in workouts if ws <= w.workout_date <= we]
        snap = None
        for offset in range(6, -1, -1):
            snap = by_day.get(ws + timedelta(days=offset))
            if snap is not None:
                break
        dist = sum(float(w.distance_km or 0) for w in chunk)
        tss = sum(float(w.tss or 0) for w in chunk)
        weeks.append({
            "week_end": we.isoformat(),
            "sessions": len(chunk),
            "distance_km": dist,
            "tss": int(round(tss)),
            "ctl": round(snap.ctl, 1) if snap is not None else None,
            "atl": round(snap.atl, 1) if snap is not None else None,
            "tsb": round(snap.tsb, 1) if snap is not None else None,
        })

    score_rows = (
        session.query(PerformanceScoreHistory)
        .filter(
            PerformanceScoreHistory.user_id == user_id,
            PerformanceScoreHistory.formula_version == _PERF_FORMULA_VERSION,
            PerformanceScoreHistory.score_date >= start,
            PerformanceScoreHistory.score_date <= today,
        )
        .order_by(PerformanceScoreHistory.score_date.asc())
        .all()
    )
    latest_scores = _latest_by_week([(r.score_date, r) for r in score_rows])
    scores = [
        {
            "week_end": we.isoformat(),
            "endurance": None if row.endurance is None else round(float(row.endurance), 1),
            "speed": None if row.speed is None else round(float(row.speed), 1),
        }
        for we, (_d, row) in sorted(latest_scores.items())
    ]

    estimate_sec = None
    try:
        from backend.services.race_finish_estimate import estimate_race_finish

        est = estimate_race_finish(user_id, race, today=today, db=session)
        if isinstance(est, dict) and not est.get("unavailable") and est.get("est_sec") is not None:
            estimate_sec = int(est["est_sec"])
    except Exception:
        estimate_sec = None

    return render_race_consult(
        race,
        today=today,
        estimate_sec=estimate_sec,
        points=points,
        before=before,
        score_anchor=anchor,
        weeks=weeks,
        scores=scores,
        sessions=workouts,
    )
