"""#2322 Run sessions: one lean stored shape, everything else derived when the session is read.

A stored run section carries only what the athlete or the plan decides:
``name``, ``kind`` (warmup | main | cooldown | reps), ``zone`` (easy | steady | tempo | threshold |
race_pace | hard), ``params.minutes`` or ``params.distance_km``, and for reps ``params.rounds`` (count),
``params.work_s`` or ``params.work_m`` (work), ``params.rest_s`` (recovery) and ``recovery_kind``
(jog | walk | stand). ``type`` stays beside ``kind`` (warmup | run_main | interval | cooldown) so every
reader of the section type keeps working.

Pace range, power range, distance from minutes and the chip text are derived here, from the athlete's
CURRENT thresholds (race_pace from the goal race pace). Nothing derived is stored, so a threshold change
updates every future session on its next read. Pure functions plus one small loader (``load_ctx``).
"""
from __future__ import annotations

import copy
from typing import Any, Optional

RUN_KINDS = ("warmup", "main", "cooldown", "reps")
RUN_ZONES = ("easy", "steady", "tempo", "threshold", "race_pace", "hard")
RECOVERY_KINDS = ("jog", "walk", "stand")
KIND_TO_TYPE = {"warmup": "warmup", "main": "run_main", "cooldown": "cooldown", "reps": "interval"}
TYPE_TO_KIND = {v: k for k, v in KIND_TO_TYPE.items()}
RUN_TYPES = tuple(KIND_TO_TYPE.values())
# Derived or duplicated numbers that are never stored on a run section.
DROP_PARAMS = ("pace_target", "power_target")
RACE_PACE_BAND_S = 5  # race pace range = goal pace ± 5 s/km (#2326)

_ZONE_ALIAS = {"vo2": "hard"}
_SLOT_CHIP = {"long": "Long", "intervals": "Intervals", "threshold": "Tempo", "race_pace": "Race pace",
              "easy": "Easy"}
_ZONE_CHIP = {"easy": "Easy", "steady": "Steady", "tempo": "Tempo", "threshold": "Threshold",
              "race_pace": "Race pace", "hard": "Intervals"}
_BOOKEND_CHIP = {"warmup": "Warm-up", "cooldown": "Cool-down", "reps": "Reps"}
_SLOT_ZONE = {"threshold": "threshold", "intervals": "hard", "race_pace": "race_pace", "long": "steady",
              "easy": "easy"}
_SUB_ZONE = {"tempo": "tempo", "threshold": "threshold", "interval": "hard", "intervals": "hard",
             "sharpener": "hard", "hills": "hard", "fartlek": "tempo"}


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def canon_zone(zone: Any) -> Optional[str]:
    z = _ZONE_ALIAS.get(str(zone or "").lower(), str(zone or "").lower())
    return z if z in RUN_ZONES else None


def is_run_section(sec: Any) -> bool:
    return isinstance(sec, dict) and sec.get("type") in RUN_TYPES


def default_zone(kind: str, slot: Optional[str] = None, subtype: Optional[str] = None) -> str:
    if kind in ("warmup", "cooldown"):
        return "easy"
    return _SLOT_ZONE.get(slot or "") or _SUB_ZONE.get(str(subtype or "").lower()) or (
        "hard" if kind == "reps" else "easy")


# ── lean shape ───────────────────────────────────────────────────────────────

def lean_section(sec: dict, *, slot: Optional[str] = None, subtype: Optional[str] = None,
                 thr_pace: Optional[float] = None) -> dict:
    """The stored shape of one run section. Idempotent. ``thr_pace`` (s/km) lets a legacy pace_target
    pick a zone when the section carries no zone of its own."""
    from backend.services.lap_classify import zone_for
    from backend.services.session_schema import _parse_pace

    kind = sec.get("kind") if sec.get("kind") in RUN_KINDS else TYPE_TO_KIND.get(sec.get("type"), "main")
    p = dict(sec.get("params") or {})
    tgt = sec.get("target") if isinstance(sec.get("target"), dict) else {}
    zone = canon_zone(sec.get("zone")) or canon_zone(tgt.get("zone"))
    pace = _parse_pace(p.get("pace_target"))
    if not zone and pace and thr_pace:
        zone = canon_zone(zone_for(thr_pace / pace))
    zone = zone or default_zone(kind, slot, subtype)
    for k in DROP_PARAMS:
        p.pop(k, None)
    if kind == "reps":
        # distance per rep (legacy rep sections stored km per rep) becomes work in metres
        if _num(p.get("distance_km")) and not _num(p.get("work_m")) and not _num(p.get("work_s")):
            p["work_m"] = round(p["distance_km"] * 1000)
        p.pop("distance_km", None)
        p.pop("minutes", None)  # total minutes are derived from rounds × work + recoveries
        p.pop("recovery_kind", None)
    elif _num(p.get("minutes")) and p["minutes"] > 0 and _num(p.get("distance_km")) and p["distance_km"] > 0:
        # both present (legacy rows, or a payload carrying the read-time values): the typed one is stored and
        # the other is worked out on read. The editor sends only the typed one; with both, minutes win
        # (the old behaviour), but a km-only section keeps its km (#2348).
        p.pop("distance_km", None)
    out: dict[str, Any] = {"type": KIND_TO_TYPE[kind], "name": sec.get("name") or _BOOKEND_CHIP.get(kind, "Main"),
                           "kind": kind, "zone": zone, "params": p}
    if kind == "reps":
        out["recovery_kind"] = sec.get("recovery_kind") if sec.get("recovery_kind") in RECOVERY_KINDS else "jog"
    return out


