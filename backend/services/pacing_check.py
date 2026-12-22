"""After-race pacing check (W-2). Reads WorkoutSplit rows (the splits owner) and the race's
pacing plan (pacing_plan owner). All rules and numbers live here; the UI only formats."""
from __future__ import annotations

import re
import uuid
from typing import Any, Optional

FADE_SLOW_PCT = 10.0      # km counts as "faded" when >10% slower than the cap-window average
WALK_SWING_PCT = 15.0     # pace swing vs BOTH neighbours that suggests a walk break
DEFAULT_CAP_KM = 5.0


def _fmt_pace(sec: Optional[float]) -> str:
    if not sec:
        return ""
    s = int(round(sec))
    return f"{s // 60}:{s % 60:02d}"


def _km_rows(splits) -> list[dict]:
    rows = []
    for i, s in enumerate(sorted(splits, key=lambda x: x.split_index)):
        dist = float(s.distance_km or 0)
        secs = s.moving_time_seconds or s.duration_seconds or 0
        if dist <= 0 or secs <= 0:
            continue
        rows.append({"km": len(rows) + 1, "dist": dist, "secs": secs, "pace": secs / dist,
                     "hr": s.avg_hr, "power": s.avg_power, "cadence": s.cadence_spm})
    return rows


def _avg(rows, key) -> Optional[float]:
    vals = [r[key] for r in rows if r.get(key)]
    return round(sum(vals) / len(vals)) if vals else None


def _pace(rows) -> Optional[float]:
    d = sum(r["dist"] for r in rows)
    return round(sum(r["secs"] for r in rows) / d, 1) if d else None


def _pct(a: Optional[float], b: Optional[float]) -> Optional[float]:
    """% by which a is larger than b."""
    if not a or not b:
        return None
    return round((a / b - 1) * 100, 1)


def analyze(rows: list[dict], plan: Optional[dict]) -> dict[str, Any]:
    """Pure analysis over per-km rows (see _km_rows)."""
    if len(rows) < 2:
        return {"available": False, "reason": "not enough splits"}
    plan = plan or {}
    cap_km = float(plan.get("cap_km") or DEFAULT_CAP_KM)
    cum, cap_rows, rest = 0.0, [], []
    for r in rows:
        (cap_rows if cum < cap_km - 1e-6 else rest).append(r)
        cum += r["dist"]
    if not rest:  # shorter than the cap window: compare halves instead
        half = len(rows) // 2
        cap_rows, rest = rows[:half], rows[half:]
    out: dict[str, Any] = {"available": True, "cap_km": cap_km, "km_count": len(rows)}
    cap_pace, rest_pace = _pace(cap_rows), _pace(rest)
    out["start_vs_rest"] = {
        "cap": {"pace": cap_pace, "power": _avg(cap_rows, "power"), "hr": _avg(cap_rows, "hr")},
        "rest": {"pace": rest_pace, "power": _avg(rest, "power"), "hr": _avg(rest, "hr")},
        "pace_faster_pct": -_pct(cap_pace, rest_pace) if cap_pace and rest_pace else None,
    }
    # vs plan
    t, v = plan.get("cap_type"), plan.get("cap_value")
    vs_plan = None
    if t and v:
        if t == "pace" and cap_pace:
            vs_plan = {"type": t, "plan": v, "actual": cap_pace, "faster_pct": round((v / cap_pace - 1) * 100, 1)}
        elif t == "hr" and _avg(cap_rows, "hr"):
            vs_plan = {"type": t, "plan": v, "actual": _avg(cap_rows, "hr"), "over": _avg(cap_rows, "hr") - v}
        elif t == "power" and _avg(cap_rows, "power"):
            vs_plan = {"type": t, "plan": v, "actual": _avg(cap_rows, "power"), "over": _avg(cap_rows, "power") - v}
    out["vs_plan"] = vs_plan
    # fade
    h = len(rows) // 2
    first, second = rows[:h], rows[len(rows) - h:]
    fade_pct = _pct(_pace(second), _pace(first))
    ref = cap_pace
    fade_km = next((r["km"] for r in rest if ref and r["pace"] > ref * (1 + FADE_SLOW_PCT / 100)), None)
    out["fade"] = {"second_vs_first_pct": fade_pct, "first_slow_km": fade_km}
    # cap breaches
    breaches = []
    if t and v:
        for r in cap_rows:
            if (t == "pace" and r["pace"] < v) or (t == "hr" and r["hr"] and r["hr"] > v) \
                    or (t == "power" and r["power"] and r["power"] > v):
                breaches.append(r["km"])
    hr_rows = [r for r in cap_rows if r["hr"]]
    peak = max(hr_rows, key=lambda r: r["hr"]) if hr_rows else None
    out["cap_breaches"] = {"km": breaches, "peak_hr": peak["hr"] if peak else None,
                           "peak_hr_km": peak["km"] if peak else None}
    # likely walk breaks: slower than both neighbours by >15% and cadence dips (when present)
    walks = []
    for i in range(1, len(rows) - 1):
        p, a, b = rows[i], rows[i - 1], rows[i + 1]
        if p["pace"] > a["pace"] * (1 + WALK_SWING_PCT / 100) and p["pace"] > b["pace"] * (1 + WALK_SWING_PCT / 100):
            c = [x["cadence"] for x in (p, a, b)]
            if all(c) and not (p["cadence"] < min(a["cadence"], b["cadence"])):
                continue
            walks.append(p["km"])
    out["walk_breaks"] = walks
    out["verdict"] = verdict(out)
    out["chart"] = {"cap": cap_pace, "rest": rest_pace,
                    "per_km": [{"km": r["km"], "pace": round(r["pace"], 1), "hr": r["hr"]} for r in rows]}
    return out


