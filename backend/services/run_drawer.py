"""Run drawer block (#2387): the one owner of what the done-run drawer shows.

Pure rules, no DB. ``GET /api/workouts/{id}/full`` calls ``run_drawer_block`` and
the drawer JS only draws what it says: which cards exist, the one sentence on how
the run went, the TSS note, the decoupling tone and the moved fitness axes.
No maths in JS.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.services.session_tss import tss_dual_values_differ_notice

EASY_ZONE_SHARE = 80.0       # % of time in the easy zone that makes a "true easy run"
INCLINE_MIN_PCT = 0.5        # treadmill grade above this is an incline run
MOVED = ("raised", "lowered", "first")
SOURCE_LABELS = {"strava": "Strava", "stryd": "Stryd", "strava+stryd": "Strava and Stryd"}


def _g(o: Any, k: str):
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


def is_interval_run(run_subtype: Optional[str], plan_type: Optional[str], has_interval_laps: bool) -> bool:
    """Interval set shows only when the type, the plan or the laps say intervals.

    A stored type other than interval (easy, long run, race...) beats lap shape, so
    an easy run with manual laps shows laps only."""
    sub = (run_subtype or "").lower()
    if sub == "interval":
        return True
    if "interval" in (plan_type or "").lower():
        return True
    if sub:
        return False
    return bool(has_interval_laps)


def tss_note(tss_power: Optional[float], tss_stryd: Optional[float]) -> Optional[str]:
    if not tss_dual_values_differ_notice(tss_power, tss_stryd):
        return None
    return f"Your power method gives {round(tss_power)}. Stryd itself reports {round(tss_stryd)}."


def _fastest_pace(laps: list) -> Optional[str]:
    best = None
    for l in laps or []:
        d, t = _g(l, "distance_km"), _g(l, "duration_seconds")
        try:
            d, t = float(d), float(t)
        except (TypeError, ValueError):
            continue
        if d > 0 and t > 0 and (best is None or t / d < best):
            best = t / d
    if best is None:
        return None
    s = int(round(best))
    return f"{s // 60}:{s % 60:02d} /km"


def verdict(*, plan, tss, is_interval, run_subtype, zones_low_pct, laps) -> Optional[dict]:
    """One sentence on how the run went against its plan or its type."""
    planned = (plan or {}).get("planned_tss")
    if plan and planned and tss is not None:
        diff = round(float(tss)) - round(float(planned))
        pct = diff / float(planned) * 100
        name = plan.get("planned_name") or "your plan"
        if abs(pct) <= 10:
            return {"title": "On plan", "text": f"TSS {round(tss)} against {round(planned)} planned for {name}.", "tone": "good"}
        if diff > 0:
            return {"title": "Harder than planned", "text": f"TSS {round(tss)} against {round(planned)} planned for {name}.", "tone": "warn"}
        return {"title": "Lighter than planned", "text": f"TSS {round(tss)} against {round(planned)} planned for {name}.", "tone": "neutral"}
    if is_interval:
        fast = _fastest_pace(laps)
        n = len(laps or [])
        if n:
            return {"title": "Interval run", "text": f"{n} laps" + (f", fastest {fast}." if fast else "."), "tone": "neutral"}
        return None
    if zones_low_pct is not None and (run_subtype or "easy").lower() in ("easy", ""):
        share = round(zones_low_pct)
        if zones_low_pct >= EASY_ZONE_SHARE:
            return {"title": "A true easy run", "text": f"{share}% of the time was in your easy power zone.", "tone": "good"}
        return {"title": "Harder than easy", "text": f"Only {share}% of the time was in your easy power zone.", "tone": "warn"}
    return None


def decoupling_block(pct: Optional[float], *, neutral_reason: Optional[str]) -> Optional[dict]:
    if pct is None:
        return None
    if neutral_reason == "incline":
        sentence = "A drop is normal on a treadmill with incline, so it does not count against you."
    elif neutral_reason == "interval":
        sentence = "A drop is normal in an interval run, so it does not count against you."
    elif pct > 0:
        sentence = f"Your efficiency fell {round(pct)}% from the first half to the second."
    else:
        sentence = "Your efficiency held from the first half to the second."
    return {"pct": round(float(pct)), "neutral": neutral_reason is not None, "sentence": sentence}


def signal_block(rows: Optional[list]) -> Optional[dict]:
    rows = rows or []
    if not rows:
        return None
    moved = []
    for r in rows:
        d = round(float(r.get("delta") or 0))
        if r.get("status") in MOVED and d != 0:  # a rounded +0 is not a move
            moved.append({"axis": r.get("axis"), "label": r.get("label") or r.get("axis"), "delta": d, "reason": r.get("reason") or ""})
    if not moved:
        return {"moved": [], "text": "No change"}
    text = ", ".join(f"{m['label']} {'+' if m['delta'] >= 0 else '−'}{abs(m['delta'])}" for m in moved)
    return {"moved": moved, "text": text}


def run_drawer_block(
    *, run_subtype, laps, plan, plan_type, has_gps, has_power, tss_power, tss_stryd, tss,
    decoupling_pct, grade_percent, zones_low_pct, signal_rows, form, source, is_race,
    efficiency, has_interval_laps,
) -> dict:
    interval = is_interval_run(run_subtype, plan_type, has_interval_laps)
    if grade_percent is not None and float(grade_percent) > INCLINE_MIN_PCT:
        neutral = "incline"
    elif interval:
        neutral = "interval"
    else:
        neutral = None
    dec = decoupling_block(decoupling_pct, neutral_reason=neutral)
    sig = signal_block(signal_rows)
    has_form = bool(form) and any(v is not None for v in (form or {}).values())
    show = {
        "interval_set": interval and bool(laps),
        "laps": bool(laps),
        "route": bool(has_gps),
        "power_zones": bool(has_power) and zones_low_pct is not None,
        "efficiency": bool(efficiency),
        "decoupling": dec is not None,
        "form": has_form,
        "signal": sig is not None,
        "source_sync": bool(source),
    }
    return {
        "show": show,
        "verdict": verdict(plan=plan, tss=tss, is_interval=interval, run_subtype=run_subtype, zones_low_pct=zones_low_pct, laps=laps),
        "tss_note": tss_note(tss_power, tss_stryd),
        "decoupling": dec,
        "signal": sig,
        "source_label": SOURCE_LABELS.get((source or "").lower()),
        "is_race": bool(is_race),
    }
