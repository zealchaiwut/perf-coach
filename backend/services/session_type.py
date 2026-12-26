"""#2330 One owner for a session's type and its derived duration.

Every save path (PATCH /api/planned-sessions, the editor, the phone, AI refinement) calls ``apply_save``:

* a save that sends a new type updates slot, variant, ladder_step, why, target RPE and run_subtype together,
  and the name follows unless the athlete typed their own;
* a save that changes only the sections reclassifies from the main section when it no longer fits the stored
  slot, never leaving the old slot in place;
* a session that leaves a ladder slot drops its ladder_step; one that enters a ladder slot takes the user's
  current step only when its work matches that step. The ladder's stored step never moves here;
* ``duration_minutes`` (and km, TSS) come from the sections (``synced`` / ``derived_minutes``), on save and
  on read, so a stored value that disagrees with the sections is never returned.

Pure functions, no DB access (the caller passes the user's ladder state and run_derive ctx).
"""
from __future__ import annotations

import copy
import re
from typing import Any, Optional

from backend.services import slot_catalog
from backend.services.execution import ZONE_PLAN_RPE
from backend.services.run_derive import RUN_TYPES, section_seconds

# type key -> (kind, slot, variant, run_subtype)
TYPES: dict[str, tuple[str, str, str, Optional[str]]] = {
    "easy": ("run", "easy", "easy", "easy"),
    "recovery": ("run", "easy", "recovery", "recovery"),
    "easy_strides": ("run", "easy", "easy_strides", "easy"),
    "tempo": ("run", "threshold", "tempo", "tempo"),
    "threshold": ("run", "threshold", "threshold_reps", "threshold"),
    "intervals": ("run", "intervals", "vo2_reps", "intervals"),
    "race_pace": ("run", "race_pace", "goal_pace_blocks", "race_pace"),
    "long": ("run", "long", "long_easy", "long"),
    "A_lower": ("strength", "strength", "A_lower", None),
    "B_upper_core": ("strength", "strength", "B_upper_core", None),
    "light": ("strength", "strength", "light", None),
    "plyo": ("plyo", "plyo", "P1", None),
    "mobility": ("mobility", "mobility", "mobility", None),  # #2413 a type of its own
}
# zones a main section may have for each run slot to still "fit" it
_FITS = {"easy": ("easy",), "long": ("easy", "steady", "race_pace"), "threshold": ("tempo", "threshold"),
         "intervals": ("hard",), "race_pace": ("race_pace", "tempo")}
_SLOT_RPE_ZONE = {"easy": "easy", "long": "steady", "threshold": "tempo", "intervals": "vo2", "race_pace": "tempo"}
_SLOT_NAME = {"easy": "Easy", "long": "Long run", "threshold": "Tempo", "intervals": "Intervals",
              "race_pace": "Race pace"}
_WHY = {"easy": "Easy aerobic volume between hard days", "recovery": "Recovery run, keep it very easy",
        "easy_strides": "Easy + strides", "long": "Long run sized from your recent longest",
        "tempo": "Tempo effort", "threshold_reps": "Threshold reps", "vo2_reps": "VO2 reps",
        "goal_pace_blocks": "Goal-pace blocks"}
_AUTO_NAME = re.compile(
    r"^(Race pace )?((\d+ × )?[\d.]+ ?(min|km|m|s)( tempo| threshold)?( at race pace)?|"
    r"(Easy|Recovery|Long run|Tempo|Threshold|Intervals|Race pace)( \d+ min)?( \+ strides)?)$", re.I)
# #2413 names the app gives itself: a type change renames these, a name the user typed stays
_STOCK_NAMES = {"new session", "strength", "strength session", "plyo", "mobility", "lower (a)", "upper / core (b)",
                "light strength", "light", "long", "easy + strides"}


def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _main(v2: dict) -> list[dict]:
    return [s for s in v2.get("sections") or []
            if isinstance(s, dict) and s.get("type") not in ("warmup", "cooldown")]