def verdict(a: dict) -> str:
    parts = []
    vp = a.get("vs_plan")
    if vp and vp["type"] == "pace" and vp["faster_pct"] is not None:
        f = vp["faster_pct"]
        if abs(f) >= 1:
            parts.append(f"Started {abs(round(f))}% {'faster' if f > 0 else 'slower'} than plan")
    br = a["cap_breaches"]
    if vp and vp["type"] == "hr" and br["km"] and br["peak_hr"]:
        parts.append(f"HR {br['peak_hr']} at km {br['peak_hr_km']} over the {vp['plan']} cap")
    elif vp and vp["type"] == "power" and br["km"]:
        parts.append(f"power {vp['actual']} W over the {vp['plan']} W cap")
    elif br["peak_hr"] and br["km"]:
        parts.append(f"HR {br['peak_hr']} at km {br['peak_hr_km']}")
    f = a["fade"]
    if f["second_vs_first_pct"] is not None and f["second_vs_first_pct"] >= 3:
        s = f"faded {round(f['second_vs_first_pct'])}%"
        if f["first_slow_km"]:
            s += f" from km {f['first_slow_km']}"
        parts.append(s)
    if a["walk_breaks"]:
        parts.append("likely walk breaks at km " + ", ".join(str(k) for k in a["walk_breaks"]))
    if not parts:
        return "Even pacing, no cap breaches."
    s = ", ".join(parts)
    return s[0].upper() + s[1:] + "."


def _norm_name(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\d\W_]+", " ", (name or "").lower())).strip()


def _find_prior(session, race):
    from backend.models import Race
    rows = session.query(Race).filter(
        Race.user_id == race.user_id, Race.id != race.id, Race.race_date < race.race_date,
        Race.workout_id.isnot(None)).order_by(Race.race_date.desc()).all()
    n = _norm_name(race.name)
    for r in rows:
        same_name = n and _norm_name(r.name) == n
        same_day = (r.race_date.month, r.race_date.day) == (race.race_date.month, race.race_date.day) \
            and race.distance_km and r.distance_km and abs(float(r.distance_km) - float(race.distance_km)) < 1
        if same_name or same_day:
            return r
    return None


def _splits(session, workout_id):
    from backend.models import WorkoutSplit
    return session.query(WorkoutSplit).filter(WorkoutSplit.workout_id == workout_id).all()


def pacing_check(session, workout_id, race=None) -> dict[str, Any]:
    """Pacing check for one race workout. ``race`` is looked up from workout_id when omitted."""
    from backend.models import Race, Workout
    if isinstance(workout_id, str):
        workout_id = uuid.UUID(workout_id)
    if race is None:
        race = session.query(Race).filter(Race.workout_id == workout_id).first()
    plan = getattr(race, "pacing_plan", None) if race else None
    rows = _km_rows(_splits(session, workout_id))
    out = analyze(rows, plan)
    out["workout_id"] = str(workout_id)
    out["has_plan"] = bool(plan)
    out["comparison"] = None
    if race is not None and out.get("available"):
        prior = _find_prior(session, race)
        if prior is not None:
            prows = _km_rows(_splits(session, prior.workout_id))
            if len(prows) >= 2:
                pa = analyze(prows, prior.pacing_plan)
                cur_t = sum(r["secs"] for r in rows)
                pri_t = sum(r["secs"] for r in prows)
                out["comparison"] = {
                    "race_id": str(prior.id), "name": prior.name, "date": prior.race_date.isoformat(),
                    "finish_seconds": pri_t, "this_finish_seconds": cur_t,
                    "finish_delta_seconds": cur_t - pri_t,
                    "fade_pct": pa["fade"]["second_vs_first_pct"],
                    "cap_pace": pa["start_vs_rest"]["cap"]["pace"],
                    "rest_pace": pa["start_vs_rest"]["rest"]["pace"],
                    "chart": pa["chart"],
                }
    return out
