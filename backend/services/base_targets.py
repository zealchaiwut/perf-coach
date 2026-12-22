"""V-1 base phase: weekly habit targets for weeks inside a base block.

One owner: ``base_targets(session, user_id, week_start)``. The rules are pure
functions (``baseline_from_history``, ``progress_block``, ``suggest_block_after_race``)
so they are unit-testable without a database. Spec: docs/revamp/specs/roadmap-v-w.md.

Z2 minutes are ``Workout.zone2_minutes`` (reconcile.py): minutes in the user's
Zone 2 heart-rate band. TSS of a base week is priced through the same owners as
drafting: ``week_slots.run_tss`` (profile threshold pace) and
``training_load.intensity_tss`` for strength.
"""
from __future__ import annotations

import statistics
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import BaseBlock, Race, Workout

BASE_LABELS = ("Base", "Off-season")
INTENSITY_TARGET = (92, 6, 2)  # Z1 easy+steady / Z2 tempo+threshold / Z3 hard
MAX_WEEKLY_PROGRESSION = 0.10
RECOVERY_WEEKS_AFTER_A = 2
RECOVERY_FACTOR = 0.55
HISTORY_WEEKS = 8
MIN_HISTORY_WEEKS = 4
SUGGEST_BLOCK_WEEKS = 8
STRENGTH_SESSION_MIN = 45
DEFAULTS = {"run_count": 4, "z2_minutes": 150, "strides_sessions": 2, "strength_sessions": 2}
TARGET_KEYS = ("run_count", "z2_minutes", "strides_sessions", "strength_sessions", "km")


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


# ── Pure rules ────────────────────────────────────────────────────────────────

def baseline_from_history(weeks: list[dict[str, Any]]) -> dict[str, Any]:
    """Median of the user's own recent weeks. ``weeks``: newest last, each
    {runs, z2_minutes, km, strength}. Only the last 8 weeks that contain a run
    count. With none, the defaults are used and ``source`` says so."""
    active = [w for w in weeks if (w.get("runs") or 0) > 0][-HISTORY_WEEKS:]
    if not active:
        return {**DEFAULTS, "km": None, "source": "default", "weeks_used": 0}
    med = lambda key: statistics.median([float(w.get(key) or 0) for w in active])  # noqa: E731
    z2 = round(med("z2_minutes"))
    km = med("km")
    return {
        "run_count": max(1, min(7, round(med("runs")))),
        "z2_minutes": z2 if z2 > 0 else DEFAULTS["z2_minutes"],
        "strides_sessions": DEFAULTS["strides_sessions"],
        "strength_sessions": max(0, min(3, round(med("strength")))) if len(active) >= MIN_HISTORY_WEEKS else DEFAULTS["strength_sessions"],
        "km": round(km, 1) if km > 0 else None,
        "source": "history" if len(active) >= MIN_HISTORY_WEEKS else "history_short",
        "weeks_used": len(active),
    }


def progress_block(
    baseline: dict[str, Any],
    n_weeks: int,
    *,
    easier_every: int = 3,
    easier_pct: float = 0.25,
    recovery_weeks: int = 0,
) -> list[dict[str, Any]]:
    """Targets for each week of a block, in order.

    The first ``recovery_weeks`` weeks sit at 55 % of baseline. Then the load
    grows 10 % a week from baseline. Every ``easier_every``-th week (counted
    over the weeks after recovery) is cut by ``easier_pct`` and does not
    advance the progression, so the next week continues the uncut series.
    """
    out: list[dict[str, Any]] = []
    step = 0
    n_after = 0
    for i in range(n_weeks):
        if i < recovery_weeks:
            out.append(_scaled(baseline, RECOVERY_FACTOR, runs_factor=RECOVERY_FACTOR, kind="recovery", strides=0))
            continue
        n_after += 1
        growth = (1.0 + MAX_WEEKLY_PROGRESSION) ** step
        if easier_every and n_after % easier_every == 0:
            out.append(_scaled(baseline, growth * (1.0 - easier_pct), runs_factor=growth, kind="easier"))
        else:
            out.append(_scaled(baseline, growth, runs_factor=growth, kind="build"))
            step += 1
    return out