def _main_zone(v2: dict) -> Optional[str]:
    """Zone of the longest main section (a lean run section)."""
    from backend.services.run_derive import canon_zone, lean_section

    best, best_s = None, -1.0
    for s in _main(v2):
        if s.get("type") not in RUN_TYPES:
            continue
        sec = lean_section(s, slot=v2.get("slot"))
        secs = section_seconds(sec)
        if secs > best_s:
            best, best_s = canon_zone(sec["zone"]), secs
    return best


def derived_minutes(v2: Any) -> Optional[int]:
    """Minutes from the sections; the stored duration only when the sections carry no minutes."""
    if not isinstance(v2, dict):
        return None
    secs = [s for s in v2.get("sections") or [] if isinstance(s, dict)]
    if v2.get("kind") == "strength":  # #2346 one owner: session_schema.strength_minutes
        from backend.services.session_schema import strength_minutes

        sm = strength_minutes(v2)
        if sm:
            return sm
    if v2.get("kind") == "run":
        total = sum(section_seconds(s) for s in secs if s.get("type") in RUN_TYPES) / 60.0
    else:
        total = float(sum(s["params"]["minutes"] for s in secs
                          if isinstance(s.get("params"), dict) and _num(s["params"].get("minutes"))
                          and s["params"]["minutes"] > 0))
    if total > 0:
        return int(round(total))
    d = v2.get("duration_minutes")
    return int(round(d)) if _num(d) and d > 0 else None


def label(v2: Any) -> Optional[str]:
    """Detail pill text, e.g. 'Tempo T1', 'Easy' (the one pill owner)."""
    from backend.services.session_cards import detail_pill

    if not isinstance(v2, dict):
        return None
    return detail_pill(v2, v2.get("kind") or "run")


def synced(v2: Any, ctx: Optional[dict] = None) -> Any:
    """Copy of a session whose duration (and km when ``ctx`` is given) match its sections."""
    if not isinstance(v2, dict) or not v2.get("sections"):
        return v2
    out = copy.deepcopy(v2)
    m = derived_minutes(out)
    if m:
        out["duration_minutes"] = m
    if ctx is not None and out.get("kind") == "run":
        from backend.services.run_derive import derive_session

        d = derive_session(out, ctx)
        if d and d.get("km"):
            out["distance_km"] = d["km"]
    return out


def visible_changed_from(v2: Any, done: bool = False) -> Optional[str]:
    if done or not isinstance(v2, dict):
        return None
    return v2.get("changed_from") or None


_LADDER_OF = {"tempo": "threshold", "threshold": "threshold", "intervals": "interval", "interval": "interval"}


def changed_note(changed_from: Optional[str]) -> Optional[str]:
    """#2332 "Your threshold ladder stays at T1." for a "Tempo T1" -> easy change; None when the old label had no step."""
    import re
    m = re.match(r"^\s*([A-Za-z-]+)\s+([A-Z]\d+)\s*$", changed_from or "")
    if not m:
        return None
    lad = _LADDER_OF.get(m.group(1).lower())
    return f"Your {lad} ladder stays at {m.group(2)}." if lad else None


def _is_auto_name(name: Optional[str], old_v2: dict) -> bool:
    n = (name or "").strip()
    if not n or _AUTO_NAME.match(n) or n.lower() in _STOCK_NAMES:
        return True
    step = slot_catalog.get_step(old_v2.get("ladder_step") or "")
    if step:
        from backend.services.session_builder import ladder_title
        return n == ladder_title(step)
    return False


def _auto_name(v2: dict) -> str:
    step = slot_catalog.get_step(v2.get("ladder_step") or "")
    if step and v2.get("slot") in ("threshold", "intervals", "race_pace"):
        from backend.services.session_builder import ladder_title
        t = ladder_title(step)
        return f"Race pace {t.replace(' at race pace', '')}" if v2["slot"] == "race_pace" else t
    m = derived_minutes(v2)
    if v2.get("kind") == "plyo":
        return "Plyo"
    if v2.get("kind") == "mobility":
        return "Mobility"
    if v2.get("kind") == "strength":
        return {"A_lower": "Lower (A)", "B_upper_core": "Upper / core (B)", "light": "Light strength"}.get(
            v2.get("variant") or "", "Strength")
    base = "Recovery" if v2.get("variant") == "recovery" else _SLOT_NAME.get(v2.get("slot") or "", "Run")
    base += f" {m} min" if m else ""
    return base + (" + strides" if v2.get("variant") == "easy_strides" else "")