def lean_session(v2: Any, *, thr_pace: Optional[float] = None) -> Any:
    """Copy of a run session with every run section lean. Strength / non-run sessions are returned as is."""
    if not isinstance(v2, dict) or v2.get("kind") != "run" or not isinstance(v2.get("sections"), list):
        return v2
    out = copy.deepcopy(v2)
    slot = out.get("slot")
    sub = out.get("run_subtype") or out.get("variant")
    out["sections"] = [lean_section(s, slot=slot, subtype=sub, thr_pace=thr_pace) if is_run_section(s) else s
                       for s in out["sections"]]
    return out


def is_lean(v2: Any) -> bool:
    if not isinstance(v2, dict) or v2.get("kind") != "run":
        return True
    for s in v2.get("sections") or []:
        if not is_run_section(s):
            continue
        if "target" in s or not s.get("kind") or not s.get("zone"):
            return False
        if any(k in (s.get("params") or {}) for k in DROP_PARAMS):
            return False
    return True


# ── read-time derivation ─────────────────────────────────────────────────────

def load_ctx(db, user_id) -> dict[str, Any]:
    """Current thresholds + zones + goal race pace for one user. Always fresh (no cache): a threshold
    change must show on the next read."""
    from backend.models import Race, UserPreferences
    from backend.services.athlete_profile import build_zones, goal_pace_from_race
    from backend.utils.time import today_bangkok

    try:
        prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
        cp = getattr(prefs, "ftp_w", None)
        pace = getattr(prefs, "threshold_pace_seconds_per_km", None)
        race = (db.query(Race).filter(Race.user_id == user_id, Race.priority == "A",
                                      Race.race_date >= today_bangkok(), Race.status == "planned")
                .order_by(Race.race_date.asc()).first())
    except Exception:  # a card never fails on a lookup: no thresholds, no ranges
        cp = pace = race = None
    zones = build_zones(cp, pace)
    return {"thresholds": {"cp": {"value": cp}, "threshold_pace": {"value": pace}},
            "zones": zones, "goal_pace": goal_pace_from_race(race),
            "avg_paces": average_zone_paces(db, user_id, zones)}


# ── one owner of minutes <-> km: the pace of a zone (#2348) ──────────────────

AVG_PACE_WEEKS = 8
AVG_PACE_MIN_RUNS = 3
AVG_PACE_MIN_SECONDS = 3600
_EXCLUDED_SUBTYPES = ("race", "trail")


