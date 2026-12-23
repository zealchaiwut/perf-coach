"""Session JSON schema_version 2 — one shape for plan, log, template and phone.

Pure functions, no DB access. See docs/revamp/mocks/v3/StrengthEditor.dc.html
(schema at the bottom of the board) for the source of truth.

Validation errors carry a JSON ``path`` (``sections[1].exercises[0].sets[2].kg``)
and a 1-based ``line`` in the canonical 2-space pretty-printed form of the
session (``format_session``).
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

SCHEMA_VERSION = 2
KINDS = ("run", "strength", "plyo", "mobility")
SECTION_TYPES = (
    "warmup", "straight", "superset", "interval", "emom", "circuit", "cooldown", "run_main",
)
PARAM_KEYS = ("minutes", "rounds", "rest_s", "work_s", "work_m", "pace_target", "power_target",
              "distance_km", "hr_cap")
SET_NUM_KEYS = ("reps", "time_s", "kg", "rpe", "done_reps", "done_kg", "done_time_s")
SUMMARY_KEYS = ("elapsed_s", "distance_km", "avg_pace", "avg_hr", "avg_power")
MAX_ERRORS = 50

# Estimation constants (documented in docs/calculations when TSS is touched).
DEFAULT_RPE = 5
SECONDS_PER_REP = 3
DEFAULT_WORK_SET_S = 40
DEFAULT_REST_S = 60


# ── formatting / line lookup ─────────────────────────────────────────────────

def format_session(session: dict) -> str:
    return json.dumps(session, indent=2, ensure_ascii=False)


def _path_lines(session: Any) -> dict[str, int]:
    """Map JSON path -> 1-based line in format_session(session)."""
    out: dict[str, int] = {}
    line = [0]

    def walk(node: Any, path: str) -> None:
        line[0] += 1
        out[path] = line[0]
        if isinstance(node, dict) and node:
            for k, v in node.items():
                walk(v, f"{path}.{k}" if path else k)
            line[0] += 1  # closing }
        elif isinstance(node, list) and node:
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
            line[0] += 1  # closing ]

    walk(session, "")
    return out


# ── validation ───────────────────────────────────────────────────────────────

def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _parse_pace(v: Any) -> Optional[float]:
    """'7:56' / '7:56 /km' / number (sec per km) -> seconds per km."""
    if _is_num(v):
        return float(v) if v > 0 else None
    if isinstance(v, str):
        m = re.match(r"^\s*(\d+):(\d{2})(?:\s*/\s*km)?\s*$", v)
        if m:
            return int(m.group(1)) * 60 + int(m.group(2))
    return None


def _validate_run_fields(sec: dict, sp: str, err) -> None:
    """#2322 lean run section fields: kind, zone, recovery_kind."""
    from backend.services import run_derive as rd

    if "kind" in sec and sec["kind"] not in rd.RUN_KINDS:
        err(f"{sp}.kind", f"must be one of {', '.join(rd.RUN_KINDS)}")
    if "zone" in sec and sec["zone"] not in rd.RUN_ZONES:
        err(f"{sp}.zone", f"must be one of {', '.join(rd.RUN_ZONES)}")
    if "recovery_kind" in sec and sec["recovery_kind"] not in rd.RECOVERY_KINDS:
        err(f"{sp}.recovery_kind", f"must be one of {', '.join(rd.RECOVERY_KINDS)}")


RUN_NO_STRENGTH_MSG = "A run can't hold strength exercises. Move them to a strength session."


def run_content_errors(session: Any) -> list[dict[str, Any]]:
    """#2349 Strength content never enters a run: no strength section type and no exercises on a run session.
    Checked on save and validate only (reads keep working on older rows; the migration cleans those)."""
    from backend.services import run_derive as rd

    if not isinstance(session, dict) or session.get("kind") != "run" or not isinstance(session.get("sections"), list):
        return []
    errs: list[dict[str, Any]] = []
    for i, sec in enumerate(session["sections"]):
        if not isinstance(sec, dict):
            continue
        if sec.get("exercises"):
            errs.append({"path": f"sections[{i}].exercises", "message": RUN_NO_STRENGTH_MSG})
        elif sec.get("type") not in rd.RUN_TYPES:
            errs.append({"path": f"sections[{i}].type", "message": RUN_NO_STRENGTH_MSG})
    return errs[:MAX_ERRORS]