def _work_matches(step: dict, v2: dict) -> bool:
    from backend.services.ladder_state import _step_work_seconds

    work_s = sum(section_seconds(s) for s in _main(v2) if s.get("type") in RUN_TYPES)
    if work_s <= 0:
        return False
    steps_s = [_step_work_seconds(step, None),
               _step_work_seconds(step, None) + max(0, step["reps"] - 1) * (step.get("recovery") or 0)]
    return any(abs(work_s - t) <= 0.1 * t for t in steps_s if t > 0)


def _enter_ladder(v2: dict, ladder_state: Optional[dict]) -> Optional[str]:
    slot = v2.get("slot")
    if slot not in slot_catalog.LADDERS:
        return None
    sid = ((ladder_state or {}).get(slot) or {}).get("step")
    step = slot_catalog.get_step(sid or "")
    if not step or step["slot"] != slot or not _work_matches(step, v2):
        return None
    return sid


def _set_zone(v2: dict, zone: str) -> None:
    for s in _main(v2):
        if s.get("type") in RUN_TYPES:
            s["zone"] = zone
            s.pop("target", None)


def apply_save(v2: dict, name: Optional[str], *, new_type: Optional[str] = None, old_v2: Optional[dict] = None,
               ladder_state: Optional[dict] = None, ctx: Optional[dict] = None) -> dict[str, Any]:
    """The single reclassification step. Returns {session_v2, name, changed_from, ladder_state}."""
    out = copy.deepcopy(v2)
    prev = old_v2 if isinstance(old_v2, dict) else v2
    old_label = label(prev)
    kind = out.get("kind")
    custom = not _is_auto_name(name, prev)
    changed = False

    if new_type:
        if new_type not in TYPES:
            raise ValueError(f"unknown session type: {new_type}")
        tkind, slot, variant, sub = TYPES[new_type]
        if tkind == kind or (kind in ("strength", "plyo") and tkind in ("strength", "plyo")):
            changed = (out.get("slot"), out.get("variant")) != (slot, variant)
            out.update({"slot": slot, "variant": variant})
            out["kind"] = tkind
            if sub:
                out["run_subtype"] = sub
            if kind == "run" and slot in _SLOT_RPE_ZONE:
                _set_zone(out, _SLOT_RPE_ZONE[slot] if slot != "intervals" else "hard")
                if slot == "threshold" and variant == "threshold_reps":
                    _set_zone(out, "threshold")
            changed = True if changed else bool(new_type)
    elif kind == "run" and out.get("slot") in _FITS:
        zone = _main_zone(out)
        if zone and zone not in _FITS[out["slot"]]:
            slot, variant, sub = {"easy": ("easy", "easy", "easy"), "steady": ("long", "long_easy", "long"),
                                  "tempo": ("threshold", "tempo", "tempo"),
                                  "threshold": ("threshold", "threshold_reps", "threshold"),
                                  "hard": ("intervals", "vo2_reps", "intervals"),
                                  "race_pace": ("race_pace", "goal_pace_blocks", "race_pace")}[zone]
            out.update({"slot": slot, "variant": variant, "run_subtype": sub})
            changed = True

    if changed and out.get("kind") == "run":
        out["ladder_step"] = _enter_ladder(out, ladder_state)
        if not out["ladder_step"]:
            out.pop("ladder_step", None)
        step = slot_catalog.get_step(out.get("ladder_step") or "")
        zone = step["zone"] if step else _SLOT_RPE_ZONE.get(out.get("slot"), "easy")
        out["target_rpe"] = ZONE_PLAN_RPE.get(zone, 3)
        out["why"] = (f"{step['id']} {step['label']}" if step else
                      _WHY.get(out.get("variant") or "", _WHY.get(out.get("slot") or "", "")))
        out.pop("target_tss", None)  # the estimate follows the new sections
    elif changed:
        out.pop("ladder_step", None)
        out["why"] = _WHY.get(out.get("variant") or "") or out.get("why")

    if kind == "run" and (changed or out.get("sections") != prev.get("sections")):
        out.pop("distance_km", None)  # #2343 km follows the sections (re-derived below when thresholds exist)
    if changed and kind == "run":
        rename_main_sections(out)
    m = derived_minutes(out)
    if m:
        out["duration_minutes"] = m
    out = synced(out, ctx)

    new_label = label(out)
    if changed and new_label != old_label:
        out["changed_from"] = old_label
    elif changed and old_label == new_label:
        pass  # nothing visible moved; keep any earlier note
    new_name = _auto_name(out) if (changed and not custom) else name
    return {"session_v2": out, "name": new_name, "changed_from": out.get("changed_from"),
            "ladder_state": ladder_state}