def average_zone_paces(db, user_id, zones: dict, today=None) -> dict[str, dict[str, Any]]:
    """The athlete's own average pace per zone over the last 8 weeks, weighted by time (total time / total
    distance), from the laps of their runs. Races, treadmill (incline / flat-equivalent) and trail runs do
    not count. A zone needs >= 3 runs or >= 60 min, else it is absent (the caller uses the range middle).
    Never raises: a lookup failure means no averages."""
    from datetime import timedelta

    from backend.models import Workout, WorkoutSplit
    from backend.utils.time import today_bangkok

    try:
        since = (today or today_bangkok()) - timedelta(weeks=AVG_PACE_WEEKS)
        rows = [(sp.workout_id, sp.intensity_band, sp.distance_km, sp.duration_seconds, sp.moving_time_seconds,
                 w.run_subtype, w.workout_type, w.flat_equivalent_pace)
                for sp, w in (db.query(WorkoutSplit, Workout).join(Workout, Workout.id == WorkoutSplit.workout_id)
                              .filter(Workout.user_id == user_id, Workout.workout_date >= since).all())]
    except Exception:
        return {}
    agg: dict[str, dict[str, Any]] = {}
    for wid, band, km, dur, mov, sub, wtype, flat in rows:
        zone = canon_zone(band)
        if not zone or zone == "race_pace" or (sub or "") in _EXCLUDED_SUBTYPES or (wtype or "").lower() in (
                "race", "trail", "trail_run") or flat is not None:
            continue
        secs = mov or dur
        if not km or not secs or float(km) <= 0:
            continue
        a = agg.setdefault(zone, {"s": 0.0, "km": 0.0, "runs": set()})
        a["s"] += float(secs)
        a["km"] += float(km)
        a["runs"].add(wid)
    out: dict[str, dict[str, Any]] = {}
    for zone, a in agg.items():
        if len(a["runs"]) < AVG_PACE_MIN_RUNS and a["s"] < AVG_PACE_MIN_SECONDS:
            continue
        out[zone] = {"pace": a["s"] / a["km"], "runs": len(a["runs"]), "seconds": round(a["s"])}
    return out


def zone_pace(zone: str, ctx: Optional[dict] = None, thr_pace: Optional[float] = None) -> tuple[Optional[float], str]:
    """(s/km, source) used to turn minutes into km and back, everywhere. Source is ``race`` (goal race
    pace), ``average`` (own average, clamped into the zone range) or ``middle`` (middle of the range).
    ``ctx`` is ``load_ctx``; with only ``thr_pace`` the range middle is used. (None, "none") when unknown."""
    from backend.services.session_builder import zone_ratios

    ctx = ctx or {}
    if zone == "race_pace":
        goal = (ctx.get("goal_pace") or {}).get("pace_s_per_km")
        if goal:
            return float(goal), "race"
    z = "hard" if zone == "race_pace" else zone
    thr = thr_pace or ((ctx.get("thresholds") or {}).get("threshold_pace") or {}).get("value")
    if not thr:
        return None, "none"
    _lo, mid, _hi = zone_ratios(z)
    avg = (ctx.get("avg_paces") or {}).get(zone)
    if avg and avg.get("pace"):
        rng = ((ctx.get("zones") or {}).get(z) or {}).get("pace") or {}
        fast, slow = rng.get("fast_s_per_km"), rng.get("slow_s_per_km")
        p = float(avg["pace"])
        if fast:
            p = max(p, float(fast))
        if slow:
            p = min(p, float(slow))
        return p, "average"
    return thr / mid, "middle"


def pace_note(zone: str, pace: Optional[float], source: str) -> Optional[str]:
    """The line under a section: the pace used and where it comes from."""
    if not pace:
        return None
    label = "race" if zone == "race_pace" else zone
    where = {"race": "your goal race pace", "average": f"your average {label} pace, last {AVG_PACE_WEEKS} weeks",
             "middle": f"middle of your {label} range"}[source]
    return f"{_fmt(pace)}/km · {where}"


def _fmt(s: Optional[float]) -> Optional[str]:
    from backend.services.session_builder import fmt_pace
    return fmt_pace(s)


def zone_view(zone: str, ctx: dict) -> dict[str, Any]:
    """{pace, power, pace_text, power_text} for a zone. race_pace comes from the goal race pace."""
    from backend.services.session_builder import zone_target

    th = ctx.get("thresholds") or {}
    if zone != "race_pace":
        t = zone_target(zone, th, ctx.get("zones"))
        return {k: t.get(k) for k in ("pace", "power", "pace_text", "power_text")}
    goal = ((ctx.get("goal_pace") or {}).get("pace_s_per_km"))
    thr = (th.get("threshold_pace") or {}).get("value")
    cp = (th.get("cp") or {}).get("value")
    out: dict[str, Any] = {"pace": None, "power": None, "pace_text": None, "power_text": None}
    if not goal:
        return out
    slow, fast = goal + RACE_PACE_BAND_S, goal - RACE_PACE_BAND_S
    out["pace"] = {"slow_s_per_km": round(slow), "fast_s_per_km": round(fast), "mid_s_per_km": round(goal)}
    out["pace_text"] = f"{_fmt(fast)}–{_fmt(slow)}/km"
    if cp and thr:
        lo, hi, mid = thr / slow, thr / fast, thr / goal
        out["power"] = {"min_w": round(cp * lo), "max_w": round(cp * hi), "mid_w": round(cp * mid)}
        out["power_text"] = f"{round(cp * lo)}–{round(cp * hi)} W"
    return out


