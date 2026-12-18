"""Strength session detail read-model (#2062).

Everything the drawer shows comes from here so the page needs one request:
volume, exercises grouped by superset with best e1RM and change vs last time,
the last three loads per lift, and the notes → exercises backfill suggestion.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping, Optional

from backend.services.axis_strength import best_set_e1rm, exercise_sets, parse_reps, set_kg

NOT_AFFECTED = ["Endurance", "Speed", "Economy", "Mobility", "Power/wt", "Durability"]

_LIFT_ALIASES = {
    "dl": "Deadlift", "rdl": "Romanian deadlift", "bp": "Bench press", "ohp": "Overhead press",
    "sq": "Squat", "bs": "Back squat", "fs": "Front squat", "pu": "Pull-up", "pullup": "Pull-up",
}


def set_volume(s: Mapping[str, Any]) -> float:
    """kg × reps for a loaded set; 0 for bodyweight / timed sets."""
    if (s.get("type") or "working") == "warmup":
        return 0.0
    try:
        kg = float(set_kg(s))
    except (TypeError, ValueError):
        return 0.0
    r = parse_reps(s.get("reps"))
    return kg * r if r else 0.0


def total_volume_kg(exercises: Iterable[Any]) -> int:
    return int(round(sum(set_volume(s) for ex in exercises for s in exercise_sets(ex))))


def _ex_get(ex: Any, key: str) -> Any:
    return ex.get(key) if isinstance(ex, Mapping) else getattr(ex, key, None)


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def _load_summary(ex: Any) -> dict[str, Any]:
    sets = [s for s in exercise_sets(ex) if (s.get("type") or "working") != "warmup"]
    loads = []
    for s in sets:
        try:
            loads.append(float(set_kg(s)))
        except (TypeError, ValueError):
            pass
    top_reps = None
    for s_ in sets:
        try:
            if loads and float(set_kg(s_)) == max(loads):
                top_reps = parse_reps(s_.get("reps")) if isinstance(s_, dict) else None
                break
        except (TypeError, ValueError):
            pass
    return {"top_kg": max(loads) if loads else None, "sets": len(sets), "top_reps": top_reps}


def _fmt_kg(v: Optional[float]) -> Optional[float]:
    if v is None:
        return None
    return int(v) if float(v).is_integer() else round(v, 1)


def _set_rows(ex: Any) -> list[dict[str, Any]]:
    rows = []
    for s in exercise_sets(ex):
        kg = set_kg(s)
        try:
            kg = _fmt_kg(float(kg)) if kg is not None else None
        except (TypeError, ValueError):
            kg = None
        rows.append({"reps": s.get("reps"), "kg": kg, "rest": s.get("rest")})
    return rows


def _sets_label(rows: list[dict[str, Any]]) -> str:
    """'3 × 5 × 80 kg' (sets × reps × load); mixed sets list the heaviest."""
    if not rows:
        return "—"
    reps = [r["reps"] for r in rows if r["reps"] is not None]
    kgs = [r["kg"] for r in rows if r["kg"] is not None]
    r_txt = str(reps[0]) if reps and all(x == reps[0] for x in reps) else (
        f"{reps[0]}–{reps[-1]}" if reps else "—")
    out = f"{len(rows)} × {r_txt}"
    if kgs:
        out += f" × {_fmt_kg(max(kgs))} kg"
    return out


def build_exercise_cards(
    exercises: list[Any],
    prior: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Group by superset (section_id) and attach e1RM + change vs the previous session.

    ``prior``: normalised lift name → newest-first list of ``{date, e1rm, top_kg}``.
    """
    cards: list[dict[str, Any]] = []
    for ex in exercises:
        name = str(_ex_get(ex, "name") or "")
        rows = _set_rows(ex)
        e = best_set_e1rm(exercise_sets(ex))
        hist = prior.get(_norm(name)) or []
        last = hist[0]["e1rm"] if hist and hist[0].get("e1rm") is not None else None
        change = round(e - last, 1) if e is not None and last is not None else None
        cards.append({
            "name": name,
            "sets": rows,
            "summary": _sets_label(rows),
            "best_e1rm_kg": round(e, 1) if e is not None else None,
            "change_vs_last_kg": change,
            "last_loads_kg": [h["top_kg"] for h in hist[:3] if h.get("top_kg") is not None],
            "section_id": _ex_get(ex, "section_id"),
            "section_format": _ex_get(ex, "section_format"),
            "pair_label": _ex_get(ex, "pair_label"),
        })
    groups: list[dict[str, Any]] = []
    for c in cards:
        sid = c["section_id"]
        is_ss = (c["section_format"] or "") == "superset" and sid is not None
        if is_ss and groups and groups[-1]["superset"] and groups[-1]["section_id"] == sid:
            groups[-1]["exercises"].append(c)
        else:
            groups.append({"superset": is_ss, "section_id": sid if is_ss else None, "exercises": [c]})
    return groups


