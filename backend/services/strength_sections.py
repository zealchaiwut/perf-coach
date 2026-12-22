"""Strength drawer breakdown (#2104): section cards, merged set chips, tiles.

Pure functions (no DB) except ``fetch_last_three``. Board:
docs/revamp/mocks/v3/StrengthSession.dc.html. The LLM never touches these
numbers; every figure is derived from the logged / planned session JSON.
"""
from __future__ import annotations

import string
from datetime import date
from typing import Any, Optional

from backend.services.axis_strength import best_set_e1rm, exercise_sets, set_kg
from backend.services.strength_detail import total_volume_kg

_BADGE = {
    "warmup": ("WARM-UP", "background:#e3f6dc;color:#2d5e10"),
    "straight": ("STRAIGHT SETS", "background:#0b1530;color:#e4ff52"),
    "superset": ("SUPERSET", "background:#ece8fb;color:#4b2a9a"),
    "circuit": ("CIRCUIT", "background:#ece8fb;color:#4b2a9a"),
    "interval": ("INTERVAL", "background:#fde4e4;color:#8a1c1c"),
    "emom": ("INTERVAL", "background:#fde4e4;color:#8a1c1c"),
    "cooldown": ("COOL-DOWN", "background:#dff0ff;color:#0f4c81"),
}
_LETTERED = ("superset", "circuit", "interval", "emom")