def section_chip(sec: dict, slot: Optional[str] = None) -> str:
    kind = sec.get("kind") or TYPE_TO_KIND.get(sec.get("type"), "main")
    if kind in _BOOKEND_CHIP:
        return _BOOKEND_CHIP[kind]
    zone = canon_zone(sec.get("zone")) or "easy"
    return f"Main · {_SLOT_CHIP.get(slot or '') or _ZONE_CHIP[zone]}"


def derive_section(sec: dict, ctx: dict, slot: Optional[str] = None) -> dict[str, Any]:
    """Everything derived for one run section (never stored)."""
    lean = lean_section(sec, slot=slot)
    zone, kind, p = lean["zone"], lean["kind"], lean["params"]
    zv = zone_view(zone, ctx)
    mid, src = zone_pace(zone, ctx)
    easy_mid = zone_pace("easy", ctx)[0]
    out: dict[str, Any] = {"chip": section_chip(lean, slot), "kind": kind, "zone": zone,
                           "pace_text": zv["pace_text"], "power_text": zv["power_text"],
                           "pace": zv["pace"], "power": zv["power"], "km": None, "minutes": None,
                           "pace_used": round(mid) if mid else None, "pace_source": src,
                           "pace_note": pace_note(zone, mid, src), "work_s": None, "work_m": None}
    if kind == "reps":
        n = int(p["rounds"]) if _num(p.get("rounds")) and p["rounds"] >= 1 else 1
        rest = float(p["rest_s"]) if _num(p.get("rest_s")) else 0.0
        if _num(p.get("work_s")):
            work_s = float(p["work_s"])
            if mid:
                out["work_m"] = round(work_s / mid * 1000.0)  # the worked-out one, shown as AUTO (#2348)
        elif _num(p.get("work_m")) and mid:
            work_s = p["work_m"] / 1000.0 * mid
            out["work_s"] = round(work_s)
        else:
            work_s = None
        if work_s is not None:
            out["minutes"] = round((n * work_s + (n - 1) * rest) / 60.0, 1)
        if mid and work_s is not None:
            km = n * work_s / mid
            if easy_mid and rest and lean.get("recovery_kind") == "jog":
                km += (n - 1) * rest / easy_mid
            out["km"] = round(km, 2)
        elif _num(p.get("work_m")):
            out["km"] = round(n * p["work_m"] / 1000.0, 2)
    elif _num(p.get("minutes")) and p["minutes"] > 0:
        out["minutes"] = float(p["minutes"])
        out["km"] = round(p["minutes"] * 60 / mid, 2) if mid else None
    elif _num(p.get("distance_km")) and p["distance_km"] > 0:
        out["km"] = float(p["distance_km"])
        out["minutes"] = round(p["distance_km"] * mid / 60.0, 1) if mid else None
    return out


def derive_session(v2: Any, ctx: dict) -> Optional[dict[str, Any]]:
    """{sections: [derived…], km, minutes} for a run session, else None."""
    if not isinstance(v2, dict) or v2.get("kind") != "run":
        return None
    slot = v2.get("slot")
    rows = [derive_section(s, ctx, slot) if is_run_section(s) else {} for s in v2.get("sections") or []]
    kms = [r["km"] for r in rows if r.get("km") is not None]
    mins = [r["minutes"] for r in rows if r.get("minutes") is not None]
    return {"sections": rows, "km": round(sum(kms), 1) if kms else None,
            "minutes": round(sum(mins)) if mins else None}


def section_seconds(sec: dict, thr_pace: Optional[float] = None, ctx: Optional[dict] = None) -> float:
    """Seconds of one lean run section, for the duration estimate. Km / metres are converted at the
    zone's pace from ``zone_pace`` (5:00/km when no threshold is known)."""
    lean = lean_section(sec)
    p = lean["params"]
    pace = zone_pace(lean["zone"], ctx, thr_pace)[0] or 300.0
    if lean["kind"] != "reps":
        if _num(p.get("minutes")):
            return p["minutes"] * 60.0
        if _num(p.get("distance_km")) and p["distance_km"] > 0:
            return p["distance_km"] * pace
        return 0.0
    n = int(p["rounds"]) if _num(p.get("rounds")) and p["rounds"] >= 1 else 1
    if _num(p.get("work_s")):
        work = float(p["work_s"])
    elif _num(p.get("work_m")):
        work = p["work_m"] / 1000.0 * pace
    else:
        work = 0.0
    return n * work + (n - 1) * (float(p["rest_s"]) if _num(p.get("rest_s")) else 0.0)