def rename_main_sections(out: dict) -> None:
    """A main run section still carrying a type's own name takes the new type's name (#2333, #2343)."""
    auto = set(_SLOT_NAME.values()) | {"Recovery", "Main"}
    for sec in out.get("sections") or []:
        if sec.get("type") == "run_main" and sec.get("name") in auto:
            sec["name"] = "Recovery" if out.get("variant") == "recovery" else _SLOT_NAME.get(out.get("slot"), sec["name"])


# ── #2333 editor type switch ────────────────────────────────────────────────────

TYPE_LABELS: dict[str, str] = {
    "easy": "Easy", "tempo": "Tempo", "threshold": "Threshold", "intervals": "Intervals",
    "race_pace": "Race pace", "long": "Long", "easy_strides": "Easy + strides", "recovery": "Recovery",
    "A_lower": "Lower (A)", "B_upper_core": "Upper / core (B)", "light": "Light", "plyo": "Plyo",
    "mobility": "Mobility",
}
TYPE_GROUPS = (("Run", ["easy", "tempo", "threshold", "intervals", "race_pace", "long", "easy_strides", "recovery"]),
               ("Strength", ["A_lower", "B_upper_core", "light"]), ("Plyo", ["plyo"]),
               ("Mobility", ["mobility"]))
_KIND_GROUP = {"run": ("Run",), "strength": ("Strength", "Plyo"), "plyo": ("Strength", "Plyo"), "mobility": ("Mobility",)}


def type_key(v2: Any) -> Optional[str]:
    """The type key (``TYPES``) a stored session currently is, from its slot and variant."""
    if not isinstance(v2, dict):
        return None
    if v2.get("kind") == "mobility":
        return "mobility"
    for key, (_k, slot, variant, _s) in TYPES.items():
        if (v2.get("slot"), v2.get("variant")) == (slot, variant):
            return key
    return None


def _same_family(kind: Optional[str], tkind: str) -> bool:
    return tkind == kind or (kind in ("strength", "plyo") and tkind in ("strength", "plyo"))


def type_options(*, only: Optional[str] = None, done_kind: Optional[str] = None) -> list[dict]:
    """The type list in groups. ``only`` ("strength") limits it to that group; ``done_kind`` (a done session keeps
    its kind) to the types it may take, so a choice never ends in an error."""
    groups = TYPE_GROUPS
    if only:
        groups = tuple(g for g in groups if g[0].lower() == only.lower())
    if done_kind:
        groups = tuple(g for g in groups if g[0] in _KIND_GROUP.get(done_kind, ()))
    return [{"group": g, "types": [{"key": k, "label": TYPE_LABELS[k]} for k in keys]} for g, keys in groups]


_KIND_FOR_TYPE = {"run": "run", "strength": "strength", "plyo": "plyo", "mobility": "mobility"}
_KEEP_TYPES = ("race", "rest", "stretch")


def session_type_for(v2: Any, current: Optional[str]) -> Optional[str]:
    """#2413 The one owner of a planned session's ``session_type``: it follows the kind of the saved session.
    Race, rest and stretch rows keep theirs; a session without a kind keeps what it has."""
    kind = v2.get("kind") if isinstance(v2, dict) else None
    if kind not in _KIND_FOR_TYPE or (current or "").lower() in _KEEP_TYPES:
        return current
    return _KIND_FOR_TYPE[kind]