def _scaled(b: dict[str, Any], f: float, *, runs_factor: float, kind: str, strides: Optional[int] = None) -> dict[str, Any]:
    runs = max(1, min(7, round(b["run_count"] * runs_factor)))
    return {
        "run_count": runs,
        "z2_minutes": int(round(b["z2_minutes"] * f)),
        "strides_sessions": b["strides_sessions"] if strides is None else strides,
        "strength_sessions": b["strength_sessions"] if kind != "recovery" else min(1, b["strength_sessions"]),
        "km": round(b["km"] * f, 1) if b.get("km") else None,
        "intensity": list(INTENSITY_TARGET),
        "kind": kind,
    }


def week_tss(targets: dict[str, Any], threshold_pace: Optional[float] = None) -> float:
    """Training TSS of a base week from its target minutes (92/6/2 mix, profile pace)."""
    from backend.services import week_slots
    from backend.services.training_load import intensity_tss

    z1, z2, z3 = (x / 100.0 for x in INTENSITY_TARGET)
    run_min = float(targets.get("z2_minutes") or 0) / z1
    mix = [(z1, week_slots.band_ratio("easy")), (z2, week_slots.band_ratio("tempo")), (z3, week_slots.band_ratio("hard"))]
    tss = week_slots.run_tss(run_min, "easy", mix, threshold_pace)
    n_str = int(targets.get("strength_sessions") or 0)
    tss += n_str * (intensity_tss("strength", None, STRENGTH_SESSION_MIN) or 0.0)
    return round(tss, 1)


def suggest_block_after_race(
    race: Any, next_a_race: Any = None, *, recovery_days: int = 14
) -> dict[str, Any]:
    """Suggested block after an A race: the day after recovery, for 8 weeks, or
    until the next season's build starts (its manual season_start, else the day
    before the next A race), whichever is first."""
    from backend.services.season import manual_season_start

    start = race.race_date + timedelta(days=int(recovery_days) + 1)
    end = start + timedelta(weeks=SUGGEST_BLOCK_WEEKS) - timedelta(days=1)
    if next_a_race is not None:
        nxt = manual_season_start(next_a_race, next_a_race.race_date) or next_a_race.race_date
        end = min(end, nxt - timedelta(days=1))
    if end < start:
        return {}
    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "label": "Off-season",
        "after_race_id": str(race.id) if getattr(race, "id", None) else None,
        "race_name": getattr(race, "name", None),
    }


def block_weeks(block: Any) -> list[date]:
    out, w = [], _monday(block.start_date)
    while w <= block.end_date:
        out.append(w)
        w += timedelta(days=7)
    return out


# ── DB readers ────────────────────────────────────────────────────────────────

def history_weeks(session: Session, user_id: uuid.UUID, before: date) -> list[dict[str, Any]]:
    """The 8 weeks before ``before`` (one query), oldest first."""
    first = _monday(before) - timedelta(weeks=HISTORY_WEEKS)
    rows = (
        session.query(Workout.workout_date, Workout.workout_type, Workout.zone2_minutes, Workout.distance_km)
        .filter(Workout.user_id == user_id, Workout.workout_date >= first, Workout.workout_date < _monday(before))
        .all()
    )
    weeks = {first + timedelta(weeks=i): {"runs": 0, "z2_minutes": 0, "km": 0.0, "strength": 0} for i in range(HISTORY_WEEKS)}
    for d, wt, z2, km in rows:
        w = weeks.get(_monday(d))
        if w is None:
            continue
        if wt == "run":
            w["runs"] += 1
            w["z2_minutes"] += int(z2 or 0)
            w["km"] += float(km or 0)
        elif wt == "strength":
            w["strength"] += 1
    return [weeks[k] for k in sorted(weeks)]


