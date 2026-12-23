"""Build schema_version 2 sections for planned sessions (#2116).

Every writer of a planned session (week drafter, plan pattern apply, coach week
import, Add session, Duplicate) and the second backfill migration call
``build_session_v2`` so no planned session is left without sections.

Pure functions, no DB access. Coach notes are kept in ``notes``, never dropped.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from backend.services.run_derive import lean_session
from backend.services.session_schema import (
    SCHEMA_VERSION,
    SECTION_TYPES,
    _is_num,
    _legacy_exercise,
    _parse_pace,
    validate_session,
)

WARMUP_MIN_STRENGTH = 6
COOLDOWN_MIN_STRENGTH = 5
RUN_WARMUP_MIN = 10
RUN_COOLDOWN_MIN = 10
_QUALITY_SUBTYPES = ("intervals", "interval", "tempo", "threshold", "sharpener", "fartlek", "hills")
_OLD_TYPE = {"hold": "straight"}
_REPS_RE = re.compile(
    r"(\d+)\s*[x×]\s*(\d+(?:\.\d+)?)\s*(km|m|min|mins|s|sec)\b(?:\s*@\s*(\d{1,2}:\d{2}))?", re.I)
_DUR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:min|mins|minutes)\b", re.I)


def _warmup_strength() -> dict:
    return {"type": "warmup", "name": "Warm-up", "params": {"minutes": WARMUP_MIN_STRENGTH},
            "exercises": [
                {"name": "Easy bike", "sets": [{"time_s": 240}]},
                {"name": "Leg swings", "sets": [{"reps": 10, "side": "each"}]},
            ]}


def _cooldown_strength() -> dict:
    return {"type": "cooldown", "name": "Cool-down", "params": {"minutes": COOLDOWN_MIN_STRENGTH},
            "exercises": [
                {"name": "Easy walk", "sets": [{"time_s": 180}]},
                {"name": "Hip flexor stretch", "sets": [{"time_s": 60, "side": "each"}]},
            ]}


def _clean_params(raw: Any) -> dict:
    p = dict(raw) if isinstance(raw, dict) else {}
    out: dict[str, Any] = {}
    if _is_num(p.get("rounds")) and p["rounds"] >= 1:
        out["rounds"] = int(p["rounds"])
    for src, dst in (("rest", "rest_s"), ("rest_s", "rest_s"), ("minutes", "minutes"),
                     ("work_s", "work_s")):
        if _is_num(p.get(src)) and p[src] >= 0:
            out[dst] = p[src]
    return out


def _section_kind(title: str, sec_type: str) -> str:
    t = _OLD_TYPE.get(sec_type, sec_type)
    if t in SECTION_TYPES and t not in ("straight", "run_main"):
        return t
    n = (title or "").lower()
    if "warm" in n:
        return "warmup"
    if "cool" in n:
        return "cooldown"
    return t if t in SECTION_TYPES else "straight"


def _strength_sections(structure: Any) -> list[dict]:
    """Normalise legacy / half-new section shapes into valid schema 2 sections."""
    from backend.services.session_schema import convert_legacy

    if not isinstance(structure, dict):
        return []
    secs_in = structure.get("sections")
    if isinstance(secs_in, list) and secs_in and all(isinstance(s, dict) for s in secs_in):
        out = []
        for s in secs_in:
            name = s.get("name") or s.get("title") or ""
            exs = [_legacy_exercise(e) for e in s.get("exercises") or [] if isinstance(e, dict)]
            exs = [e for e in exs if e.get("name")]
            st = _section_kind(name, str(s.get("type") or "straight"))
            out.append({"type": st, "name": name or st.title(),
                        "params": _clean_params(s.get("params")), "exercises": exs})
        return out
    return convert_legacy(structure, kind="strength").get("sections", [])


def _strength_v2(kind: str, name: Optional[str], structure: Any, notes: Optional[str]) -> dict:
    sections = _strength_sections(structure)
    main = [s for s in sections if s["type"] not in ("warmup", "cooldown")]
    wu = [s for s in sections if s["type"] == "warmup"]
    cd = [s for s in sections if s["type"] == "cooldown"]
    if kind == "mobility":
        final = sections
    else:
        from backend.services.session_schema import default_warmup_minutes

        wu_min = default_warmup_minutes({"sections": main})  # #2346 8 min with a heavy lift, else 5
        for s in wu + cd:
            s["params"].setdefault("minutes", wu_min if s["type"] == "warmup" else COOLDOWN_MIN_STRENGTH)
        new_wu = _warmup_strength()
        new_wu["params"]["minutes"] = wu_min
        final = (wu[:1] or [new_wu]) + main + (cd[-1:] or [_cooldown_strength()])
    return {"schema_version": SCHEMA_VERSION, "kind": kind, "sections": final}


def _fmt_dist(val: float, unit: str) -> str:
    return f"{int(val)} m" if unit == "m" else f"{val:g} {unit}"


def _rep_section(text: str, thr_pace: Optional[str] = None) -> Optional[dict]:
    m = _REPS_RE.search(text or "")
    if not m:
        return None
    n, val, unit, pace = int(m.group(1)), float(m.group(2)), m.group(3).lower(), m.group(4)
    if n < 1 or val <= 0:
        return None
    params: dict[str, Any] = {"rounds": n}
    unit = {"mins": "min", "sec": "s"}.get(unit, unit)
    if unit in ("m", "km"):
        km = val / 1000.0 if unit == "m" else val
        params["distance_km"] = round(km, 3)
        work_s = km * (_parse_pace(pace) or 300)
    else:
        work_s = val * 60 if unit == "min" else val
        params["work_s"] = work_s
    params["rest_s"] = 60 if work_s <= 150 else 120
    params["minutes"] = round(n * (work_s + params["rest_s"]) / 60.0, 1)
    if pace:
        params["pace_target"] = pace
    return {"type": "interval", "name": f"{n} × {_fmt_dist(val, unit)}", "params": params}


def _run_v2(name: Optional[str], structure: Any, notes: Optional[str]) -> dict:
    st = structure if isinstance(structure, dict) else {}
    sub = str(st.get("run_subtype") or "").lower()
    title = name or ""
    dur = st.get("duration_minutes")
    dur = float(dur) if _is_num(dur) and dur > 0 else None
    if dur is None:
        mm = _DUR_RE.search(f"{title} {notes or ''}")
        dur = float(mm.group(1)) if mm else None
    haystack = " ".join(str(x) for x in (title, st.get("intent"), notes) if x)
    sections: list[dict] = []

    blocks = st.get("blocks") if isinstance(st.get("blocks"), list) else []
    if blocks and all(isinstance(b, dict) for b in blocks):
        for b in blocks:
            phase = str(b.get("phase") or b.get("type") or "main").lower()
            mins = b.get("duration_min", b.get("duration_minutes", b.get("minutes")))
            rep = int(b.get("repeat") or 0)
            params: dict[str, Any] = {}
            if _is_num(mins) and mins > 0:
                params["minutes"] = mins
            if _is_num(b.get("distance_km")):
                params["distance_km"] = b["distance_km"]
            if _parse_pace(b.get("pace") or b.get("pace_target")):
                params["pace_target"] = b.get("pace") or b.get("pace_target")
            if "warm" in phase:
                sections.append({"type": "warmup", "name": "Warm-up", "params": params})
            elif "cool" in phase:
                sections.append({"type": "cooldown", "name": "Cool-down", "params": params})
            elif rep > 1:
                p = {"rounds": rep, "minutes": round(float(mins or 0) * rep
                                                       + float(b.get("rest_min") or 0) * (rep - 1), 1)}
                if _is_num(mins):
                    p["work_s"] = mins * 60
                if _is_num(b.get("rest_min")):
                    p["rest_s"] = b["rest_min"] * 60
                sections.append({"type": "interval",
                                 "name": f"{rep} × {mins:g} min" if _is_num(mins) else f"{rep} reps",
                                 "params": p})
            else:
                sections.append({"type": "run_main", "name": str(b.get("name") or "Main").title(),
                                 "params": params})
    if sections:
        return {"schema_version": SCHEMA_VERSION, "kind": "run", "sections": sections}

    rep = _rep_section(haystack)
    quality = rep is not None or sub in _QUALITY_SUBTYPES or any(
        w in title.lower() for w in _QUALITY_SUBTYPES)
    if quality:
        wu, cd = RUN_WARMUP_MIN, RUN_COOLDOWN_MIN
        if rep is not None:
            main = rep
        else:
            remaining = max((dur or 40) - wu - cd, 5)
            main = {"type": "run_main", "name": "Main", "params": {"minutes": remaining}}
        sections = [
            {"type": "warmup", "name": "Warm-up", "params": {"minutes": wu}},
            main,
            {"type": "cooldown", "name": "Cool-down", "params": {"minutes": cd}},
        ]
    else:
        params = {}
        if dur:
            params["minutes"] = dur
        dk = st.get("distance_km")
        if _is_num(dk) and dk > 0:
            params["distance_km"] = dk
        sections = [{"type": "run_main", "name": "Main", "params": params}]
    return {"schema_version": SCHEMA_VERSION, "kind": "run", "sections": sections}


SLOT_META_KEYS = ("slot", "variant", "ladder_step", "why")


def build_session_v2(
    session_type: Optional[str],
    name: Optional[str] = None,
    structure: Any = None,
    notes: Optional[str] = None,
    slot_meta: Optional[dict] = None,
) -> Optional[dict]:
    """Return a valid schema 2 session for a planned session, or None for rest.

    ``slot_meta`` (slot, variant, ladder_step, why; see slot_catalog.session_meta)
    is stored on the session so the week payload and phone bundle expose it.

    An existing valid schema 2 ``structure`` is returned unchanged. The result
    always carries sections; notes (coach text) are preserved in ``notes``.
    """
    kind = (session_type or "").lower()
    if kind == "rest":
        return None
    if isinstance(structure, dict) and structure.get("schema_version") == SCHEMA_VERSION \
            and isinstance(structure.get("sections"), list) and structure["sections"]:
        if not validate_session(structure):
            return lean_session(structure) if kind == "run" else structure
    if kind not in ("run", "strength", "plyo", "mobility"):
        kind = "run" if "run" in kind else "strength"
    if kind == "run":
        st0 = structure if isinstance(structure, dict) else {}
        v2 = lean_session(_run_v2(name, structure, notes))  # #2322 stored lean, derived on read
        if (slot_meta or {}).get("slot") or st0.get("slot"):
            v2["slot"] = (slot_meta or {}).get("slot") or st0.get("slot")
            v2["sections"] = lean_session({**v2, "run_subtype": st0.get("run_subtype")})["sections"]
    else:
        v2 = _strength_v2(kind, name, structure, notes)
    st = structure if isinstance(structure, dict) else {}
    note_parts = [n for n in (notes, st.get("notes") if isinstance(st.get("notes"), str) else None) if n]
    if note_parts:
        v2["notes"] = note_parts[0]
    if _is_num(st.get("duration_minutes")) and st["duration_minutes"] > 0:
        v2["duration_minutes"] = st["duration_minutes"]
    if _is_num(st.get("target_tss")) and st["target_tss"] > 0:
        v2["target_tss"] = st["target_tss"]
    meta = slot_meta if isinstance(slot_meta, dict) else {k: st.get(k) for k in SLOT_META_KEYS}
    for k in SLOT_META_KEYS:
        if meta.get(k) is not None:
            v2[k] = meta[k]
    errs = validate_session(v2)
    if errs:
        raise ValueError(f"{errs[0]['path']}: {errs[0]['message']}")
    return v2


def mirror_structure(v2: Optional[dict], structure: Any) -> Any:
    """structure mirrors session_v2 (as the editor save does) but keeps drafter
    keys the week code reads (run_subtype, race, inferred_duration, …)."""
    if v2 is None:
        return structure
    out = dict(v2)
    if isinstance(structure, dict):
        for k, val in structure.items():
            if k not in out and k not in ("sections", "exercises", "blocks"):
                out[k] = val
    return out


MIGRATION_MARK = "h5_2116"


def backfill_planned_sessions(db, *, dry_run: bool = False, examples: int = 5) -> dict:
    """Give every planned session without sections a schema 2 session_v2.

    Includes drafts and kept rows, past and future. ``structure`` is left
    untouched (legacy, read-only); converted rows carry ``migrated_by`` so the
    downgrade can remove exactly what this ran wrote. Idempotent.
    """
    from backend.models import PlannedSession

    report: dict[str, Any] = {"converted": 0, "skipped": [], "examples": []}
    for ps in db.query(PlannedSession).order_by(PlannedSession.planned_date):
        cur = ps.session_v2
        if isinstance(cur, dict) and cur.get("sections"):
            continue
        if (ps.session_type or "").lower() == "rest":
            report["skipped"].append({"id": str(ps.id), "reason": "rest day has no structure"})
            continue
        try:
            v2 = build_session_v2(ps.session_type, ps.name, ps.structure, ps.notes)
            if v2 is None:
                raise ValueError("no session produced")
            v2 = dict(v2)
            v2["migrated_by"] = MIGRATION_MARK
            ps.session_v2 = v2
            report["converted"] += 1
            if len(report["examples"]) < examples:
                report["examples"].append({
                    "id": str(ps.id), "date": str(ps.planned_date), "name": ps.name,
                    "sections": [s.get("name") or s["type"] for s in v2["sections"]]})
        except Exception as e:  # noqa: BLE001 - reported, never raised
            report["skipped"].append({"id": str(ps.id), "reason": str(e)})
    if dry_run:
        db.rollback()
    else:
        db.flush()
    report["skipped_count"] = len(report["skipped"])
    return report


def revert_backfill(db) -> int:
    from backend.models import PlannedSession

    n = 0
    for ps in db.query(PlannedSession).order_by(PlannedSession.planned_date):
        if isinstance(ps.session_v2, dict) and ps.session_v2.get("migrated_by") == MIGRATION_MARK:
            ps.session_v2 = None
            n += 1
    db.flush()
    return n