def validate_session(session: Any) -> list[dict[str, Any]]:
    """Return a list of {path, message} (no lines yet)."""
    errs: list[dict[str, Any]] = []

    def err(path: str, msg: str) -> None:
        if len(errs) < MAX_ERRORS:
            errs.append({"path": path, "message": msg})

    if not isinstance(session, dict):
        err("", "session must be an object")
        return errs
    if "schema_version" in session and session["schema_version"] != SCHEMA_VERSION:
        err("schema_version", f"must be {SCHEMA_VERSION}")
    if "kind" in session and session["kind"] not in KINDS:
        err("kind", f"must be one of {', '.join(KINDS)}")
    for k in ("target_rpe", "duration_minutes", "target_tss"):
        if k in session and session[k] is not None and not _is_num(session[k]):
            err(k, "must be a number")
    if _is_num(session.get("target_rpe")) and not 0 <= session["target_rpe"] <= 10:
        err("target_rpe", "must be between 0 and 10")
    if "notes" in session and session["notes"] is not None and not isinstance(session["notes"], str):
        err("notes", "must be text")

    sections = session.get("sections")
    if sections is None:
        err("sections", "required")
        return errs
    if not isinstance(sections, list):
        err("sections", "must be a list")
        return errs
    for i, sec in enumerate(sections):
        sp = f"sections[{i}]"
        if not isinstance(sec, dict):
            err(sp, "must be an object")
            continue
        if sec.get("type") not in SECTION_TYPES:
            err(f"{sp}.type", f"must be one of {', '.join(SECTION_TYPES)}")
        if "name" in sec and not isinstance(sec["name"], str):
            err(f"{sp}.name", "must be text")
        _validate_run_fields(sec, sp, err)
        params = sec.get("params", {})
        if not isinstance(params, dict):
            err(f"{sp}.params", "must be an object")
            params = {}
        for pk, pv in params.items():
            if pk not in PARAM_KEYS:
                err(f"{sp}.params.{pk}", "unknown parameter")
            elif pk == "pace_target":
                if _parse_pace(pv) is None:
                    err(f"{sp}.params.{pk}", "must be a pace like 7:56 or seconds per km")
            elif not _is_num(pv) or pv < 0:
                err(f"{sp}.params.{pk}", "must be a non-negative number")
        if sec.get("type") in ("superset", "interval", "emom", "circuit") and "rounds" in params:
            if not isinstance(params["rounds"], int) or params["rounds"] < 1:
                err(f"{sp}.params.rounds", "must be a whole number of 1 or more")
        summ = sec.get("summary")
        if summ is not None:
            if not isinstance(summ, dict):
                err(f"{sp}.summary", "must be an object")
            else:
                for sk, sv in summ.items():
                    if sk not in SUMMARY_KEYS:
                        err(f"{sp}.summary.{sk}", "unknown field")
                    elif sk == "avg_pace":
                        if _parse_pace(sv) is None:
                            err(f"{sp}.summary.{sk}", "must be a pace like 7:56")
                    elif not _is_num(sv) or sv < 0:
                        err(f"{sp}.summary.{sk}", "must be a non-negative number")
        exercises = sec.get("exercises", [])
        if not isinstance(exercises, list):
            err(f"{sp}.exercises", "must be a list")
            continue
        for j, ex in enumerate(exercises):
            ep = f"{sp}.exercises[{j}]"
            if not isinstance(ex, dict):
                err(ep, "must be an object")
                continue
            if not isinstance(ex.get("name"), str) or not ex["name"].strip():
                err(f"{ep}.name", "required")
            sets = ex.get("sets", [])
            if not isinstance(sets, list):
                err(f"{ep}.sets", "must be a list")
                continue
            for k, st in enumerate(sets):
                tp = f"{ep}.sets[{k}]"
                if not isinstance(st, dict):
                    err(tp, "must be an object")
                    continue
                if "reps" not in st and "time_s" not in st:
                    err(tp, "needs reps or time_s")
                for key in SET_NUM_KEYS:
                    if key in st and st[key] is not None and (not _is_num(st[key]) or st[key] < 0):
                        err(f"{tp}.{key}", "must be a non-negative number")
                if st.get("rpe") is not None and _is_num(st["rpe"]) and st["rpe"] > 10:
                    err(f"{tp}.rpe", "must be between 0 and 10")
                if "side" in st and st["side"] not in ("each", None):
                    err(f"{tp}.side", "must be 'each'")
    return errs


