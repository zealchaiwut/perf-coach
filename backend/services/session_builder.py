"""T-1 layer 2: turn each drafted slot into a personal session (rule-based, no LLM).

Pure rule functions (no DB) plus ``load_context`` (a fixed number of queries, none in a loop).
Owners are imported, never copied: zones/ratios from the athlete profile (``lap_classify.BANDS``),
ladders and steps from ``slot_catalog``, step rules from ``ladder_state``, run TSS/km from
``week_slots``. Numbers come from here only, never from JS or an LLM.

Feedback rules (spec "Feedback rules") apply ONLY when drafting a week after the current one;
missed sessions are skipped (they neither count nor break a "2 in a row"), never made up.
"""
from __future__ import annotations

import copy
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from backend.services import slot_catalog
from backend.services.lap_classify import BANDS
from backend.services.week_slots import band_ratio

# ── tunables (spec numbers) ──────────────────────────────────────────────────
LONG_GROWTH = 0.10
LONG_CAP_MIN = 150
LONG_FLOOR_MIN = 60
EASY_CUT = 0.125            # RPE rule: easy runs -10-15%
RPE_OVER = 2                # "2+ above plan"
LONG_RPE_HARD = 8
TSB_VERY_LOW = -25.0
EQUIPMENT_EXCLUDE = ("machine", "cable", "smith", "leg press", "lat pulldown", "band", "kettlebell",
                     "bosu", "trx")
PHASE_STRENGTH = {  # RPE, reps, set factor
    "base": (7.5, 6, 1.25),  # V-2: RPE 7-8, more sets than in season
    "build": (7.5, 5, 1.0), "peak": (8.0, 4, 1.0), "easier": (7.0, 6, 0.8),
    "deload": (6.5, 6, 0.8), "taper": (6.0, 6, 1.0), "mini_taper": (6.0, 6, 1.0), "race_week": (6.0, 6, 1.0),
}


# ── formatting ──────────────────────────────────────────────────────────────

def fmt_pace(s: Optional[float]) -> Optional[str]:
    if not s:
        return None
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


# ── zones → pace / power ranges ──────────────────────────────────────────────

def zone_ratios(zone: str, profile_zones: Optional[dict] = None) -> tuple[float, float, float]:
    """(low ratio, mid ratio, high ratio) of a catalog zone from the one band table.

    Open ends (easy has no floor, hard no ceiling) are mirrored around the mid ratio.
    """
    name = "hard" if zone == "vo2" else zone
    lo = hi = None
    z = (profile_zones or {}).get(name)
    if z:
        lo, hi = z.get("ratio_min"), z.get("ratio_max")
    else:
        for b, blo, bhi in BANDS:
            if b == name:
                lo, hi = blo or None, bhi
    mid = band_ratio(zone)
    lo = lo if lo else max(0.1, 2 * mid - (hi or mid))
    hi = hi if hi else 2 * mid - lo
    return lo, mid, hi


def zone_target(zone: str, thresholds: dict, profile_zones: Optional[dict] = None) -> dict[str, Any]:
    """Pace range (s/km, slow..fast, mid) and power range (W) for a zone from the athlete thresholds."""
    lo, mid, hi = zone_ratios(zone, profile_zones)
    pace = (thresholds.get("threshold_pace") or {}).get("value")
    cp = (thresholds.get("cp") or {}).get("value")
    out: dict[str, Any] = {"zone": zone, "pace": None, "power": None}
    if pace:
        out["pace"] = {"slow_s_per_km": round(pace / lo), "fast_s_per_km": round(pace / hi),
                       "mid_s_per_km": round(pace / mid)}
        out["pace_text"] = f"{fmt_pace(pace / hi)}–{fmt_pace(pace / lo)}/km"  # fast–slow, as the board reads (#2322)
    if cp:
        out["power"] = {"min_w": round(cp * lo), "max_w": round(cp * hi), "mid_w": round(cp * mid)}
        out["power_text"] = f"{round(cp * lo)}–{round(cp * hi)} W"
    return out


