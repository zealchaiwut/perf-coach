"""Plan vs done (#2098): share of planned work, card states, ghosts, sections.

Pure functions (no DB). Thresholds are the single source of truth:
share >= 0.80 done, 0.30..0.79 partial, < 0.30 unplanned (plan stays open).
Share comes from duration, or distance for distance-based runs, or sets for
strength. See docs/calculations/plan-matching.md.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

DONE_MIN = 0.80
PARTIAL_MIN = 0.30

_WD = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _num(v) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f


def _spec(planned) -> dict:
    v2 = getattr(planned, "session_v2", None)
    if isinstance(v2, dict) and v2.get("sections"):
        return v2
    s = getattr(planned, "structure", None)
    return s if isinstance(s, dict) else {}


def planned_sections(planned) -> list[dict[str, Any]]:
    """Ordered plan sections: {name, seconds, distance_km, sets:[{reps,kg}]}."""
    spec = _spec(planned)
    out: list[dict[str, Any]] = []
    if isinstance(spec.get("sections"), list):
        from backend.services.session_schema import _section_seconds
        for s in spec["sections"]:
            if not isinstance(s, dict):
                continue
            p = s.get("params") or {}
            sets = [
                {"exercise": ex.get("name"), "reps": st.get("reps"), "kg": st.get("kg")}
                for ex in s.get("exercises") or [] for st in ex.get("sets") or []
            ]
            out.append({"name": s.get("name") or s.get("type"), "seconds": _section_seconds(s),
                        "distance_km": _num(p.get("distance_km")), "sets": sets})
        return out
    for b in spec.get("blocks") or []:
        if not isinstance(b, dict):
            continue
        dur = _num(b.get("duration_min"))
        if dur is None:
            continue
        try:
            reps = max(1, int(b.get("repeat") or 1))
        except (TypeError, ValueError):
            reps = 1
        for i in range(reps):
            nm = b.get("name") or b.get("type") or "Block"
            out.append({"name": f"{nm} {i + 1}" if reps > 1 else nm, "seconds": dur * 60.0,
                        "distance_km": None, "sets": []})
    return out


def _planned_sets(planned) -> list[dict]:
    spec = _spec(planned)
    sets = [st for sec in planned_sections(planned) for st in sec["sets"]]
    if sets:
        return sets
    for ex in spec.get("exercises") or []:
        if not isinstance(ex, dict):
            continue
        try:
            n = int(ex.get("sets") or 0)
        except (TypeError, ValueError):
            n = 0
        sets += [{"exercise": ex.get("name"), "reps": ex.get("reps"), "kg": ex.get("weight_kg", ex.get("kg"))}] * n
    return sets


def planned_total_seconds(planned) -> Optional[float]:
    spec = _spec(planned)
    secs = sum(s["seconds"] for s in planned_sections(planned))
    if secs > 0:
        return secs
    m = _num(spec.get("duration_minutes"))
    return m * 60.0 if m and m > 0 else None


def planned_distance_km(planned) -> Optional[float]:
    spec = _spec(planned)
    d = _num(spec.get("distance_km"))
    if d and d > 0:
        return d
    tot = sum(s["distance_km"] or 0 for s in planned_sections(planned))
    return tot or None


def share_of_plan(planned, workout, done_sets: Optional[list[dict]] = None) -> Optional[float]:
    """Fraction of planned work done, or None when the plan has no measurable size."""
    st = (getattr(planned, "session_type", "") or "").lower()
    if st in ("strength", "plyo"):
        plan_sets = _planned_sets(planned)
        if plan_sets and done_sets is not None:
            return min(1.0, len(done_sets) / len(plan_sets))
    secs = planned_total_seconds(planned)
    if secs:
        actual = _num(getattr(workout, "duration_seconds", None))
        return (actual / secs) if actual is not None else None
    dist = planned_distance_km(planned)
    if dist:
        actual = _num(getattr(workout, "distance_km", None))
        return (actual / dist) if actual is not None else None
    return None


def state_for_share(share: Optional[float]) -> tuple[str, Optional[int]]:
    """('done'|'partial'|'unplanned', percent). Unknown share counts as done."""
    if share is None or share >= DONE_MIN:
        return "done", None
    if share >= PARTIAL_MIN:
        return "partial", int(round(share * 100))
    return "unplanned", int(round(share * 100))


def fmt_pace(sec_per_km: Optional[float]) -> Optional[str]:
    if not sec_per_km or sec_per_km <= 0:
        return None
    s = int(round(sec_per_km))
    return f"{s // 60}:{s % 60:02d} /km"


def fmt_hms(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def day_label(d: date) -> str:
    return f"{_WD[d.weekday()]} {d.day} {d.strftime('%b')}"


def run_section_summaries(planned, splits: list) -> list[dict[str, Any]]:
    """Split laps by the plan's section durations, in order."""
    secs = planned_sections(planned)
    laps = sorted(splits or [], key=lambda s: getattr(s, "split_index", 0))
    bounds, acc = [], 0.0
    for sec in secs:
        acc += sec["seconds"]
        bounds.append(acc)
    acc_t = [0.0] * len(secs)
    el = [0.0] * len(secs)
    dist = [0.0] * len(secs)
    hr_w = [0.0] * len(secs)
    hr_t = [0.0] * len(secs)
    t0 = 0.0
    for lap in laps:
        t = _num(getattr(lap, "elapsed_time_seconds", None)) or _num(getattr(lap, "duration_seconds", None)) or 0.0
        mid = t0 + t / 2.0
        t0 += t
        if not secs:
            break
        k = next((i for i, b in enumerate(bounds) if mid < b), len(secs) - 1)
        el[k] += t
        dist[k] += _num(getattr(lap, "distance_km", None)) or 0.0
        hr = _num(getattr(lap, "avg_hr", None))
        if hr:
            hr_w[k] += hr * t
            hr_t[k] += t
    out = []
    for k, sec in enumerate(secs):
        out.append({
            "name": sec["name"],
            "planned_seconds": int(round(sec["seconds"])),
            "elapsed_seconds": int(round(el[k])),
            "elapsed": fmt_hms(el[k]),
            "distance_km": round(dist[k], 2),
            "avg_pace": fmt_pace(el[k] / dist[k]) if dist[k] > 0 else None,
            "avg_hr": int(round(hr_w[k] / hr_t[k])) if hr_t[k] else None,
            "under_plan": el[k] < sec["seconds"] - 0.5,
        })
    return out


def strength_section_summaries(planned, done_sets: list[dict]) -> list[dict[str, Any]]:
    """Each planned set vs the logged set at the same position: under_plan when
    reps or kg are lower (or the set was not logged)."""
    out = []
    for i, ps in enumerate(_planned_sets(planned)):
        ds = done_sets[i] if i < len(done_sets) else None
        pr, pk = _num(ps.get("reps")), _num(ps.get("kg"))
        dr = _num(ds.get("reps", ds.get("done_reps"))) if ds else None
        dk = _num(ds.get("kg", ds.get("done_kg"))) if ds else None
        under = ds is None or (pr is not None and (dr or 0) < pr) or (pk is not None and (dk or 0) < pk)
        out.append({
            "exercise": ps.get("exercise"), "set": i + 1,
            "planned_reps": pr, "planned_kg": pk, "done_reps": dr, "done_kg": dk,
            "under_plan": bool(under),
        })
    return out
