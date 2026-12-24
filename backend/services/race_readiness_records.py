"""BB-4 race readiness records: saved the day before a race, completed after it, and compared.

Owner of the stored record and the two-race comparison. Live records are never overwritten by a history
rebuild; records marked ``calculated_later`` are recalculated when history changes (after a merge of duplicates).
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from backend.services import race_readiness_checks as rc
from backend.services import race_warnings as rw

LIVE, LATER = "live", "calculated_later"

# Row key -> (label, kind, "about the same" tolerance). kind: rel = relative share, abs = absolute units.
COMPARE_ROWS = (
    ("fitness", "Fitness", "rel", 0.05),
    ("freshness", "Freshness", "abs", 5.0),
    ("avg_load_4w", "4-week average load", "rel", 0.10),
    ("longest_run_km", "Longest run", "rel", 0.10),
    ("races_8w_count", "Races in the last 8 weeks", "abs", 0.0),
)


def _norm_name(n: Optional[str]) -> str:
    import re

    return re.sub(r"\s*\b(19|20)\d{2}\b", "", str(n or "")).strip().lower()


def build_record(session, user_id, race_obj, today: date, settings: Optional[dict] = None,
                 races: Optional[list[dict]] = None) -> dict[str, Any]:
    """The five checks and their inputs, as of the day before the race."""
    races = races if races is not None else rw.load_races(session, user_id)
    as_of = race_obj.race_date - timedelta(days=1)
    block = rc.build_readiness(session, user_id, race_obj, today, settings)
    metrics = rc.metrics_at(session, user_id, rw.race_dict(race_obj), races, as_of, today)
    return {"as_of": as_of, "checks": block["checks"], "metrics": metrics}


def result_for(session, race_obj) -> Optional[dict[str, Any]]:
    """After the race: result, average heart rate and temperature (from the activity, else the user's field)."""
    from backend.models import Workout

    if not race_obj.actual_time_seconds:
        return None
    w = session.get(Workout, race_obj.workout_id) if race_obj.workout_id else None
    temp = w.temperature_c if w is not None and w.temperature_c is not None else race_obj.result_temperature_c
    return {"actual_time_seconds": int(race_obj.actual_time_seconds),
            "avg_hr": int(w.avg_hr) if w is not None and w.avg_hr else None,
            "temperature_c": float(temp) if temp is not None else None,
            "temperature_source": "activity" if w is not None and w.temperature_c is not None
            else ("user" if race_obj.result_temperature_c is not None else None)}


def save_record(session, user_id, race_obj, today: date, *, source: str, settings: Optional[dict] = None,
                races: Optional[list[dict]] = None):
    """Create or update the record. A live record is only replaced by another live save; a later-calculated
    one is replaced by either."""
    from backend.models import RaceReadinessRecord

    rec = session.query(RaceReadinessRecord).filter(RaceReadinessRecord.race_id == race_obj.id).first()
    if rec is not None and rec.source == LIVE and source == LATER:
        rec.result = result_for(session, race_obj)  # the result may arrive later; the saved checks stay as they were
        session.flush()
        return rec
    data = build_record(session, user_id, race_obj, today, settings, races)
    if rec is None:
        rec = RaceReadinessRecord(user_id=user_id, race_id=race_obj.id, source=source, **{k: data[k] for k in ("as_of", "checks", "metrics")})
        session.add(rec)
    else:
        rec.source, rec.as_of, rec.checks, rec.metrics = source, data["as_of"], data["checks"], data["metrics"]
    rec.result = result_for(session, race_obj)
    session.flush()
    return rec


def save_due_records(session, user_id, today: date, settings: Optional[dict] = None) -> dict[str, int]:
    """Save live records for races whose day before is today (or already passed with no record is history: calculated later),
    and finish the result of any record whose race now has a result."""
    from backend.models import Race, RaceReadinessRecord

    races = rw.load_races(session, user_id)
    have = {r.race_id: r for r in session.query(RaceReadinessRecord).filter(RaceReadinessRecord.user_id == user_id).all()}
    live = later = results = 0
    for race in session.query(Race).filter(Race.user_id == user_id, Race.race_type == "race", Race.status != "abandoned").all():
        as_of = race.race_date - timedelta(days=1)
        rec = have.get(race.id)
        if rec is None:
            if as_of == today:
                save_record(session, user_id, race, today, source=LIVE, settings=settings, races=races)
                live += 1
            elif as_of < today:
                save_record(session, user_id, race, today, source=LATER, settings=settings, races=races)
                later += 1
        elif race.actual_time_seconds and rec.result is None:
            rec.result = result_for(session, race)
            results += 1
    session.flush()
    return {"live": live, "calculated_later": later, "results": results}


def recalc_later_records(session, user_id, today: date) -> int:
    """After history changes (BB-1 merge of duplicates): rebuild records calculated later. Live records stay."""
    from backend.models import Race, RaceReadinessRecord

    races = rw.load_races(session, user_id)
    n = 0
    for rec in session.query(RaceReadinessRecord).filter(RaceReadinessRecord.user_id == user_id, RaceReadinessRecord.source == LATER).all():
        race = session.get(Race, rec.race_id)
        if race is None:
            continue
        data = build_record(session, user_id, race, today, None, races)
        rec.as_of, rec.checks, rec.metrics = data["as_of"], data["checks"], data["metrics"]
        rec.result = result_for(session, race)
        n += 1
    session.flush()
    return n


def record_dict(rec, race) -> dict[str, Any]:
    return {"race_id": str(race.id), "name": race.name, "date": race.race_date.isoformat(), "distance_km": float(race.distance_km) if race.distance_km is not None else None,
            "source": rec.source, "calculated_later": rec.source == LATER, "as_of": rec.as_of.isoformat(),
            "checks": rec.checks, "metrics": rec.metrics, "result": rec.result}


# ── Compare two races ────────────────────────────────────────────────────────

def default_comparison_race(races: list[dict], race: dict) -> Optional[dict]:
    """The same race name last year, else the last race of a similar distance before it."""
    rd = rw._d(race["race_date"])
    key = _norm_name(race["name"])
    same = [r for r in races if r["id"] != race["id"] and key and _norm_name(r["name"]) == key and rw._d(r["race_date"]) < rd]
    if same:
        year_ago = [r for r in same if abs((rd - rw._d(r["race_date"])).days - 365) <= 45]
        return max(year_ago or same, key=lambda r: rw._d(r["race_date"]))
    return rc.reference_race(races, race)


def _about_same(a, b, kind, tol) -> Optional[bool]:
    if a is None or b is None:
        return None
    a, b = float(a), float(b)
    if kind == "abs":
        return abs(a - b) <= tol
    return abs(a - b) <= tol * max(abs(a), abs(b), 1e-9)


def _diff_size(a, b, kind) -> float:
    a, b = float(a), float(b)
    return abs(a - b) / max(abs(a), abs(b), 1.0) if kind == "rel" else abs(a - b)


def compare_records(a: dict, b: dict) -> dict[str, Any]:
    """Rows for two record dicts (``a`` = this race, ``b`` = the earlier one). The summary names the biggest
    difference on record and never claims a cause."""
    rows, best = [], None
    for key, label, kind, tol in COMPARE_ROWS:
        va, vb = a["metrics"].get(key), b["metrics"].get(key)
        same = _about_same(va, vb, kind, tol)
        rows.append({"key": key, "label": label, "a": va, "b": vb, "same": same, "verdict": None if same is None else ("about the same" if same else "different")})
        if same is False:
            # Relative rows and absolute rows are ranked on a common 0..1 scale: share of the larger value.
            size = abs(float(va) - float(vb)) / max(abs(float(va)), abs(float(vb)), 1.0)
            if best is None or size > best[0]:
                best = (size, label, va, vb)
    ra, rb = a.get("result") or {}, b.get("result") or {}
    for k, label in (("avg_hr", "Average heart rate"), ("temperature_c", "Temperature")):
        va, vb = ra.get(k), rb.get(k)
        rows.append({"key": k, "label": label, "a": va, "b": vb, "same": None if va is None or vb is None else abs(va - vb) <= (3 if k == "avg_hr" else 3.0),
                     "verdict": None if va is None or vb is None else ("about the same" if abs(va - vb) <= 3 else "different")})
    if best is None:
        summary = "On record the two races look about the same."
    else:
        _, label, va, vb = best
        summary = f"The biggest difference on record is {label.lower()}: {va:g} against {vb:g}."
    return {"rows": rows, "summary": summary, "biggest": best[1] if best else None}


def compare(session, user_id, race_obj, other_id: Optional[str], today: date) -> dict[str, Any]:
    from backend.models import Race, RaceReadinessRecord

    races = rw.load_races(session, user_id)
    race = rw.race_dict(race_obj)
    if other_id:
        other = session.get(Race, uuid.UUID(other_id))
        if other is None or other.user_id != user_id or other.id == race_obj.id:
            return {"error": "race not found"}
    else:
        o = default_comparison_race(races, race)
        other = session.get(Race, uuid.UUID(o["id"])) if o else None
    if other is None:
        return {"this": None, "other": None, "rows": [], "summary": "No earlier race to compare with.", "biggest": None}
    out = []
    for r in (race_obj, other):
        rec = session.query(RaceReadinessRecord).filter(RaceReadinessRecord.race_id == r.id).first()
        if rec is None:
            rec = save_record(session, user_id, r, today, source=LATER, races=races)
        out.append(record_dict(rec, r))
    return {"this": out[0], "other": out[1], **compare_records(out[0], out[1])}
