"""Plan vs done (#2098): share of planned work, card states, ghosts, sections.

Pure functions (no DB). Thresholds are the single source of truth:
share >= 0.80 done, 0.30..0.79 partial, < 0.30 unplanned (plan stays open).
Share comes from duration, or distance for distance-based runs, or sets for
strength. See docs/calculations/plan-matching.md.
"""
from __future__ import annotations

from backend.utils.duration import format_duration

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


def _section_label(sec: dict) -> tuple[str, str, str]:
    """(name, plan target text, kind) for one plan section; no per-rep rows."""
    p = sec.get("params") or {}
    name = sec.get("name") or sec.get("title") or str(sec.get("type") or "Section").replace("_", " ").title()
    kind = str(sec.get("type") or "")
    if kind == "warmup" and name.lower() == "warmup":
        name = "Warm-up"
    elif kind == "cooldown" and name.lower() == "cooldown":
        name = "Cool-down"
    rounds, work_s = _num(p.get("rounds")), _num(p.get("work_s"))
    if rounds and work_s:
        name = f"{name} · {int(rounds)} × {work_s / 60:g} min"
    parts = []
    mins = None if (rounds and work_s) else _num(p.get("minutes"))
    if mins:
        parts.append(f"{mins:g} min")
    km = _num(p.get("distance_km"))
    if km and not mins:
        parts.append(f"{km:g} km")
    pace = p.get("pace_target")
    if pace:
        if isinstance(pace, (int, float)):
            pace = fmt_pace(pace)
        parts.append(f"@ {str(pace).replace(' /km', '').replace('/km', '')} /km")
    elif p.get("intensity") or p.get("effort"):
        parts.append(str(p.get("intensity") or p.get("effort")))
    return name, ("plan " + " ".join(parts)) if parts else "plan", kind


def _fmt_elapsed(sec: float) -> str:
    """Board format: 16:40 under an hour, h:mm:ss from an hour."""
    s = int(round(sec))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else fmt_hms(s)


def _with_sections(planned):
    """#2119: a plan with no section JSON gets sections built from its title
    (warm-up / main / cool-down) so the drawer never drops the block."""
    if planned is None:
        return planned
    v2 = getattr(planned, "session_v2", None)
    if isinstance(v2, dict) and v2.get("sections"):
        return planned
    st = getattr(planned, "structure", None)
    if isinstance(st, dict) and st.get("sections"):
        return planned
    try:
        from types import SimpleNamespace
        from backend.services.session_sections import build_session_v2
        built = build_session_v2("run", getattr(planned, "name", None), st, getattr(planned, "notes", None))
    except Exception:
        return planned
    if not built:
        return planned
    return SimpleNamespace(session_v2=built, structure=st, name=getattr(planned, "name", None))


def _section_minutes(sec: dict) -> float | None:
    p = sec.get("params") or {}
    rounds, work_s = _num(p.get("rounds")), _num(p.get("work_s"))
    if rounds and work_s:
        return round(rounds * work_s / 60, 1)
    return _num(p.get("minutes")) or None


def sections_sum_label(cards: list[dict[str, Any]]) -> str:
    """#2332 "10 + 40 + 10 = 60 min" for the drawer's Sections label; "" with fewer than two timed sections."""
    mins = [c["minutes"] for c in cards if c.get("minutes")]
    if len(mins) < 2:
        return ""
    g = lambda m: f"{m:g}"  # noqa: E731
    return " + ".join(g(m) for m in mins) + f" = {g(round(sum(mins), 1))} min"


def run_drawer_sections(planned, splits: list | None) -> list[dict[str, Any]]:
    """#2103: one card per plan section. With splits (done run) each card also
    carries the single done summary; without (planned run) it is header-only."""
    planned = _with_sections(planned)
    spec = _spec(planned)
    raw = [s for s in (spec.get("sections") or []) if isinstance(s, dict)]
    done = run_section_summaries(planned, splits) if splits else []
    out = []
    for i, sec in enumerate(raw):
        name, target, kind = _section_label(sec)
        card: dict[str, Any] = {"name": name, "target": target, "kind": kind, "done": None,
                                "minutes": _section_minutes(sec)}
        if i < len(done) and done[i]["elapsed_seconds"] > 0:
            d = done[i]
            card["done"] = {
                "elapsed": _fmt_elapsed(d["elapsed_seconds"]), "distance_km": d["distance_km"],
                "avg_pace": d["avg_pace"], "avg_hr": d["avg_hr"], "under_plan": d["under_plan"],
            }
        out.append(card)
    if not raw:  # legacy blocks structure: names only
        for i, s in enumerate(planned_sections(planned)):
            d = done[i] if i < len(done) and done[i]["elapsed_seconds"] > 0 else None
            out.append({"name": s["name"], "target": f"plan {format_duration(s['seconds'] / 60)}", "kind": "", "done": d and {
                "elapsed": _fmt_elapsed(d["elapsed_seconds"]), "distance_km": d["distance_km"], "avg_pace": d["avg_pace"],
                "avg_hr": d["avg_hr"], "under_plan": d["under_plan"]}})
    return out