def _segment(kind: str, name: str, minutes: float, zone: str, thresholds, zones, **extra) -> dict:
    tgt = zone_target(zone, thresholds, zones)
    mid = (tgt["pace"] or {}).get("mid_s_per_km")
    km = round(minutes * 60 / mid, 2) if mid else None  # distance = minutes ÷ mid pace
    return {"kind": kind, "name": name, "minutes": round(minutes, 1), "zone": zone, "km": km,
            "pace": tgt["pace"], "power": tgt["power"], "pace_text": tgt.get("pace_text"),
            "power_text": tgt.get("power_text"), **extra}


def _section(seg: dict, stype: str, **params) -> dict:
    p = {"minutes": seg["minutes"], **params}
    if seg["pace"]:
        p["pace_target"] = fmt_pace(seg["pace"]["mid_s_per_km"])
    if seg["power"]:
        p["power_target"] = seg["power"]["mid_w"]
    if seg["km"]:
        p["distance_km"] = seg["km"]
    return {"type": stype, "name": seg["name"], "params": p,
            "target": {k: seg[k] for k in ("zone", "km", "pace", "power", "pace_text", "power_text")}}


def _work_minutes(step: dict, mid_pace: Optional[float], ratio_pace: float) -> float:
    unit, work = step.get("work_unit") or "min", float(step["work"])
    if unit == "min":
        return work
    if unit == "s":
        return work / 60.0
    return work / 1000.0 * (mid_pace or ratio_pace) / 60.0


def ladder_title(step: dict) -> str:
    """Board style: 5 × 1 km, 2 × 15 min tempo, 5 × 6 min threshold, 20 min tempo."""
    from backend.services.week_slots import work_label

    reps, wl = int(step["reps"]), work_label(step)
    base = f"{reps} × {wl}" if reps > 1 else wl
    if step["slot"] == "threshold":
        return base + (" tempo" if step["variant"] == "tempo" else " threshold")
    if step["slot"] == "race_pace":
        return base + " at race pace" if step["variant"] != "taper_sharpener" else f"Sharpener {base}"
    return base


def build_quality(step: dict, thresholds: dict, zones: Optional[dict] = None) -> dict[str, Any]:
    """Warm-up, work reps, jog recoveries and cool-down with pace/power ranges and distance."""
    zone = step["zone"]
    wtgt = zone_target(zone, thresholds, zones)
    mid = (wtgt["pace"] or {}).get("mid_s_per_km")
    default_pace = (thresholds.get("threshold_pace") or {}).get("value") or 360
    work_min = _work_minutes(step, mid, default_pace / band_ratio(zone))
    reps = int(step["reps"])
    sections = [_section(_segment("warmup", "Warm-up", step.get("warmup_min", 15), "easy", thresholds, zones),
                         "warmup")]
    total_km = sections[0]["target"]["km"] or 0.0
    work = _segment("work", ladder_title(step), work_min, zone, thresholds, zones, reps=reps)
    rec_s = int(step.get("recovery") or 0)
    sec = _section(work, "interval" if reps > 1 else "run_main", **({"rounds": reps} if reps > 1 else {}))
    if reps > 1:
        if step.get("work_unit") in ("m", "km"):  # #2322 store the work as the athlete set it, never as derived seconds
            sec["params"]["work_m"] = round(float(step["work"]) * (1000 if step["work_unit"] == "km" else 1))
        else:
            sec["params"]["work_s"] = round(work_min * 60)
        sec["params"]["rest_s"] = rec_s
        sec["params"]["minutes"] = round(work_min * reps + rec_s * (reps - 1) / 60.0, 1)
        sec["params"].pop("pace_target", None)
        sec["params"].pop("power_target", None)
        sec["params"].pop("distance_km", None)
        sec["target"]["pace_text"], sec["target"]["power_text"] = work["pace_text"], work["power_text"]
    sections.append(sec)
    total_km += (work["km"] or 0.0) * reps
    if reps > 1 and rec_s:
        rec = _segment("recovery", "Jog recovery", rec_s / 60.0, "easy", thresholds, zones)
        total_km += (rec["km"] or 0.0) * (reps - 1)
    cd = _segment("cooldown", "Cool-down", step.get("cooldown_min", 10), "easy", thresholds, zones)
    sections.append(_section(cd, "cooldown"))
    total_km += cd["km"] or 0.0
    minutes = (step.get("warmup_min", 15) + step.get("cooldown_min", 10) + work_min * reps
               + max(0, reps - 1) * rec_s / 60.0)
    return {"title": ladder_title(step), "sections": sections, "minutes": round(minutes),
            "km": round(total_km, 1)}