def _a_race_before(session: Session, user_id: uuid.UUID, block: Any) -> Optional[Race]:
    if getattr(block, "after_race_id", None):
        return session.get(Race, block.after_race_id)
    return None


def compute_block_targets(
    session: Session, user_id: uuid.UUID, block: BaseBlock, *, settings: Optional[dict[str, Any]] = None,
    after_race: Optional[Race] = None,
) -> dict[date, dict[str, Any]]:
    """Targets per Monday for every week of the block, with edits applied."""
    from backend.services.v3_load_plan import merge_v3_settings

    cfg = merge_v3_settings(settings)
    baseline = baseline_from_history(history_weeks(session, user_id, block.start_date))
    race = after_race if after_race is not None else _a_race_before(session, user_id, block)
    rec = 0
    if race is not None:
        # weeks of the block that start within RECOVERY_WEEKS_AFTER_A of the block's first Monday
        rec = RECOVERY_WEEKS_AFTER_A
    weeks = block_weeks(block)
    series = progress_block(
        baseline, len(weeks),
        easier_every=int(cfg.get("easier_every") or 0), easier_pct=float(cfg.get("easier_pct") or 0.25),
        recovery_weeks=min(rec, len(weeks)),
    )
    block_edit = {k: v for k, v in (block.targets or {}).items() if k in TARGET_KEYS}
    out: dict[date, dict[str, Any]] = {}
    for n, (ws, t) in enumerate(zip(weeks, series), start=1):
        t = {**t, "week_no": n, "weeks_total": len(weeks), "suggested": {k: t[k] for k in TARGET_KEYS}}
        t.update(block_edit)
        wk = (block.week_overrides or {}).get(ws.isoformat()) or {}
        t.update({k: v for k, v in wk.items() if k in TARGET_KEYS})
        t["edited"] = any(t[k] != t["suggested"][k] for k in TARGET_KEYS)
        t["week_start"] = ws.isoformat()
        t["label"] = block.label
        t["baseline"] = {k: baseline[k] for k in ("source", "weeks_used")}
        out[ws] = t
    return out


def blocks_for_user(session: Session, user_id: uuid.UUID) -> list[BaseBlock]:
    return session.query(BaseBlock).filter(BaseBlock.user_id == user_id).order_by(BaseBlock.start_date).all()


def base_week_map(
    session: Session, user_id: uuid.UUID, *, settings: Optional[dict[str, Any]] = None,
    threshold_pace: Optional[float] = None, blocks: Optional[list[BaseBlock]] = None,
) -> dict[date, dict[str, Any]]:
    """{monday: {"tss", "targets"}} for every base week of the user (no query per week)."""
    out: dict[date, dict[str, Any]] = {}
    for b in blocks if blocks is not None else blocks_for_user(session, user_id):
        for ws, t in compute_block_targets(session, user_id, b, settings=settings).items():
            out[ws] = {"tss": week_tss(t, threshold_pace), "targets": t}
    return out


def base_targets(session: Session, user_id: uuid.UUID, week_start: date) -> Optional[dict[str, Any]]:
    """The one owner of weekly base targets. None when the week is not in a block."""
    ws = _monday(week_start)
    block = (
        session.query(BaseBlock)
        .filter(BaseBlock.user_id == user_id, BaseBlock.start_date <= ws + timedelta(days=6), BaseBlock.end_date >= ws)
        .order_by(BaseBlock.start_date)
        .first()
    )
    if block is None:
        return None
    from backend.models import RevampLoadSettings
    from backend.services.v3_load_plan import settings_from_row

    settings = settings_from_row(session.get(RevampLoadSettings, user_id))
    t = compute_block_targets(session, user_id, block, settings=settings).get(ws)
    if t is not None:
        t["block_id"] = str(block.id)
    return t