# ── derivation ───────────────────────────────────────────────────────────────

def _section_seconds(sec: dict, thr_pace: Optional[float] = None, ctx: Optional[dict] = None) -> float:
    p = sec.get("params") or {}
    from backend.services import run_derive as rd
    if sec.get("kind") in rd.RUN_KINDS and sec.get("type") in rd.RUN_TYPES:
        return rd.section_seconds(sec, thr_pace, ctx)  # #2322 lean run section
    if _is_num(p.get("minutes")):
        return p["minutes"] * 60.0
    if sec.get("type") == "run_main":
        pace = _parse_pace(p.get("pace_target"))
        if _is_num(p.get("distance_km")) and pace:
            return p["distance_km"] * pace
        return 0.0
    rest = p.get("rest_s", DEFAULT_REST_S)
    rounds = p.get("rounds") if _is_num(p.get("rounds")) else 1
    total = 0.0
    for ex in sec.get("exercises") or []:
        sets = ex.get("sets")
        if not sets:
            # sets-less exercise (e.g. interval Pogo hops): one work bout per round
            total += rounds * (p.get("work_s") or DEFAULT_WORK_SET_S)
            continue
        for st in sets:
            work = st.get("time_s") or ((st.get("reps") or 0) * SECONDS_PER_REP) or DEFAULT_WORK_SET_S
            if st.get("side") == "each":
                work *= 2
            total += work + rest
    if sec.get("type") in ("superset", "circuit", "interval", "emom") and p.get("rounds"):
        if any(ex.get("sets") for ex in sec.get("exercises") or []):
            total *= rounds
        else:
            total += rounds * (p.get("rest_s") or 0)
    return total


# ── strength time (#2346): the one owner ─────────────────────────────────────
# Time = warm-up + for each exercise: sets × (work + rest) + 1 min to change exercise.
REST_HEAVY_S = 150      # heavy main lift: 6 reps or fewer at RPE 7 or higher
REST_OTHER_S = 75
REST_CORE_S = 45        # core and holds
CHANGE_EXERCISE_S = 60
WARMUP_HEAVY_MIN = 8
WARMUP_PLAIN_MIN = 5
HEAVY_MAX_REPS = 6
HEAVY_MIN_RPE = 7
_CORE_WORDS = ("plank", "dead bug", "bird dog", "hollow", "crunch", "sit-up", "situp", "leg raise",
               "mountain climber", "wall sit", "pallof", "russian twist")


def _set_is_heavy(st: dict) -> bool:
    return (_is_num(st.get("reps")) and st["reps"] <= HEAVY_MAX_REPS
            and _is_num(st.get("rpe")) and st["rpe"] >= HEAVY_MIN_RPE and not st.get("time_s"))


def _is_core(ex: dict, st: dict) -> bool:
    name = str(ex.get("name") or "").lower()
    return bool(st.get("time_s")) or any(w in name for w in _CORE_WORDS)


def _strength_work_sections(session: dict) -> list[dict]:
    return [s for s in session.get("sections") or []
            if isinstance(s, dict) and s.get("type") not in ("warmup", "cooldown")]