def build_easy(minutes: float, thresholds: dict, zones: Optional[dict] = None, strides: bool = False) -> dict:
    seg = _segment("main", "Easy", minutes, "easy", thresholds, zones)
    secs = [_section(seg, "run_main")]
    if strides:
        secs.append({"type": "run_main", "name": "Strides", "params": {"minutes": 4}})
    return {"title": f"Easy {int(round(minutes))} min" + (" + strides" if strides else ""),
            "sections": secs, "minutes": round(minutes), "km": round(seg["km"] or 0.0, 1)}


# ── long run ────────────────────────────────────────────────────────────────

def long_variant(phase: str, weeks_to_a: Optional[int], *, no_race_pace: bool = False,
                 stage: Optional[str] = None) -> str:
    """Variant by phase and weeks to the A race (spec: race pace in the last 6-8 weeks)."""
    if phase in ("taper", "mini_taper", "race_week", "recovery", "easier"):
        return "long_easy"
    if weeks_to_a is not None and 3 <= weeks_to_a <= 8 and not no_race_pace:
        return "long_race_pace"
    if phase == "peak" or stage in ("mid", "late"):
        return "long_progression"
    return "long_easy"


def long_minutes(recent_longest_min: Optional[float], *, repeat: bool = False,
                 fallback: Optional[float] = None, last_planned: Optional[float] = None) -> tuple[int, str]:
    """(minutes, why). Recent longest + at most 10%, cap ~150; ``repeat`` keeps the length."""
    if recent_longest_min is None:
        return int(round(fallback or LONG_FLOOR_MIN)), "No recent long run: using the week's budget"
    base = float(last_planned if repeat and last_planned else recent_longest_min)
    if repeat:
        return int(round(base)), f"Repeat {int(round(base))} min · long run felt hard or was cut short"
    m = slot_catalog.max_long_minutes(base)
    m = max(LONG_FLOOR_MIN, min(m, max(LONG_CAP_MIN, base)))
    pct = round((m / base - 1) * 100) if base else 0
    return int(round(m)), f"Recent longest {int(round(base))} min → +{pct}%"


def long_why(st: dict, ctx: dict[str, Any]) -> Optional[str]:
    """The why for the FINAL long-run minutes (week caps may shrink it after sizing): never contradicts the number."""
    recent = (((ctx.get("profile") or {}).get("history") or {}).get("longest_run_4w") or {}).get("minutes")
    mins = st.get("duration_minutes")
    if not recent or not mins:
        return None
    recent, mins = float(recent), int(mins)
    if "Repeat" in (st.get("why") or ""):
        return st["why"]
    pct = round((mins / recent - 1) * 100)
    if mins < round(recent):
        return f"Recent longest {int(round(recent))} min → {mins} min · held to the week's share of TSS"
    return f"Recent longest {int(round(recent))} min → +{pct}%"