def _n(v) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _g(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else ("%.1f" % v).rstrip("0").rstrip(".")


def _val(s: dict, key: str) -> Optional[float]:
    done = _n(s.get("done_" + key))
    if done is not None:
        return done
    return _n(set_kg(s)) if key == "kg" else _n(s.get(key if key != "time_s" else "time_s"))


def _set_text(s: dict) -> str:
    reps, secs, kg = _val(s, "reps"), _val(s, "time_s"), _val(s, "kg")
    if reps is not None:
        base = _g(reps)
    elif secs is not None:
        base = (_g(round(secs / 60, 1)) + " min") if secs > 90 else (_g(secs) + " s")  # #2131: over 90 s reads as minutes
    else:
        base = "—"
    if s.get("side") == "each":
        base += " /side"
    if kg:
        base += " @ " + _g(kg) + " kg"
    return base


def _under(done: dict, plan: Optional[dict]) -> bool:
    if plan is None:
        return False
    for key in ("reps", "time_s", "kg"):
        p = _n(set_kg(plan)) if key == "kg" else _n(plan.get(key))
        if p is None:
            continue
        d = _val(done, key)
        if d is None or d < p:
            return True
    return False


def _merge(items: list[tuple[str, str]]) -> list[dict]:
    out: list[dict] = []
    i = 0
    while i < len(items):
        j = i
        while j + 1 < len(items) and items[j + 1] == items[i]:
            j += 1
        count = j - i + 1
        text, status = items[i]
        out.append({"text": ("%d × %s" % (count, text)) if count > 1 else text, "status": status})
        i = j + 1
    return out


def _row_chips(done_sets: list, plan_sets: Optional[list]) -> list[dict]:
    items = []
    for i, s in enumerate(done_sets):
        p = plan_sets[i] if plan_sets is not None and i < len(plan_sets) else None
        items.append((_set_text(s), "low" if _under(s, p) else "ok"))
    if plan_sets is not None:
        items += [(_set_text(p), "planned") for p in plan_sets[len(done_sets):]]
    return _merge(items)


def _meta(sec: dict) -> str:
    p = sec.get("params") or {}
    t = sec.get("type")
    if t in ("warmup", "cooldown") and _n(p.get("minutes")):
        return "%s min" % _g(p["minutes"])
    if t in ("superset", "circuit", "interval", "emom") and _n(p.get("rounds")):
        r = int(p["rounds"])
        return "%d round%s" % (r, "" if r == 1 else "s")
    if t == "straight" and _n(p.get("rest_s")):
        s = int(p["rest_s"])
        return "rest %d:%02d" % (s // 60, s % 60)
    if _n(p.get("minutes")):
        return "%s min" % _g(p["minutes"])
    return ""


def _secs(sec: dict) -> list[dict]:
    return [s for s in (sec.get("sections") or []) if isinstance(s, dict)]


def build_sections(logged: dict, plan: Optional[dict]) -> list[dict[str, Any]]:
    """One card per logged section. Chips: ok (as planned), low (under plan), planned (not done)."""
    plan_secs = _secs(plan) if plan else []
    out, letter = [], 0
    for si, sec in enumerate(_secs(logged)):
        psec = plan_secs[si] if si < len(plan_secs) and plan_secs[si].get("type") == sec.get("type") else None
        badge, style = _BADGE.get(sec.get("type"), ("STRAIGHT SETS", _BADGE["straight"][1]))
        lettered = sec.get("type") in _LETTERED
        ch = string.ascii_uppercase[letter % 26] if lettered else ""
        letter += 1 if lettered else 0
        pex = (psec or {}).get("exercises") or []
        rows = []
        for ei, ex in enumerate(sec.get("exercises") or []):
            pe = pex[ei] if ei < len(pex) and (pex[ei].get("name") == ex.get("name")) else None
            plan_sets = [s for s in (pe.get("sets") or []) if isinstance(s, dict)] if pe else (None if psec is None else [])
            done_sets = [s for s in (ex.get("sets") or []) if isinstance(s, dict)]
            rows.append({"label": "%s%d" % (ch, ei + 1), "name": ex.get("name") or "", "chips": _row_chips(done_sets, plan_sets)})
        out.append({"badge": badge, "badgeStyle": style, "name": sec.get("name") or badge.title(), "meta": _meta(sec), "rows": rows})
    return out


def _all_sets(session: Optional[dict]) -> list[dict]:
    return [s for sec in _secs(session or {}) for ex in sec.get("exercises") or [] for s in ex.get("sets") or [] if isinstance(s, dict)]


def _volume(session: Optional[dict]) -> int:
    return total_volume_kg([ex for sec in _secs(session or {}) for ex in sec.get("exercises") or []])


def build_tiles(logged: dict, plan: Optional[dict], duration_seconds, plan_minutes, rpe, tss) -> list[dict[str, str]]:
    done_sets = _all_sets(logged)
    plan_sets = _all_sets(plan) if plan else None
    if not done_sets and plan_sets:
        total, done_n, short = len(plan_sets), None, 0
    elif plan_sets:
        short = sum(
            1 for sec_i, sec in enumerate(_secs(logged)) for ex_i, ex in enumerate(sec.get("exercises") or [])
            for k, s in enumerate(ex.get("sets") or []) if _short_set(plan, sec_i, ex_i, k, s)
        )
        total = len(plan_sets)
        missing = max(0, total - len(done_sets))
        short += missing
        done_n = total - short
    else:
        total = done_n = len(done_sets)
        short = 0
    vol, pvol = _volume(logged), (_volume(plan) if plan else 0)
    plan_rpe = _n((plan or {}).get("target_rpe"))
    return [
        {"label": "Time", "value": ("%d min" % round(duration_seconds / 60)) if duration_seconds else "—",
         "sub": ("plan %d" % round(plan_minutes)) if plan_minutes else ""},
        {"label": "Volume", "value": ("{:,} kg".format(vol)) if vol else "—", "sub": ("plan {:,}".format(pvol)) if pvol else ""},
        {"label": "Sets", "value": ("— of %d" % total if done_n is None else "%d / %d" % (done_n, total)) if total else "—",
         "sub": ("%d short" % short) if short else ""},
        {"label": "RPE", "value": _g(rpe) if rpe else "—", "sub": ("plan " + _g(plan_rpe)) if plan_rpe else ""},
        {"label": "TSS", "value": str(int(round(tss))) if tss is not None else "—", "sub": "time × RPE"},
    ]


def _short_set(plan, si, ei, k, s) -> bool:
    try:
        ps = _secs(plan)[si]["exercises"][ei]["sets"][k]
    except (IndexError, KeyError, TypeError):
        return False
    return _under(s, ps)


def anchor_lift_name(logged: dict) -> Optional[str]:
    """The exercise with the highest estimated 1RM in the session."""
    best, name = None, None
    for sec in _secs(logged):
        for ex in sec.get("exercises") or []:
            e = best_set_e1rm(exercise_sets(ex))
            if e is not None and (best is None or e > best):
                best, name = e, ex.get("name")
    return name


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return "%d %s" % (d.day, d.strftime("%b"))


def format_last_three(name: str, prior: list[dict]) -> Optional[dict]:
    if not name or not prior:
        return None
    parts = ["%s %d×%s @ %s" % (_day(p["date"]), p["sets"], _g(p["reps"]), _g(p["kg"])) for p in prior[:3]]
    return {"title": "Last 3 times · " + name, "line": " · ".join(parts)}


def fetch_last_three(db, user_id, before_date, workout_id, name: str) -> Optional[dict]:
    from backend.models import Workout as W, WorkoutExercise as E

    rows = (
        db.query(W.workout_date, E).join(E, E.workout_id == W.id)
        .filter(W.user_id == user_id, W.id != workout_id, W.workout_date <= before_date, E.name.ilike(name.strip()))
        .order_by(W.workout_date.desc(), W.created_at.desc()).limit(10).all()
    )
    prior = []
    for d, e in rows:
        sets = [s for s in exercise_sets(e) if (s.get("type") or "working") != "warmup"]
        loads = [(_n(set_kg(s)), _n(s.get("reps"))) for s in sets]
        loads = [(k, r) for k, r in loads if k and r]
        if not loads:
            continue
        top = max(loads)
        prior.append({"date": d.isoformat(), "sets": len(sets), "reps": top[1], "kg": top[0]})
        if len(prior) == 3:
            break
    return format_last_three(name, prior)


def build_board(db, workout, logged: Optional[dict], plan: Optional[dict], plan_minutes=None) -> dict[str, Any]:
    """Always returns a board. state: logged (sets exist) | planned (plan only) | empty (neither)."""
    logged = logged if isinstance(logged, dict) else {}
    has_logged = bool(_all_sets(logged))
    anchor = anchor_lift_name(logged) if has_logged else None
    if has_logged:
        sections, state = build_sections(logged, plan), "logged"
    elif plan and _secs(plan):
        import copy

        empty = copy.deepcopy(plan)
        for sec in _secs(empty):
            for ex in sec.get("exercises") or []:
                ex["sets"] = []
        sections, state = build_sections(empty, plan), "planned"
    else:
        sections, state = [], "empty"
    return {
        "state": state,
        "tiles": build_tiles(logged, plan, workout.duration_seconds, plan_minutes, workout.session_effort, workout.tss),
        "sections": sections,
        "last3": fetch_last_three(db, workout.user_id, workout.workout_date, workout.id, anchor) if anchor else None,
    }


def _rx(ex: dict) -> str:
    """Prescription text for a planned exercise: ``3 × 5 @ RPE 7.5`` (sets × reps/hold @ RPE), plus kg when set."""
    sets = [x for x in (ex.get("sets") or []) if isinstance(x, dict)]
    if not sets:
        return ""
    first = sets[0]
    reps, secs, kg, rpe = _n(first.get("reps")), _n(first.get("time_s")), _n(set_kg(first)), _n(first.get("rpe"))
    if reps is not None:
        body = "%d × %s" % (len(sets), _g(reps))
    elif secs is not None:
        body = "%d × %s" % (len(sets), (_g(secs) + " s"))
    else:
        body = "%d sets" % len(sets)
    if kg:
        body += " · " + _g(kg) + " kg"
    if rpe:
        body += " @ RPE " + _g(rpe)
    return body


def planned_strength_sections(p) -> list:
    """Planned strength drawer (#2118, X-4): every section with its type, each exercise with sets × reps @ RPE,
    rest, and the last logged set as a hint. Uses session_v2 when present, else converts the legacy structure;
    never raises."""
    try:
        import copy as _c
        from backend.services import session_schema as _ss

        v2 = p.session_v2 if isinstance(p.session_v2, dict) and p.session_v2.get("sections") else None
        if v2 is None and p.structure:
            v2 = _ss.convert_legacy(p.structure, kind="strength")
        if not v2 or not v2.get("sections"):
            return []
        v2 = _c.deepcopy(v2)
        hints: dict[str, str] = {}
        for sec in (p.structure or {}).get("sections") or []:
            for ex in (sec or {}).get("exercises") or []:
                if isinstance(ex, dict) and ex.get("hint") and ex.get("name"):
                    hints[str(ex["name"])] = str(ex["hint"])
        planned = _c.deepcopy(v2)
        for sec in v2.get("sections") or []:
            for ex in (sec or {}).get("exercises") or []:
                ex["sets"] = []
        out = build_sections(v2, None)
        for sec, psec in zip(out, planned.get("sections") or []):
            rest = _n(((psec or {}).get("params") or {}).get("rest_s"))
            for r, ex in zip(sec["rows"], (psec or {}).get("exercises") or []):
                r["chips"] = []
                r["rx"] = _rx(ex)
                r["rest"] = ("rest %d:%02d" % (int(rest) // 60, int(rest) % 60)) if rest else ""
                r["hint"] = hints.get(ex.get("name")) or ex.get("hint") or ""
        return out
    except Exception:
        return []