def _has_sets(session: dict) -> bool:
    return any(ex.get("sets") for s in _strength_work_sections(session)
               for ex in s.get("exercises") or [] if isinstance(ex, dict))


def _is_done_session(session: dict) -> bool:
    """A done session keeps its real duration: any logged ``done_*`` value."""
    return any(st.get(k) is not None for s in session.get("sections") or [] if isinstance(s, dict)
               for ex in s.get("exercises") or [] if isinstance(ex, dict)
               for st in ex.get("sets") or [] if isinstance(st, dict)
               for k in ("done_reps", "done_kg", "done_time_s"))


def session_has_heavy_lift(session: dict) -> bool:
    return any(_set_is_heavy(st) for s in _strength_work_sections(session)
               for ex in s.get("exercises") or [] if isinstance(ex, dict)
               for st in ex.get("sets") or [] if isinstance(st, dict))


def _strength_work_seconds(sec: dict) -> float:
    p = sec.get("params") or {}
    if _is_num(p.get("minutes")):
        return p["minutes"] * 60.0  # minutes the user typed in a section win
    own_rest = p.get("rest_s") if _is_num(p.get("rest_s")) else None
    total = 0.0
    for ex in sec.get("exercises") or []:
        if not isinstance(ex, dict):
            continue
        sets = ex.get("sets") or []
        if not sets:
            total += (p.get("work_s") or DEFAULT_WORK_SET_S) * (p.get("rounds") if _is_num(p.get("rounds")) else 1)
            continue
        for st in sets:
            work = st.get("time_s") or ((st.get("reps") or 0) * SECONDS_PER_REP) or DEFAULT_WORK_SET_S
            if st.get("side") == "each":
                work *= 2
            rest = own_rest if own_rest is not None else (
                REST_CORE_S if _is_core(ex, st) else REST_HEAVY_S if _set_is_heavy(st) else REST_OTHER_S)
            total += work + rest
        total += CHANGE_EXERCISE_S
    if sec.get("type") in ("superset", "circuit", "interval", "emom") and _is_num(p.get("rounds")) \
            and any(ex.get("sets") for ex in sec.get("exercises") or [] if isinstance(ex, dict)):
        total *= p["rounds"]
    return total


def strength_section_seconds(session: dict) -> tuple[float, list[float]]:
    """(implicit warm-up seconds, per-section seconds). A warm-up section replaces the implicit one."""
    secs = [s for s in session.get("sections") or [] if isinstance(s, dict)]
    has_wu = any(s.get("type") == "warmup" for s in secs)
    implicit = 0.0 if has_wu else (WARMUP_HEAVY_MIN if session_has_heavy_lift(session) else WARMUP_PLAIN_MIN) * 60.0
    out = []
    for s in secs:
        if s.get("type") == "cooldown":
            out.append(0.0)  # the rule is warm-up + exercises; a cool-down is not counted
        elif s.get("type") == "warmup":
            p = s.get("params") or {}
            out.append(p["minutes"] * 60.0 if _is_num(p.get("minutes")) else _section_seconds(s))
        else:
            out.append(_strength_work_seconds(s))
    return implicit, out


def default_warmup_minutes(session: dict) -> int:
    return WARMUP_HEAVY_MIN if session_has_heavy_lift(session) else WARMUP_PLAIN_MIN


def strength_estimate(sections: list, rpe: Optional[float] = None) -> tuple[Optional[int], Optional[int]]:
    """(minutes, tss) of strength sections by the one rule and the existing RPE method; (None, None) with no sets."""
    v2 = {"kind": "strength", "sections": sections}
    m = strength_minutes(v2)
    if m is None:
        return None, None
    if rpe is not None:
        v2["target_rpe"] = rpe
    return m, derive_tss(v2, duration_minutes=m)


def strength_minutes(session: dict) -> Optional[int]:
    """Strength minutes from the sets, or None when there are no sets (stored duration applies) or the
    session is done (it keeps its real duration)."""
    if not isinstance(session, dict) or not _has_sets(session) or _is_done_session(session):
        return None
    implicit, secs = strength_section_seconds(session)
    return max(1, int(round((implicit + sum(secs)) / 60.0)))