def build_long(variant: str, minutes: int, thresholds: dict, zones: Optional[dict] = None,
               step_id: Optional[str] = None) -> dict:
    steady = 25 if variant == "long_progression" else 0
    blocks: list[dict] = []
    race: Optional[dict] = None
    if variant == "long_race_pace" and step_id:
        race = slot_catalog.get_step(step_id)
    if race:
        work = race["reps"] * race["work"] + max(0, race["reps"] - 1) * race["recovery"] / 60
        easy = max(minutes - work, 0)
        blocks.append(_section(_segment("main", "Easy", easy, "easy", thresholds, zones), "run_main"))
        blocks.append(_section(_segment("work", f"{race['reps']} × {race['work']} min race pace", work,
                                        "tempo", thresholds, zones), "run_main"))
        blocks[-1]["target"]["zone"] = "race_pace"  # #2322 derived from the goal race pace on read
    elif steady:
        blocks.append(_section(_segment("main", "Easy", minutes - steady, "easy", thresholds, zones), "run_main"))
        blocks.append(_section(_segment("main", f"Last {steady} min steady", steady, "steady", thresholds, zones),
                               "run_main"))
    else:
        blocks.append(_section(_segment("main", "Easy", minutes, "easy", thresholds, zones), "run_main"))
    km = round(sum(b["target"]["km"] or 0 for b in blocks), 1)
    return {"title": f"Long {int(minutes)} min", "sections": blocks, "minutes": int(minutes), "km": km}


# ── strength ────────────────────────────────────────────────────────────────

def strength_variant(phase: str, index: int) -> str:
    """A / B alternate in build and peak; Light in deload (easier) and taper."""
    if phase in ("easier", "mini_taper", "taper", "race_week", "deload"):
        return "light"
    return "A_lower" if index % 2 == 0 else "B_upper_core"


def _equipment_ok(name: str) -> bool:
    low = name.lower()
    return not any(w in low for w in EQUIPMENT_EXCLUDE)


_TAG_VARIANT = {"strength_a": "A_lower", "strength_b": "B_upper_core", "strength_light": "light"}


def templates_from_tagged(tagged: Optional[dict]) -> Optional[dict]:
    """T-2 tagged templates ({tag: spec with sections}) -> {variant: {exercises, ...}} for ``build_strength``.

    A variant with no tagged template falls back to ``slot_catalog.FALLBACK_STRENGTH`` for that variant only.
    """
    if not tagged:
        return None
    out: dict[str, dict] = {}
    for tag, variant in _TAG_VARIANT.items():
        spec = tagged.get(tag)
        if not spec:
            continue
        exs = []
        for sec in spec.get("sections") or []:
            for e in sec.get("exercises") or []:
                sets = e.get("sets") or []
                if not e.get("name") or not isinstance(sets, list) or not sets:
                    continue
                first = sets[0] or {}
                item: dict[str, Any] = {"name": e["name"], "sets": len(sets)}
                if first.get("time_s") is not None:
                    item["hold_s"] = first["time_s"]
                else:
                    item["reps"] = first.get("reps") or 8
                    item["rpe"] = first.get("rpe") or 7
                exs.append(item)
        if exs:
            out[variant] = {"duration_minutes": spec.get("duration_minutes") or 40,
                            "target_tss": spec.get("target_tss") or 25, "exercises": exs,
                            "title": spec.get("name"), "sections": spec.get("sections")}
    return out or None


_STRENGTH_TITLES = {"A_lower": "Strength A · lower", "B_upper_core": "Strength B · upper/core",
                    "light": "Light strength"}


def _strength_minutes(sections: list, stored: Any = None) -> int:
    """#2346: minutes from the sets (session_schema owner); a stored duration only when there are no sets."""
    from backend.services.session_schema import strength_minutes

    m = strength_minutes({"kind": "strength", "sections": sections})
    return m if m is not None else int(stored or 0)