def _own_sections(v2: Any) -> list[dict]:
    """The sections the user would lose: warmup and cooldown are padding, not content."""
    if not isinstance(v2, dict):
        return []
    return [x for x in v2.get("sections") or [] if isinstance(x, dict) and x.get("type") not in ("warmup", "cooldown")]


def has_content(v2: Any) -> bool:
    """True when a session holds something the user would lose: exercises, or a timed run section."""
    run = isinstance(v2, dict) and v2.get("kind") == "run"
    for s in _own_sections(v2):
        p = s.get("params") if isinstance(s.get("params"), dict) else {}
        if s.get("exercises") or (run and any(_num(p.get(k)) and p[k] > 0 for k in ("minutes", "distance_km"))):
            return True
    return False


def _ladder_content(out: dict, ladder_state: Optional[dict], ctx: Optional[dict]) -> Optional[dict]:
    """The user's current ladder step built as sections, when the new type is a ladder slot."""
    from backend.services import session_builder
    from backend.services.run_derive import lean_section
    from backend.services.session_schema import validate_session

    slot = out.get("slot")
    sid = ((ladder_state or {}).get(slot) or {}).get("step") if slot in slot_catalog.LADDERS else None
    step = slot_catalog.get_step(sid or "")
    if not step or step["slot"] != slot or ctx is None:
        return None
    built = session_builder.build_quality(step, ctx.get("thresholds") or {}, ctx.get("zones"))
    cand = copy.deepcopy(out)
    cand["sections"] = [lean_section(s, slot=slot) for s in built["sections"]]
    cand.update({"ladder_step": sid, "variant": step["variant"], "run_subtype": TYPES.get(
        next((k for k, v in TYPES.items() if v[1] == slot and v[2] == step["variant"]), ""), (0, 0, 0, None))[3]
        or cand.get("run_subtype")})
    cand["target_rpe"] = ZONE_PLAN_RPE.get(step["zone"], 6)
    cand["why"] = f"{sid} {step['label']}"
    cand.pop("target_tss", None)
    cand.pop("distance_km", None)
    cand = synced(cand, ctx)
    return None if validate_session(cand) else cand


def reclassify(v2: dict, name: Optional[str], old_v2: dict, *, ladder_state: Optional[dict] = None,
               ctx: Optional[dict] = None) -> dict[str, Any]:
    """#2343 Unsaved reclassification after a sections / zone edit: what ``apply_save`` would store, plus a notice.

    Same owner as the type pill and the save; ``changed`` is False when the edit stays in the same type."""
    kind = v2.get("kind")
    old_label = label(old_v2)
    custom = not _is_auto_name(name, old_v2)
    base = {k: x for k, x in v2.items() if k != "target_tss"} if v2.get("sections") != old_v2.get("sections") else v2
    res = apply_save(base, name, old_v2=old_v2, ladder_state=ladder_state, ctx=ctx)
    out = res["session_v2"]
    changed = (out.get("slot"), out.get("variant")) != (old_v2.get("slot"), old_v2.get("variant"))
    new_label = label(out)
    notice = None
    if changed:
        notice = f"You changed this from {old_label or 'its old type'} to {new_label or 'a new type'}."
        notice += " The name, label, zone and RPE changed with it." if not custom else " The label, zone and RPE changed with it."
    return {"session_v2": out, "name": res["name"], "label": new_label, "type_key": type_key(out),
            "zone": _main_zone(out) if kind == "run" else None, "rpe": out.get("target_rpe"), "notice": notice,
            "changed": changed, "changed_from": out.get("changed_from")}