def derive_duration_minutes(session: dict, ctx: Optional[dict] = None) -> int:
    if session.get("kind") == "strength":
        m = strength_minutes(session)
        if m is not None:
            return m
    if _is_num(session.get("duration_minutes")) and session["duration_minutes"] > 0:
        return int(round(session["duration_minutes"]))
    secs = sum(_section_seconds(s, None, ctx) for s in session.get("sections") or [] if isinstance(s, dict))
    return int(round(secs / 60.0))


def derive_tss(
    session: dict,
    *,
    duration_minutes: Optional[int] = None,
    threshold_pace_s_per_km: Optional[float] = None,
    ftp_w: Optional[float] = None,
    ctx: Optional[dict] = None,
) -> int:
    """Integer TSS estimate.

    strength/plyo = duration × RPE factor (session-RPE formula, (rpe/10)² ×
    hours × 100). run = existing pace/power method (tss.compute_tss) over run
    sections, falling back to the RPE method when thresholds or targets are
    missing. Mobility is the only kind that estimates 0.
    """
    from backend.services.tss import compute_tss

    if _is_num(session.get("target_tss")) and session["target_tss"] > 0:
        return int(round(session["target_tss"]))
    kind = session.get("kind") or "strength"
    if kind == "mobility":
        return 0
    dur = duration_minutes if duration_minutes is not None else derive_duration_minutes(session, ctx)
    rpe = session["target_rpe"] if _is_num(session.get("target_rpe")) else DEFAULT_RPE

    def rpe_tss(minutes: float) -> int:
        return round((rpe / 10.0) ** 2 * (minutes / 60.0) * 100)

    if kind == "run":
        total = 0
        covered = 0.0
        for sec in session.get("sections") or []:
            p = sec.get("params") or {}
            secs = _section_seconds(sec, threshold_pace_s_per_km, ctx)
            if secs <= 0:
                continue
            pace = _parse_pace(p.get("pace_target"))
            if sec.get("zone") and threshold_pace_s_per_km and not pace:
                from backend.services import run_derive as rd
                total += compute_tss(rd.zone_ratio_mid(sec["zone"]), int(secs))
            elif pace and threshold_pace_s_per_km:
                total += compute_tss(threshold_pace_s_per_km / pace, int(secs))
            elif _is_num(p.get("power_target")) and ftp_w:
                total += compute_tss(p["power_target"] / ftp_w, int(secs))
            else:
                continue
            covered += secs
        remaining = max(dur * 60.0 - covered, 0.0)
        if remaining > 0:
            total += rpe_tss(remaining / 60.0)
        result = int(total)
    else:
        result = rpe_tss(dur)
    return max(result, 1) if dur > 0 else 0