def build_strength(variant: str, phase: str, last_sets: Optional[dict] = None,
                   templates: Optional[dict] = None) -> dict:
    """Sets × reps @ RPE by phase, no weights; ``last_sets`` gives a hint only (never a suggested kg)."""
    from backend.services.strength_detail import _norm

    tmpl = (templates or {}).get(variant) or slot_catalog.FALLBACK_STRENGTH[variant]
    rpe, reps, factor = PHASE_STRENGTH.get(phase, PHASE_STRENGTH["build"])
    exs, hints = [], {}
    if tmpl.get("sections"):  # X-4: a tagged template keeps its sections and prescription as written
        secs = []
        for sec in tmpl["sections"]:
            sx = []
            for e in sec.get("exercises") or []:
                if not e.get("name") or not _equipment_ok(e["name"]):
                    continue
                item = {k: v for k, v in e.items() if k != "hint"}
                last = (last_sets or {}).get(_norm(e["name"]))
                if last and last.get("kg") is not None:
                    hint = f"last {last['kg']:g} kg × {last['reps']}" + (f" @ {last['rpe']:g}" if last.get("rpe") else "")
                    item["hint"] = hint
                    hints[e["name"]] = hint
                sx.append(item)
            if sx:
                secs.append({**{k: v for k, v in sec.items() if k != "exercises"}, "exercises": sx})
        if secs:
            return {"title": tmpl.get("title") or _STRENGTH_TITLES[variant], "sections": secs,
                    "minutes": _strength_minutes(secs, tmpl.get("duration_minutes")), "hints": hints,
                    "template_fallback": False}
    for e in tmpl["exercises"]:
        if not _equipment_ok(e["name"]):
            continue
        item: dict[str, Any] = {"name": e["name"]}
        if "hold_s" in e:
            item["sets"] = [{"time_s": e["hold_s"], **({"side": e["side"]} if e.get("side") else {})}
                            for _ in range(max(1, round(e["sets"] * factor)))]
        else:
            main = e.get("rpe", 0) >= 8 or e is tmpl["exercises"][0]
            r = reps if main and variant != "light" else e["reps"]
            n = max(1, round(e["sets"] * factor))
            item["sets"] = [{"reps": r, "rpe": e["rpe"] if variant == "light" else rpe,
                             **({"side": e["side"]} if e.get("side") else {})} for _ in range(n)]
        last = (last_sets or {}).get(_norm(e["name"]))
        if last and last.get("kg") is not None:
            hint = f"last {last['kg']:g} kg × {last['reps']}" + (f" @ {last['rpe']:g}" if last.get("rpe") else "")
            item["hint"] = hint
            hints[e["name"]] = hint
        exs.append(item)
    secs = [{"type": "straight", "name": "Main", "params": {}, "exercises": exs}]
    return {"title": _STRENGTH_TITLES[variant], "sections": secs,
            "minutes": _strength_minutes(secs, tmpl.get("duration_minutes")), "hints": hints,
            "template_fallback": True}


# ── plyo ────────────────────────────────────────────────────────────────────

def plyo_step(phase: str, stage: Optional[str]) -> Optional[str]:
    """P step by block week: early P1, mid P2, late P3, peak P4; none in taper / deload."""
    if phase not in ("build", "peak"):
        return None
    if phase == "peak":
        return "P4"
    return {"early": "P1", "mid": "P2", "late": "P3"}.get(stage or "mid", "P2")


def build_plyo(step_id: str) -> dict:
    st = slot_catalog.get_step(step_id)
    exs = [{"name": n, "sets": [{"reps": int(st["work"])} for _ in range(int(st["reps"]))]}
           for n in st["exercises"]]
    return {"title": f"Plyo {step_id}", "sections": [{"type": "straight", "name": st["label"], "params": {},
                                                       "exercises": exs}], "minutes": 20}


# ── feedback rules ──────────────────────────────────────────────────────────

