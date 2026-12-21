"""Layer 2 options and edit validation for the AI refinement (#2285 U-1 / U-2).

Pure functions, no DB and no LLM. ``build_options`` lists what layer 2 allows for
a week's draft rows: 2-3 valid variants per slot, the exercise swap lists and the
allowed day moves. ``validate_edit`` checks one typed edit against those options;
a pick must be an offered option, a day swap must keep the hard-day gap and the
quality-before-long rule, an exercise swap must come from the swap list.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

from backend.services import slot_catalog as sc
from backend.services.draft_edits_schema import (
    CONSTRAINT_TYPES, FLAG_AREAS, FLAG_SEVERITIES, FLAG_SOURCES, KIND_FIELDS, REASON_MAX,
)

MAX_OPTIONS = 3
TIMES_OF_DAY = ("morning", "midday", "evening")
ENVIRONMENTS = ("treadmill", "outdoor", "hotel_gym")

# Library swap lists: exercise -> allowed replacements (equipment tag in EQUIPMENT).
EXERCISE_SWAPS: dict[str, tuple[str, ...]] = {
    "Calf raise": ("Hip thrust", "Single-leg glute bridge"),
    "Single-leg calf raise": ("Hip thrust", "Single-leg glute bridge"),
    "Back squat": ("Goblet squat", "Split squat"),
    "Romanian deadlift": ("Hip thrust", "Single-leg RDL"),
    "Split squat": ("Goblet squat", "Step-up"),
    "Dumbbell bench press": ("Push-up",),
    "One-arm dumbbell row": ("Inverted row",),
}
EQUIPMENT = {
    "Hip thrust": "bench", "Goblet squat": "dumbbell", "Single-leg RDL": "dumbbell",
    "Step-up": "bench", "Push-up": "none", "Inverted row": "bar",
    "Single-leg glute bridge": "none", "Split squat": "none",
}


def _d(v: Any) -> Optional[date]:
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def _slot_of(row: dict) -> Optional[str]:
    return ((row.get("session_v2") or {}).get("slot")) or None


def _hard(row: dict) -> bool:
    slot = _slot_of(row)
    if slot not in sc.SLOTS:
        return False
    return sc.is_hard_day(slot, (row.get("session_v2") or {}).get("variant"))


def _hard_gap_ok(dates_hard: list[date], hours: int) -> bool:
    ds = sorted(dates_hard)
    return all(b == a or (b - a).days * 24 >= hours for i, a in enumerate(ds) for b in ds[i + 1:])


def _swap_ok(rows: dict[str, dict], a: date, b: date, hours: int, blocked: set[date]) -> bool:
    if a == b or a in blocked or b in blocked:
        return False
    moved = {}
    for r in rows.values():
        d = _d(r["planned_date"])
        moved[r["id"]] = b if d == a else a if d == b else d
    hard = [moved[r["id"]] for r in rows.values() if _hard(r)]
    if not _hard_gap_ok(hard, hours):
        return False
    long_days = [moved[r["id"]] for r in rows.values() if _slot_of(r) == "long"]
    for r in rows.values():  # no quality the day before the long run
        if _hard(r) and _slot_of(r) != "long" and any(moved[r["id"]] + timedelta(days=1) == ld for ld in long_days):
            return False
    return True


def build_options(rows: list[dict], *, hard_hours: int = 48, blocked: Optional[set] = None,
                  equipment: Optional[set] = None) -> dict[str, Any]:
    """``rows`` are dicts: id, planned_date, session_type, session_v2, status. One pass, no queries."""
    by_id = {str(r["id"]): {**r, "id": str(r["id"])} for r in rows}
    blocked = {_d(x) for x in (blocked or set())}
    equipment = set(equipment) if equipment is not None else None
    slots: dict[str, list[dict]] = {}
    swaps: dict[str, dict[str, list[str]]] = {}
    for rid, r in by_id.items():
        slot = _slot_of(r)
        if slot in sc.SLOTS and slot != "race":
            cur = (r.get("session_v2") or {}).get("variant")
            variants = [v for v in sc.SLOTS[slot]["variants"]]
            if cur in variants:  # current first, then the alternatives
                variants.remove(cur)
                variants.insert(0, cur)
            opts = [{"id": f"{slot}:{v}", "variant": v, "current": v == cur} for v in variants[:MAX_OPTIONS]]
            if len(opts) >= 2:
                slots[rid] = opts
        names = [e.get("name") for sec in ((r.get("session_v2") or {}).get("sections") or [])
                 for e in (sec.get("exercises") or []) if isinstance(e, dict)]
        sw = {n: [t for t in EXERCISE_SWAPS.get(n, ())
                  if equipment is None or EQUIPMENT.get(t, "none") in ("none", *equipment)]
              for n in names if n in EXERCISE_SWAPS}
        sw = {k: v for k, v in sw.items() if v}
        if sw:
            swaps[rid] = sw
    movable = {rid: _d(r["planned_date"]) for rid, r in by_id.items()
               if r.get("status") in (None, "draft") and _slot_of(r) not in (None, "race")}
    days = sorted({d for d in movable.values() if d})
    moves = [{"a": a.isoformat(), "b": b.isoformat()} for i, a in enumerate(days) for b in days[i + 1:]
             if _swap_ok(by_id, a, b, hard_hours, blocked)]
    return {"slots": slots, "swaps": swaps, "day_moves": moves,
            "sessions": {rid: {"date": str(_d(r["planned_date"])), "slot": _slot_of(r)} for rid, r in by_id.items()},
            "week_dates": sorted(d.isoformat() for d in days)}


def validate_edit(edit: dict, options: dict[str, Any], week_start: date) -> Optional[str]:
    """None when the edit is valid, else the reason it is not (kept as invalid_reason)."""
    kind = edit.get("kind")
    if kind not in KIND_FIELDS:
        return f"unknown kind {kind!r}"
    reason = edit.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return "missing reason"
    if len(reason) > REASON_MAX:
        return f"reason longer than {REASON_MAX} characters"
    for f in KIND_FIELDS[kind]:
        if edit.get(f) in (None, ""):
            return f"missing {f}"
    in_week = lambda v: (_d(v) is not None) and week_start <= _d(v) <= week_start + timedelta(days=6)  # noqa: E731
    if kind == "flag":
        if edit["area"] not in FLAG_AREAS:
            return f"area {edit['area']!r} not in the fixed list"
        if edit["severity"] not in FLAG_SEVERITIES:
            return f"severity {edit['severity']!r} not in the fixed list"
        if edit["source"] not in FLAG_SOURCES:
            return f"source {edit['source']!r} not in the fixed list"
    elif kind == "constraint":
        t, v = edit["type"], str(edit["value"])
        if t not in CONSTRAINT_TYPES:
            return f"constraint type {t!r} not in the fixed list"
        if not in_week(edit["day"]):
            return "day is outside the week"
        if t == "max_minutes" and not (v.isdigit() and 10 <= int(v) <= 240):
            return "max_minutes must be 10-240"
        if t == "time_of_day" and v not in TIMES_OF_DAY:
            return "time_of_day not in the fixed list"
        if t == "environment" and v not in ENVIRONMENTS:
            return "environment not in the fixed list"
    elif kind == "pick":
        opts = options["slots"].get(edit["slot_ref"])
        if not opts:
            return "unknown slot_ref"
        if edit["option_id"] not in {o["id"] for o in opts}:
            return "option_id was not offered by layer 2"
    elif kind == "day_swap":
        a, b = _d(edit["a"]), _d(edit["b"])
        if not a or not b or not in_week(a) or not in_week(b):
            return "day outside the week"
        pair = {a.isoformat(), b.isoformat()}
        if not any({m["a"], m["b"]} == pair for m in options["day_moves"]):
            return "swap breaks hard-day gap, quality-before-long, a blocked day or a kept session"
    elif kind == "exercise_swap":
        allowed = options["swaps"].get(edit["session_ref"], {}).get(edit["from"])
        if allowed is None:
            return "exercise is not in the session's swap list"
        if edit["to"] not in allowed:
            return "replacement not in the library swap list or equipment does not fit"
    return None