def zone_ratio_mid(zone: str) -> float:
    from backend.services.week_slots import band_ratio
    return band_ratio("hard" if zone == "race_pace" else zone)


# ── migration: rewrite stored run sessions to the lean shape ─────────────────

MIGRATION_MARK = "y1_2322"


def rewrite_planned_runs(db, *, dry_run: bool = False) -> dict[str, Any]:
    """Rewrite every planned / draft run session (``session_v2`` and its mirrored ``structure``) to the lean
    shape. Done workouts are never touched (this reads ``planned_sessions`` only). Idempotent: a lean row is
    skipped. ``lean_from`` keeps nothing derived; the legacy zone is recovered from the stored pace_target
    against the athlete's threshold pace when the section had no zone."""
    from backend.models import PlannedSession, UserPreferences

    thr: dict[Any, Optional[float]] = {}

    def thr_for(uid) -> Optional[float]:
        if uid not in thr:
            p = db.query(UserPreferences).filter(UserPreferences.user_id == uid).first()
            thr[uid] = getattr(p, "threshold_pace_seconds_per_km", None) if p else None
        return thr[uid]

    report: dict[str, Any] = {"rewritten": 0, "already_lean": 0, "examples": []}
    for ps in db.query(PlannedSession).order_by(PlannedSession.planned_date):
        v2 = ps.session_v2
        if not (isinstance(v2, dict) and v2.get("kind") == "run" and v2.get("sections")):
            continue
        if is_lean(v2):
            report["already_lean"] += 1
            continue
        new = lean_session(v2, thr_pace=thr_for(ps.user_id))
        new["migrated_by"] = MIGRATION_MARK
        ps.session_v2 = new
        st = ps.structure
        if isinstance(st, dict) and st.get("schema_version") == 2 and st.get("sections"):
            ps.structure = {**lean_session(st, thr_pace=thr_for(ps.user_id)), "migrated_by": MIGRATION_MARK}
        report["rewritten"] += 1
        if len(report["examples"]) < 5:
            report["examples"].append({"id": str(ps.id), "date": str(ps.planned_date), "name": ps.name})
    if dry_run:
        db.rollback()
    else:
        db.flush()
    return report


def strip_strength_from_run(v2: Any) -> tuple[Any, list[str]]:
    """#2349 A planned run keeps its minutes but loses strength content: a warm-up / cool-down that carries
    exercises becomes the lean run kind (``lean_section`` drops the exercises). Any other strength section is kept
    and listed (never deleted). Returns (session, leftovers)."""
    if not isinstance(v2, dict) or v2.get("kind") != "run" or not isinstance(v2.get("sections"), list):
        return v2, []
    out = copy.deepcopy(v2)
    left: list[str] = []
    for i, sec in enumerate(out["sections"]):
        if not isinstance(sec, dict):
            continue
        if is_run_section(sec):
            if sec.get("exercises"):
                out["sections"][i] = lean_section(sec, slot=out.get("slot"), subtype=out.get("run_subtype"))
        else:
            left.append(f"sections[{i}] {sec.get('name') or sec.get('type')}")
    return out, left


def clean_planned_runs(db, *, dry_run: bool = False) -> dict[str, Any]:
    """#2349 Apply ``strip_strength_from_run`` to planned / draft run rows (``session_v2`` and mirrored ``structure``).
    Done workouts are never read. Idempotent. Rows with other strength sections are listed in ``left_over``."""
    from backend.models import PlannedSession

    report: dict[str, Any] = {"cleaned": 0, "left_over": []}
    for ps in db.query(PlannedSession).order_by(PlannedSession.planned_date):
        v2 = ps.session_v2
        if not (isinstance(v2, dict) and v2.get("kind") == "run" and v2.get("sections")):
            continue
        new, left = strip_strength_from_run(v2)
        if left:
            report["left_over"].append({"id": str(ps.id), "date": str(ps.planned_date), "name": ps.name, "sections": left})
        if new != v2:
            ps.session_v2 = new
            st = ps.structure
            if isinstance(st, dict) and st.get("schema_version") == 2 and st.get("sections"):
                ps.structure = strip_strength_from_run(st)[0]
            report["cleaned"] += 1
    if dry_run:
        db.rollback()
    else:
        db.flush()
    return report