def _counted(history: list[dict]) -> list[dict]:
    """Newest first, missed (and downgraded-to-lower-type) sessions skipped: they neither count nor break a run."""
    return [h for h in history if not h.get("missed") and not h.get("downgraded")]


def feedback_rules(history: list[dict], *, checkin: Optional[dict] = None, pain_flags: Optional[list] = None,
                   tsb: Optional[float] = None) -> dict[str, Any]:
    """Signals from recent sessions -> adjustments for the NEXT week's draft.

    ``history`` is newest first: {slot, rpe, planned_rpe, cut_short, missed, downgraded}.
    Single bad sessions trigger nothing (two in a row). Every adjustment lists its reason.
    """
    fb: dict[str, Any] = {"easy_scale": 1.0, "quality_repeat": False, "long_repeat": False,
                          "no_race_pace": False, "no_plyo": False, "first_quality_easy": False,
                          "second_quality_easy": False, "drop_hard_day": False, "reasons": [],
                          "repeat_slots": [], "calf_work": False, "by_rule": {}}
    seen = _counted(history)
    last2 = seen[:2]
    if len(last2) == 2 and all(h.get("rpe") is not None and h.get("planned_rpe") is not None
                               and h["rpe"] - h["planned_rpe"] >= RPE_OVER for h in last2):
        fb["easy_scale"] = 1 - EASY_CUT
        fb["quality_repeat"] = True
        fb["reasons"].append("Adjusted: RPE 2+ above plan on 2 sessions in a row")
        fb["by_rule"]["rpe"] = fb["reasons"][-1]
    longs = [h for h in seen if h.get("slot") == "long"][:2]
    if len(longs) == 2 and all((h.get("rpe") or 0) >= LONG_RPE_HARD or h.get("cut_short") for h in longs):
        fb["long_repeat"] = fb["no_race_pace"] = True
        fb["reasons"].append("Adjusted: long run RPE 8+ or cut short twice in a row")
        fb["by_rule"]["long"] = fb["reasons"][-1]
    # a missed quality repeats its step; a missed long keeps its length (no +10%)
    for h in history:
        if h.get("missed") or h.get("downgraded"):
            slot = h.get("slot")
            if slot in slot_catalog.LADDERS and slot not in fb["repeat_slots"]:
                fb["repeat_slots"].append(slot)
            if slot == "long":
                fb["long_repeat"] = True
    pain = [p for p in (pain_flags or []) if p.get("severity") in ("real", "light")]
    if pain:
        fb["no_plyo"] = fb["first_quality_easy"] = True
        fb["reasons"].append(f"Adjusted: {pain[0]['area']} note"
                             + (f" on {pain[0]['origin']}" if pain[0].get("origin") else ""))
        fb["by_rule"]["pain"] = fb["reasons"][-1]
    if checkin and (checkin.get("feet") or 0) >= 2:
        fb["no_plyo"] = fb["calf_work"] = True
        fb["reasons"].append("Adjusted: feet 2+ in the check-in")
        fb["by_rule"]["feet"] = fb["reasons"][-1]
    if checkin and (checkin.get("bed_bucket") == "0-2" or checkin.get("motivation") == "low"):
        fb["second_quality_easy"] = True
        fb["reasons"].append("Adjusted: poor sleep or low motivation")
        fb["by_rule"]["sleep"] = fb["reasons"][-1]
    if tsb is not None and tsb < TSB_VERY_LOW:
        fb["drop_hard_day"] = True
        fb["reasons"].append("Adjusted: freshness very low")
        fb["by_rule"]["tsb"] = fb["reasons"][-1]
    return fb