def with_lines(session: Any, errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach the 1-based line (in the pretty-printed session) to each error."""
    lines = _path_lines(session) if isinstance(session, (dict, list)) else {}
    for e in errors:
        p = e["path"]
        while p and p not in lines:
            q = re.sub(r"(\.[^.\[]+|\[\d+\])$", "", p)
            p = q if q != p else ""
        e["line"] = lines.get(p, 1)
    return errors


def validate_and_derive(
    session: Any,
    *,
    threshold_pace_s_per_km: Optional[float] = None,
    ftp_w: Optional[float] = None,
    ctx: Optional[dict] = None,
) -> dict[str, Any]:
    errors = validate_session(session)
    if errors:
        return {"ok": False, "errors": with_lines(session, errors)}
    dur = derive_duration_minutes(session, ctx)
    tss = derive_tss(session, duration_minutes=dur,
                     threshold_pace_s_per_km=threshold_pace_s_per_km, ftp_w=ftp_w, ctx=ctx)
    return {"ok": True, "errors": [], "duration_minutes": dur, "tss": tss,
            "schema_version": SCHEMA_VERSION,
            "sections": derive_section_breakdown(session, dur, tss, ctx),
            "method": ESTIMATE_METHOD}


ESTIMATE_METHOD = "Time × RPE factor, plus per-exercise weight where set in admin."


def derive_section_breakdown(session: dict, total_minutes: int, total_tss: int, ctx: Optional[dict] = None) -> list[dict]:
    """Per-section minutes and TSS. Minutes and TSS are apportioned from the
    section seconds with largest-remainder rounding, so they always add up to
    the session's ``duration_minutes`` and ``tss`` (the one estimator)."""
    secs = [s for s in session.get("sections") or [] if isinstance(s, dict)]
    if session.get("kind") == "strength" and strength_minutes(session) is not None:
        seconds = strength_section_seconds(session)[1]
    else:
        seconds = [_section_seconds(s, None, ctx) for s in secs]
    whole = sum(seconds)

    def split(total: int) -> list[int]:
        if not secs:
            return []
        if whole <= 0:
            return [0] * len(secs)
        raw = [total * x / whole for x in seconds]
        out = [int(r) for r in raw]
        order = sorted(range(len(raw)), key=lambda i: raw[i] - out[i], reverse=True)
        for i in order[: max(total - sum(out), 0)]:
            out[i] += 1
        return out

    mins, tsss = split(total_minutes), split(total_tss)
    res = []
    for i, sec in enumerate(secs):
        p = sec.get("params") or {}
        row = {"name": sec.get("name") or str(sec.get("type") or "Section"),
               "type": sec.get("type"), "minutes": mins[i], "tss": tsss[i]}
        if _is_num(p.get("rounds")):
            row["rounds"] = int(p["rounds"])
        res.append(row)
    return res


# ── legacy → v2 conversion ───────────────────────────────────────────────────

_FORMAT_TO_TYPE = {"straight": "straight", "superset": "superset", "emom": "emom",
                   "interval": "interval", "hold": "straight", "circuit": "circuit"}


def _legacy_set(raw: Any) -> Optional[dict]:
    if not isinstance(raw, dict):
        return None
    out: dict[str, Any] = {}
    side = None

    def num(v):
        if _is_num(v):
            return v
        m = re.match(r"^\s*(\d+(?:\.\d+)?)", str(v)) if v is not None else None
        return (float(m.group(1)) if "." in m.group(1) else int(m.group(1))) if m else None

    for key in ("reps", "hold", "time"):
        if raw.get(key) is not None:
            v = raw[key]
            s = str(v).lower()
            if "/side" in s or "/each" in s:
                side = "each"
            n = num(v)
            if n is None:
                continue
            if key == "reps":
                out["reps"] = n
            else:
                mult = 60 if re.search(r"\d\s*(min|mins|m)\b", s) else 1
                out["time_s"] = n * mult
    wkg = raw.get("kg", raw.get("weight_kg"))
    if wkg is not None and num(wkg) is not None:
        out["kg"] = num(wkg)
    if raw.get("side") == "each" or side:
        out["side"] = "each"
    if raw.get("rpe") is not None and num(raw["rpe"]) is not None:
        out["rpe"] = num(raw["rpe"])
    for k in ("done_reps", "done_kg", "done_time_s", "done_at"):
        if raw.get(k) is not None:
            out[k] = raw[k]
    return out if ("reps" in out or "time_s" in out) else None


def _legacy_exercise(raw: dict) -> dict:
    from backend.services.session_exercises import expand_shorthand
    ex = expand_shorthand(raw) if not isinstance(raw.get("sets"), list) else raw
    out: dict[str, Any] = {"name": str(ex.get("name") or raw.get("name") or "").strip()}
    sets = [s for s in (_legacy_set(s) for s in ex.get("sets") or []) if s]
    if sets:
        out["sets"] = sets
    if raw.get("notes"):
        out["notes"] = raw["notes"]
    return out


def _section_type_for(name: str, fmt: Optional[str]) -> str:
    n = (name or "").lower()
    if fmt in _FORMAT_TO_TYPE:
        return _FORMAT_TO_TYPE[fmt]
    if "warm" in n:
        return "warmup"
    if "cool" in n:
        return "cooldown"
    return "straight"


def convert_legacy(
    legacy: Any,
    *,
    kind: str = "strength",
    notes: Optional[str] = None,
    target_rpe: Optional[float] = None,
) -> dict[str, Any]:
    """Convert any legacy shape (planned structure, workout_exercises-derived
    list, template exercises list) to a schema 2 session. Raises ValueError for
    unconvertible input."""
    if kind == "rest":
        raise ValueError("rest sessions have no structure")
    if isinstance(legacy, dict) and legacy.get("schema_version") == SCHEMA_VERSION:
        return legacy
    session: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "kind": kind, "sections": []}
    if notes:
        session["notes"] = notes
    if target_rpe is not None:
        session["target_rpe"] = target_rpe

    exercises: list = []
    sections_in: list = []
    blocks: list = []
    if isinstance(legacy, list):
        exercises = legacy
    elif isinstance(legacy, dict):
        exercises = legacy.get("exercises") or []
        sections_in = legacy.get("sections") or []
        blocks = legacy.get("blocks") or []
        session["notes"] = session.get("notes") or legacy.get("notes") or None
        if not session["notes"]:
            session.pop("notes")
    elif legacy is None:
        return session
    else:
        raise ValueError("unrecognised legacy structure")

    if kind == "run" or (blocks and not exercises):
        for b in blocks:
            if not isinstance(b, dict):
                continue
            nm = str(b.get("name") or b.get("type") or "Run")
            params: dict[str, Any] = {}
            dm = b.get("duration_minutes", b.get("minutes"))
            if dm is None and _is_num(b.get("duration_seconds")):
                dm = b["duration_seconds"] / 60
            if _is_num(dm):
                params["minutes"] = dm
            if _is_num(b.get("distance_km")):
                params["distance_km"] = b["distance_km"]
            if _parse_pace(b.get("pace") or b.get("pace_target")):
                params["pace_target"] = b.get("pace") or b.get("pace_target")
            if _is_num(b.get("power_target")):
                params["power_target"] = b["power_target"]
            stype = "warmup" if "warm" in nm.lower() else "cooldown" if "cool" in nm.lower() else "run_main"
            session["sections"].append({"type": stype, "name": nm, "params": params})
        if not session["sections"] and _is_num((legacy or {}).get("distance_km") if isinstance(legacy, dict) else None):
            session["sections"].append({"type": "run_main", "name": "Run",
                                        "params": {"distance_km": legacy["distance_km"]}})
        return session

    if sections_in and all(isinstance(s, dict) and s.get("type") in SECTION_TYPES for s in sections_in):
        for s in sections_in:
            sec = {"type": s["type"], "name": s.get("name") or s["type"].title(),
                   "params": dict(s.get("params") or {}),
                   "exercises": [_legacy_exercise(e) for e in s.get("exercises") or [] if isinstance(e, dict)]}
            session["sections"].append(sec)
        return session

    # Group flat exercises by section_id / block, preserving order.
    order: list[Any] = []
    groups: dict[Any, dict] = {}
    for e in exercises:
        if not isinstance(e, dict):
            raise ValueError("exercise is not an object")
        key = e.get("section_id") or e.get("block") or "_"
        if key not in groups:
            title = e.get("section_title") or e.get("block") or "Main"
            sec = {"type": _section_type_for(title, e.get("section_format")),
                   "name": title, "params": {}, "exercises": []}
            if _is_num(e.get("section_rounds")):
                sec["params"]["rounds"] = int(e["section_rounds"])
            if _is_num(e.get("rest_after_seconds")):
                sec["params"]["rest_s"] = e["rest_after_seconds"]
            groups[key] = sec
            order.append(key)
        groups[key]["exercises"].append(_legacy_exercise(e))
    session["sections"] = [groups[k] for k in order]
    return session