def fetch_prior(session, user_id, before_date, workout_id, names: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Per lift, previous sessions (newest first) strictly before this one."""
    from sqlalchemy import or_
    from backend.models import Workout as W, WorkoutExercise as E

    keys = {_norm(n) for n in names if n}
    if not keys:
        return {}
    conds = [E.name.ilike(n) for n in {n.strip() for n in names if n}]
    q = (
        session.query(W.workout_date, E)
        .join(E, E.workout_id == W.id)
        .filter(W.user_id == user_id, W.id != workout_id, W.workout_date <= before_date, or_(*conds))
        .order_by(W.workout_date.desc(), W.created_at.desc())
        .limit(200)
    )
    out: dict[str, list[dict[str, Any]]] = {}
    for d, e in q.all():
        k = _norm(e.name)
        if k not in keys:
            continue
        lst = out.setdefault(k, [])
        if len(lst) >= 3:
            continue
        lst.append({
            "date": d.isoformat(),
            "e1rm": best_set_e1rm(exercise_sets(e)),
            "top_kg": _load_summary(e)["top_kg"],
            "top_reps": _load_summary(e)["top_reps"],
        })
    return out


def last_numbers_for(session, user_id, names: list[str], as_of=None) -> dict[str, dict[str, Any]]:
    """Newest logged top set per exercise name (one query). The one 'last numbers' reader:
    same rows and same top-set rule as the strength drawer's ``fetch_prior`` history."""
    from sqlalchemy import or_
    from backend.models import Workout as W, WorkoutExercise as E

    wanted = {n.strip() for n in names if n and n.strip()}
    if not wanted:
        return {}
    keys = {_norm(n): n for n in wanted}
    q = (
        session.query(W.workout_date, E)
        .join(E, E.workout_id == W.id)
        .filter(W.user_id == user_id, or_(*[E.name.ilike(n) for n in wanted]))
    )
    if as_of is not None:
        q = q.filter(W.workout_date <= as_of)
    q = q.order_by(W.workout_date.desc(), W.created_at.desc()).limit(1500)
    out: dict[str, dict[str, Any]] = {}
    for d, e in q.all():
        k = _norm(e.name)
        if k not in keys or keys[k] in out:
            continue
        summ = _load_summary(e)
        out[keys[k]] = {"date": d.isoformat(), "kg": _fmt_kg(summ["top_kg"]), "reps": summ["top_reps"],
                        "sets": summ["sets"], "e1rm": best_set_e1rm(exercise_sets(e))}
    return out


def prior_for_workouts(session, user_id, workouts: list[Any], names_by_wid: dict) -> dict:
    """``fetch_prior`` for many workouts in ONE query (phone bundle, no query in a loop).

    Returns ``{workout_id: {norm_name: [{date, e1rm, top_kg, top_reps}]}}`` with the same
    rule as ``fetch_prior``: newest first, up to 3 sessions on or before the workout date,
    never the workout itself.
    """
    from sqlalchemy import or_
    from backend.models import Workout as W, WorkoutExercise as E

    all_names = {n.strip() for ns in names_by_wid.values() for n in ns if n}
    if not all_names or not workouts:
        return {}
    q = (
        session.query(W.id, W.workout_date, E)
        .join(E, E.workout_id == W.id)
        .filter(W.user_id == user_id, or_(*[E.name.ilike(n) for n in all_names]))
        .order_by(W.workout_date.desc(), W.created_at.desc())
        .limit(3000)
    )
    rows = [(wid, d, e) for wid, d, e in q.all()]
    out: dict = {}
    for w in workouts:
        keys = {_norm(n) for n in names_by_wid.get(w.id, []) if n}
        per: dict = {}
        for wid, d, e in rows:
            k = _norm(e.name)
            if k not in keys or wid == w.id or d > w.workout_date:
                continue
            lst = per.setdefault(k, [])
            if len(lst) >= 3:
                continue
            summ = _load_summary(e)
            lst.append({"date": d.isoformat(), "e1rm": best_set_e1rm(exercise_sets(e)),
                        "top_kg": summ["top_kg"], "top_reps": summ["top_reps"]})
        out[w.id] = per
    return out


def fitness_signal_block(axis_signal: list[dict[str, Any]]) -> dict[str, Any]:
    """Strength row first (counted + why), then the one-line 'Not affected'."""
    strength = next((r for r in axis_signal or [] if (r.get("axis") or "").lower() == "strength"), None)
    counted = bool(strength and strength.get("status") in ("raised", "lowered", "first", "counted"))
    return {
        "strength": strength,
        "counted": counted,
        "reason": (strength or {}).get("reason") or "No logged lifts matching your anchors.",
        "not_affected": NOT_AFFECTED,
        "not_affected_line": "Not affected: " + ", ".join(NOT_AFFECTED),
    }


def build_detail(session, workout, exercises: list[Any], axis_signal: list[dict[str, Any]], prior: Optional[dict] = None) -> dict[str, Any]:
    names = [str(_ex_get(e, "name") or "") for e in exercises]
    if prior is None:
        prior = fetch_prior(session, workout.user_id, workout.workout_date, workout.id, names)
    history = []
    for n in dict.fromkeys(names):
        loads = [h["top_kg"] for h in prior.get(_norm(n), []) if h.get("top_kg") is not None]
        if loads:
            history.append({"name": n, "last_loads_kg": [_fmt_kg(x) for x in loads[:3]],
                            "dates": [h["date"] for h in prior[_norm(n)][:3]]})
    return {
        "volume_kg": total_volume_kg(exercises),
        "groups": build_exercise_cards(exercises, prior),
        "history": history,
        "signal": fitness_signal_block(axis_signal),
    }


# ── Backfill: notes → exercise names ─────────────────────────────────────────

_NOTE_RE = re.compile(r"\(([^)]*)\)")


def exercises_from_notes(notes: Optional[str]) -> list[str]:
    """'Strength (Lower: DL, Box jump)' → ['Deadlift', 'Box jump'].

    Pure suggestion — the caller pre-fills a form; nothing is written.
    """
    if not notes:
        return []
    m = _NOTE_RE.search(notes)
    body = m.group(1) if m else notes
    if ":" in body:
        body = body.split(":", 1)[1]
    names: list[str] = []
    for part in re.split(r"[,;]", body):
        p = part.strip().strip(".")
        if not p or len(p) > 60:
            continue
        p = _LIFT_ALIASES.get(p.lower(), p)
        if p not in names:
            names.append(p[0].upper() + p[1:])
    return names