def resolve_ladder_step(slot: str, allowed: tuple[str, ...], state_step: Optional[str],
                        fb: Optional[dict] = None, source: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
    """(step id, why) from the stored ladder state; None = keep the budget-sized pick.

    Step moves already happened at review (ladder_state.on_session_reviewed); here a repeat
    signal keeps the stored step, otherwise the stored step is the one to draft.
    """
    ids = [s["id"] for s in slot_catalog.ladder(slot)]
    if not state_step or state_step not in ids:
        return None, None
    why = f"{state_step} · " + ("Unconfirmed start" if source == "suggested" else "stored ladder step")
    if fb and (fb.get("quality_repeat") or slot in fb.get("repeat_slots", [])):
        why = f"Repeat {state_step} · last session missed or ran hard"
    return state_step, why


# ── context + enrich ────────────────────────────────────────────────────────

def load_context(db, user_id: uuid.UUID, ws: date, today: date, profile: dict) -> dict[str, Any]:
    """Everything layer 2 needs for one week in a fixed number of queries (no query in a loop)."""
    from backend.models import PlannedSession, Workout
    from backend.services import ladder_state

    stored = ladder_state.get_state(db, user_id)
    state = {s: v["step"] for s, v in stored.items()}
    source = {s: v["source"] for s, v in stored.items()}
    since = ws - timedelta(days=28)
    rows = (db.query(PlannedSession)
            .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date >= since,
                    PlannedSession.planned_date < min(ws, today))
            .order_by(PlannedSession.planned_date.desc()).all())
    wids = [r.matched_workout_id for r in rows if r.matched_workout_id]
    wmap = {w.id: w for w in db.query(Workout).filter(Workout.id.in_(wids)).all()} if wids else {}
    history = []
    for r in rows:
        v2 = r.session_v2 if isinstance(r.session_v2, dict) else {}
        slot = v2.get("slot") or (r.structure or {}).get("slot")
        if slot not in ("long", "threshold", "intervals", "race_pace", "easy"):
            continue
        w = wmap.get(r.matched_workout_id)
        missed = r.status in ("skipped", "missed") or (w is None and r.status != "done" and r.skip_reason is not None)
        history.append({"slot": slot, "date": r.planned_date.isoformat(),
                        "rpe": getattr(w, "session_effort", None), "planned_rpe": v2.get("target_rpe"),
                        "cut_short": bool(r.short_reason), "missed": bool(missed),
                        "downgraded": bool(w is not None and slot not in ("easy",)
                                           and (w.run_subtype or "") in ("easy", "recovery")),
                        "minutes": v2.get("duration_minutes")})
    def _tsb() -> Optional[float]:
        try:
            from backend.services.training_load import current_load
            return (current_load(str(user_id), as_of=today) or {}).get("tsb")
        except Exception:
            return None

    tsb = None
    if ws > today - timedelta(days=today.weekday()):  # feedback only applies to a week after the current one
        from backend.services import home_cache
        got = home_cache.get_or_compute(user_id, f"tsb:{today.isoformat()}", lambda: {"tsb": _tsb()})
        tsb = (got or {}).get("tsb")
    return {"profile": profile, "ladder_state": state, "ladder_source": source, "history": history, "tsb": tsb,
            "current_week": ws <= today - timedelta(days=today.weekday())}


def feedback_for_week(ctx: dict[str, Any], ws: date, today: date) -> dict[str, Any]:
    """Feedback applies only when drafting a week after the current one; the current week never changes."""
    cur = today - timedelta(days=today.weekday())
    if ws <= cur:
        return feedback_rules([])
    inp = (ctx.get("profile") or {}).get("inputs") or {}
    return feedback_rules(ctx.get("history") or [], checkin=inp.get("checkin"),
                          pain_flags=inp.get("pain_flags"), tsb=ctx.get("tsb"))