def _change_kind(v2: dict, name: Optional[str], new_type: str, *, ladder_state, ctx, starter) -> dict[str, Any]:
    """#2413 A change to another kind (or a first pick on a new session): the new type's starter content replaces
    the sections; the notes and a name the user typed stay. ``confirm`` is set when content would be lost."""
    from backend.services import session_starter
    from backend.services.session_schema import SCHEMA_VERSION

    tkind, slot, variant, _sub = TYPES[new_type]
    old_kind = v2.get("kind")
    had = has_content(v2)
    n_old = len([x for x in _own_sections(v2) if x.get("exercises") or old_kind == "run"]) or 1
    custom = not _is_auto_name(name, v2)
    base: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "kind": tkind, "slot": slot,
                            "variant": variant,
                            "sections": session_starter.starter_sections(tkind, new_type, ctx, starter)}
    if v2.get("notes"):
        base["notes"] = v2["notes"]
    res = apply_save(base, name if custom else None, new_type=new_type, old_v2=base, ladder_state=ladder_state,
                     ctx=ctx)
    out, new_name = res["session_v2"], res["name"]
    out.pop("changed_from", None)
    if tkind == "run" and slot in slot_catalog.LADDERS and not out.get("ladder_step"):
        cand = _ladder_content(out, ladder_state, ctx)
        if cand:
            out = cand
            new_name = name if custom else _auto_name(out)
    elif tkind == "run":
        rename_main_sections(out)
        new_name = name if custom else _auto_name(out)
    if not custom and tkind != "run":
        new_name = _auto_name(out)
    new_label = label(out) or TYPE_LABELS[new_type]
    confirm = None
    if had:
        word = f"{old_kind} section" + ("" if n_old == 1 else "s")
        confirm = {"title": f"Change to {TYPE_LABELS[new_type]}?",
                   "body": f"Your {n_old} {word} will be replaced.", "yes": "Change type", "no": "Keep"}
    return {"session_v2": out, "name": new_name, "label": new_label, "type_key": new_type,
            "zone": _main_zone(out) if tkind == "run" else None, "rpe": out.get("target_rpe"),
            "notice": f"Changed to {TYPE_LABELS[new_type]}. The name, label, zone and RPE changed with it." if had else None,
            "sections_replaced": True, "kind_changed": True, "confirm": confirm,
            "focus_exercise": tkind != "run", "changed_from": None}


def change_type(v2: dict, name: Optional[str], new_type: str, *, ladder_state: Optional[dict] = None,
                ctx: Optional[dict] = None, starter: Optional[dict] = None, done: bool = False) -> dict[str, Any]:
    """Unsaved type change for the editor: the whole session as the save would store it, plus a notice.

    Any type can follow any other on a planned session. A done session keeps its kind (``ValueError``)."""
    if new_type not in TYPES:
        raise ValueError(f"unknown session type: {new_type}")
    kind = v2.get("kind")
    if not _same_family(kind, TYPES[new_type][0]):
        if done:
            raise ValueError("A done session keeps its type.")
        return _change_kind(v2, name, new_type, ladder_state=ladder_state, ctx=ctx, starter=starter)
    custom = not _is_auto_name(name, v2)
    old_label = label(v2)
    res = apply_save(v2, name, new_type=new_type, old_v2=v2, ladder_state=ladder_state, ctx=ctx)
    out, new_name, replaced = res["session_v2"], res["name"], False
    if kind == "run" and out.get("slot") in slot_catalog.LADDERS and not out.get("ladder_step"):
        cand = _ladder_content(out, ladder_state, ctx)
        if cand:
            out, replaced = cand, True
            new_name = name if custom else _auto_name(out)
    if kind == "run" and not replaced:  # a main section still carrying the old type's own name takes the new one
        rename_main_sections(out)
    new_label = label(out)
    if new_label != old_label:
        out["changed_from"] = old_label
    notice = f"You changed this from {old_label or 'its old type'} to {new_label or TYPE_LABELS[new_type]}."
    if kind == "run":
        if v2.get("ladder_step") and not out.get("ladder_step"):
            notice += f" It no longer counts as your {v2.get('slot')} ladder session; your ladder stays at {v2['ladder_step']}."
        elif out.get("ladder_step"):
            notice += f" It uses your current ladder step {out['ladder_step']}."
    notice += " The name, label, zone and RPE changed with it." if not custom else " The label, zone and RPE changed with it."
    return {"session_v2": out, "name": new_name, "label": new_label, "type_key": type_key(out),
            "zone": _main_zone(out), "rpe": out.get("target_rpe"), "notice": notice,
            "sections_replaced": replaced, "changed_from": out.get("changed_from")}