def apply_to_session(spec: dict, ctx: dict[str, Any], phase: str, stage: Optional[str],
                     strength_index: int = 0, templates: Optional[dict] = None) -> None:
    """Rewrite one drafted spec in place: schema-2 sections with ranges, board-style title, why."""
    prof = ctx["profile"]
    th, zones = prof["thresholds"], prof.get("zones")
    st = spec["structure"]
    slot, variant, step_id = st.get("slot"), st.get("variant"), st.get("ladder_step")
    why = st.get("why")
    if slot in ("threshold", "intervals", "race_pace") and step_id:
        step = slot_catalog.get_step(step_id)
        built = build_quality(step, th, zones)
        spec["name"] = (f"Race pace {built['title'].replace(' at race pace', '')}"
                        if slot == "race_pace" else built["title"])
        st["variant"] = step["variant"]
        why = why or f"{step_id} {step['label']}"
    elif slot == "easy":
        built = build_easy(st.get("duration_minutes") or 40, th, zones, strides=variant == "easy_strides")
        spec["name"] = built["title"]
        why = why or ("Easy + strides · replaces a second quality" if variant == "easy_strides"
                      else "Easy aerobic volume between hard days")
    elif slot == "long":
        built = build_long(variant or "long_easy", int(st.get("duration_minutes") or 90), th, zones, step_id)
        spec["name"] = built["title"]
        why = long_why(st, ctx) or why or "Long run sized from your recent longest"
    elif slot == "strength":
        v = strength_variant(phase, strength_index)
        built = build_strength(v, phase, prof.get("strength"), templates)
        spec["name"] = built["title"]
        st["variant"] = v
        st["template_fallback"] = bool(built.get("template_fallback"))
        from backend.services.session_schema import strength_estimate  # #2346 TSS follows the minutes
        _m, _t = strength_estimate(built["sections"], slot_catalog.BASIC_TEMPLATE_RPE)
        if _t:
            st["target_tss"] = float(_t)
            spec["estimated_tss"] = float(_t)
        why = (f"Strength {'Light' if v == 'light' else v[0]} · {phase.replace('_', ' ')} week, "
               f"RPE {PHASE_STRENGTH.get(phase, PHASE_STRENGTH['build'])[0]:g}")
    elif slot == "plyo" and step_id:
        built = build_plyo(step_id)
        spec["name"] = built["title"]
        why = why or f"{step_id} · plyo step for this block week"
    else:
        return
    if st.get("base_why"):  # V-2: a base card's why is "Base week N of M · Z2 target X min"
        why = st["base_why"]
    if variant == "recovery" and slot == "easy":
        spec["name"] = spec["name"].replace("Easy", "Recovery", 1)
    if slot == "race_pace":
        for sec in built["sections"]:
            if sec["type"] in ("interval", "run_main"):
                sec["target"]["zone"] = "race_pace"
    if st.get("kind", "run") == "run" and slot not in ("strength", "plyo"):
        from backend.services.run_derive import lean_section
        built["sections"] = [lean_section(s, slot=slot) for s in built["sections"]]  # #2322 stored lean
    st["sections"] = built["sections"]
    st["duration_minutes"] = built["minutes"]
    if "km" in built:
        st["distance_km"] = built["km"]
    st["schema_version"] = 2
    st["kind"] = slot if slot in ("strength", "plyo") else "run"
    if why:
        st["why"] = why
    spec["why"] = st.get("why")


def enrich_specs(specs: list[dict], ctx: dict[str, Any], phase: str, stage: Optional[str]) -> None:
    """Layer 2 over a drafted week. Strength A / B alternate along the strength-role days (Mon A · Tue B in the
    default layout), so a week whose Monday is off still opens on B; extra sessions continue the alternation."""
    templates = ctx.get("strength_templates")
    role_days = list(ctx.get("strength_role_days") or [])
    n = -1
    for sp in sorted(specs, key=lambda s: s["planned_date"]):
        if sp["session_type"] in ("race", "rest"):
            continue
        idx = 0
        if (sp["structure"] or {}).get("slot") == "strength":
            wd = sp["planned_date"].weekday()
            n = role_days.index(wd) if wd in role_days else n + 1
            idx = n
        apply_to_session(sp, ctx, phase, stage, idx, templates)
