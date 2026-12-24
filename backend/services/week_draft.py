"""R-1: draft planned sessions for a week from season phase + day roles."""
from __future__ import annotations

import re
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import PlannedSession, Race, User, WeekDraftDiscard
from backend.services import intensity_mix, session_builder, slot_catalog, template_slots
from backend.services.race_tss_estimate import estimate_race_tss
from backend.services import week_slots
from backend.services.week_slots import run_tss
from backend.services.session_exercises import ensure_blocks
from backend.services.session_sections import build_session_v2, mirror_structure
from backend.services.v3_load_plan import (
    monday,
    merge_v3_settings,
    plan_from_user,
    settings_from_row,
    week_from_applied,
)
from backend.utils.time import today_bangkok
from backend.models import RevampLoadSettings

PHASE_MIX = {
    "build": {"quality": 1, "long": 1, "strength": 2, "plyo": 1, "sharpener": 0, "easy": True},
    "peak": {"quality": 1, "long": 1, "strength": 2, "plyo": 1, "sharpener": 0, "easy": True},
    "easier": {"quality": 0, "long": 1, "strength": 1, "plyo": 0, "sharpener": 0, "easy": True},
    "mini_taper": {"quality": 0, "long": 0, "strength": 1, "plyo": 0, "sharpener": 1, "easy": True},
    "taper": {"quality": 1, "long": 0, "strength": 1, "plyo": 0, "sharpener": 0, "easy": True},
    "race_week": {"quality": 0, "long": 0, "strength": 0, "plyo": 0, "sharpener": 0, "easy": True},
    "recovery": {"quality": 0, "long": 0, "strength": 0, "plyo": 0, "sharpener": 0, "easy": True},
    "blocked": {"quality": 0, "long": 0, "strength": 0, "plyo": 0, "sharpener": 0, "easy": True},
}

def _iso(d: date) -> str:
    return d.isoformat()


def _role_for_day(roles: list[str], weekday: int) -> str:
    if weekday < 0 or weekday >= len(roles):
        return "run"
    return str(roles[weekday] or "run").lower()


def _spec(
    day: date,
    session_type: str,
    name: str,
    tss: float,
    *,
    minutes: int = 40,
    subtype: Optional[str] = None,
    notes: Optional[str] = None,
    structure: Optional[dict] = None,
    race: Optional[dict] = None,
) -> dict[str, Any]:
    struct = dict(structure or {})
    struct["target_tss"] = round(float(tss), 1)
    struct["duration_minutes"] = minutes
    if subtype:
        struct["run_subtype"] = subtype
    if race:
        struct["race"] = race
    if session_type in ("strength", "plyo"):
        struct = ensure_blocks(struct)
    return {
        "planned_date": day,
        "session_type": session_type,
        "name": name,
        "notes": notes,
        "plan_source": "draft",
        "structure": struct,
        "estimated_tss": round(float(tss), 1),
    }


def _race_specs_for_week(week_start: date, races: list, session: Optional[Session] = None) -> dict[date, dict]:
    out: dict[date, dict] = {}
    we = week_start + timedelta(days=6)
    for r in races:
        rd = r.race_date
        if isinstance(rd, str):
            rd = date.fromisoformat(rd[:10])
        if not (week_start <= rd <= we):
            continue
        pri = str(getattr(r, "priority", "C") or "C").upper()
        # #2113: same inputs as race_day_tss.race_estimate (C races use the goal, not the Status estimate).
        from backend.services.race_day_tss import race_estimate

        try:  # #2133: the one race estimate
            est = race_estimate(session, r) or {}
        except Exception:
            est = {}
        tss = float(est.get("tss") or 80)
        rpe = getattr(r, "planned_rpe", None)
        out[rd] = {
            "race": r,
            "priority": pri,
            "tss": tss,
            "name": r.name,
            "rpe": rpe,
            "minutes": int(round(float(est["hours"]) * 60)) if est.get("hours") else None,
        }
    return out


_BAND = 0.10
_FLOOR = 0.60
_HOURS_FLOOR = 0.6  # #2255: shortened sessions keep at least 60 % of their planned length
EASY_DROPPED_NOTE = "One easy run dropped to fit the target"
LONG_SHARE_CAP = 0.38  # #2323: share cap used to size the long run (per-user long_run_share_max overrides)
LONG_RUN_SHARE_MAX = 0.40  # X-2: warning only; longest long run vs the week's run km (per-user setting)
EASY_MAX_MIN = 60
FILL_PHASES = ('build', 'peak', 'easier')
LONG_MAX_MIN = 150
_FILL_STEP = 5
_REP_MIN = 4  # minutes one more 800 m repeat (with jog) adds
# Quality template: Intervals 6 × 800 m by default; fill may add repeats up to its own maximum (8 → 10 × ...).
_QUALITY_TEMPLATES = {"interval": {"base_reps": 6, "max_reps": 10}}


def _own_tss(s: dict, minutes: float, ctx: Optional[dict] = None) -> float:
    """A run draft's TSS from its own minutes and intensity mix (#2216), at the athlete's pace."""
    st = s["structure"] or {}
    return run_tss(minutes, st.get("run_subtype") or "easy", st.get("intensity_mix"), (ctx or {}).get("pace"))


def _is_race(s: dict) -> bool:
    return bool((s.get("structure") or {}).get("race"))


def _item_km(it: dict) -> float:
    km = it.get("distance_km")
    if km:
        return float(km)
    st = it.get("structure") or {}
    mins = it.get("duration_minutes") or st.get("duration_minutes")
    sub = str(it.get("run_subtype") or st.get("run_subtype") or "easy").lower()
    return week_slots.run_km(float(mins), sub, st.get("intensity_mix")) if mins else 0.0


def long_run_share_check(items: list[dict], max_share: Optional[float] = None) -> dict[str, Any]:
    """X-2: the longest long run as a share of the week's run km. A warning for the check line, never a cut."""
    mx = float(max_share) if max_share else LONG_RUN_SHARE_MAX
    tot, long_km = 0.0, 0.0
    for it in items:
        if str(it.get("status") or "").lower() in ("skipped", "missed"):
            continue
        sub = str(it.get("run_subtype") or (it.get("structure") or {}).get("run_subtype") or "").lower()
        kind = str(it.get("kind") or it.get("session_type") or "run").lower()
        if kind not in ("run", "race") and not sub:
            continue
        km = _item_km(it)
        tot += km
        if sub == "longrun":
            long_km = max(long_km, km)
    share = (long_km / tot) if tot else 0.0
    return {"ok": share <= mx + 1e-9, "share": round(share, 3), "max": mx}


def run_floors(cfg: dict[str, Any], recent_longest: Optional[float], reduced: bool) -> dict[str, float]:
    """X-2: per-user minimums (settings, with defaults). The long floor is the larger of its minimum and a share of
    the recent longest run; recovery / taper / race / blocked weeks use the reduced floor."""
    easy = float(cfg.get("easy_min_minutes") or 30)
    rec = min(easy, float(cfg.get("recovery_easy_min_minutes") or 20))
    if reduced:
        long_ = float(cfg.get("long_reduced_min_minutes") or 45)
    else:
        long_ = float(cfg.get("long_min_minutes") or 60)
        if recent_longest:
            long_ = max(long_, float(cfg.get("long_recent_pct") or 0.75) * float(recent_longest))
    return {"easy": easy, "recovery": rec, "long": long_}


def long_run_minutes(*, floor: float, recent_longest: Optional[float], week_km: Optional[float],
                     pace: Optional[float], reduced: bool, budget_min: Optional[float] = None,
                     share: Optional[float] = None, hard_cap: float = LONG_MAX_MIN) -> tuple[int, str]:
    """#2323: the one long-run length rule. length = max(floor, min(growth cap, share cap)).

    floor: the user's long-run minimum (reduced in recovery / blocked / taper weeks).
    growth cap: recent longest + 10 %; ignored in reduced weeks, where the long run follows the week's km.
    share cap: ``share`` (default 38 %) of the week's run km, converted to minutes at the long-run pace.
    ``budget_min`` stands in for the growth cap when there is no recent longest run (the week's TSS budget).
    Returns (minutes, why) where why names the limit that set the length.
    """
    sh = float(share) if share else LONG_SHARE_CAP
    caps: list[tuple[float, str]] = []
    if recent_longest and not reduced:
        caps.append((slot_catalog.max_long_minutes(float(recent_longest)), "growth"))
    elif budget_min is not None and not reduced:
        caps.append((float(budget_min), "growth"))
    if week_km and week_km > 0:
        per_min = week_slots.run_km(60.0, "longrun", pace=pace) / 60.0
        if per_min > 0:
            caps.append((sh * float(week_km) / per_min, "share"))
    caps.append((float(hard_cap), "cap"))
    limit, which = min(caps, key=lambda c: c[0])
    if floor >= limit:
        km_txt = f", week is {int(round(week_km))} km" if week_km else ""
        return int(round(floor)), f"Long run {int(round(floor))} min · floor{km_txt}"
    m = int(round(limit))
    why = {"growth": "recent longest + 10%", "share": f"{int(round(sh * 100))}% of the week's km",
           "cap": "the long-run maximum"}[which]
    return m, f"Long run {m} min · {why}"


def _fill_to_band(runs: list[dict], fixed: float, lo: float, hi: float, ctx: dict[str, Any],
                  specs: list[dict], notes: list[str]) -> None:
    """#2256: under target x (1 - band): lengthen easy, lengthen long, add easy day, add a repeat set."""
    def mins(s):
        return float(s["structure"].get("duration_minutes") or 0)

    def sub(s):
        return s["structure"].get("run_subtype")

    def total():
        return fixed + sum(s["estimated_tss"] for s in runs)

    long_km: dict[int, tuple[int, float]] = {}
    for s0 in runs:
        mt = re.search(r"(\d+)\s*km", s0.get("name") or "")
        if sub(s0) == "longrun" and mt and mins(s0):
            long_km[id(s0)] = (int(mt.group(1)), mins(s0))

    def set_min(s, m):
        s["structure"]["duration_minutes"] = int(m)
        s["estimated_tss"] = _own_tss(s, m, ctx)
        s["structure"]["target_tss"] = s["estimated_tss"]
        # #2216: the title follows the duration; TSS is always recomputed from type + duration.
        if sub(s) == "easy":
            s["name"] = f"Easy {int(m)} min"
        elif sub(s) == "longrun" and id(s) in long_km:
            km, base = long_km[id(s)]
            s["name"] = f"Long run {int(round(km * m / base))} km"

    hours = ctx.get("hours_available")
    cap = float(hours) * 60.0 if hours else None

    def room() -> float:
        if cap is None:
            return 1e9
        return cap - sum(mins(x) for x in specs if not _is_race(x) and x["session_type"] != "rest")

    closed_dates = ctx.get("closed_dates") or set()
    open_runs = [s for s in runs if s["planned_date"] not in closed_dates]

    def grow(group, limit, label):
        start = {id(s): mins(s) for s in group}
        progressed = True
        while total() < lo and progressed:
            progressed = False
            for s in group:
                if total() >= lo:
                    break
                if mins(s) + _FILL_STEP <= limit and room() >= _FILL_STEP:
                    set_min(s, mins(s) + _FILL_STEP)
                    progressed = True
        for s in group:
            if mins(s) > start[id(s)]:
                n = f"{label} {int(start[id(s)])} → {int(mins(s))} min to reach the week target"
                notes.append(n)
                s["notes"] = f"{s['notes']} · {n}" if s.get("notes") else n

    if total() >= lo:
        return
    grow(sorted([s for s in open_runs if sub(s) == "easy"], key=lambda s: s["planned_date"]),
         EASY_MAX_MIN, "Easy run")
    # long run: only limited by the long-run maximum (the share is a check-line warning, X-2)
    for lr in [s for s in open_runs if sub(s) == "longrun"]:
        if total() >= lo:
            break
        start = mins(lr)
        lim = LONG_MAX_MIN
        while mins(lr) + _FILL_STEP <= lim and total() < lo and room() >= _FILL_STEP:
            set_min(lr, mins(lr) + _FILL_STEP)
        if mins(lr) > start:
            n = f"Long run {int(start)} → {int(mins(lr))} min to reach the week target"
            notes.append(n)
            lr["notes"] = f"{lr['notes']} · {n}" if lr.get("notes") else n
    # add an easy run on a free open day (not rest-role, not preferred rest, not recovery/blocked)
    free = sorted([s for s in specs if s["session_type"] == "rest" and s["planned_date"] in ctx.get("free_dates", set())],
                  key=lambda s: s["planned_date"])
    for s in free:
        if total() >= lo or room() < 30:
            break
        need = lo - total()
        m = 30
        while m < EASY_MAX_MIN and run_tss(m, "easy", pace=ctx.get("pace")) < need and room() >= m + _FILL_STEP:
            m += _FILL_STEP
        before = hard_days_check(specs, ctx.get("hard_hours", 48))["violations"]
        s.update(session_type="run", name=f"Easy {m} min", notes=None)
        s["structure"] = {"run_subtype": "easy"}
        if hard_days_check(specs, ctx.get("hard_hours", 48))["violations"] != before:
            s.update(session_type="rest", name="Rest day", notes=None)  # Q-8: never add a clash
            s["structure"] = {"target_tss": 0.0, "duration_minutes": 0}
            continue
        set_min(s, m)
        runs.append(s)
        n = f"Easy {m} min added on {s['planned_date'].strftime('%a')} to reach the week target"
        notes.append(n)
        s["notes"] = n
    # more repeats on the quality session (build and peak only), up to the template maximum
    if ctx.get("phase") in ("build", "peak"):
        for q in [s for s in open_runs if sub(s) == "interval"
                  if (s["structure"].get("ladder_step") in (None, "I2"))]:  # the 800 m rung only
            st = q["structure"]
            tmpl = _QUALITY_TEMPLATES["interval"]
            reps = int(st.get("reps") or tmpl["base_reps"])
            start = reps
            while total() < lo and reps < tmpl["max_reps"] and room() >= _REP_MIN:
                reps += 1
                set_min(q, mins(q) + _REP_MIN)
            if reps > start:
                st["reps"] = reps
                q["name"] = f"Intervals {reps} × 800 m"
                n = f"Intervals {start} → {reps} × 800 m to reach the week target"
                notes.append(n)
                q["notes"] = f"{q['notes']} · {n}" if q.get("notes") else n
    if total() < lo:
        notes.append(f"Week target not reached: draft {int(round(total()))} TSS, "
                     f"target {int(round(lo / (1 - _BAND)))} TSS (nothing left to add)")


def _fit_to_target(specs: list[dict[str, Any]], budget: float, ctx: Optional[dict[str, Any]] = None,
                   *, km_first: bool = False) -> list[str]:
    """Scale run drafts into target±10%; drop easy runs if over; add load in order if under.

    ``km_first`` (X-1): the week's planned km is the target, so TSS never shortens, drops or adds a run;
    each run just carries its own TSS. Run TSS is a soft check band (week_targets), not a cap."""
    notes: list[str] = []
    runs = [s for s in specs if s["session_type"] == "run" and not _is_race(s)]
    for s in runs:
        sub = (s["structure"] or {}).get("run_subtype") or "easy"
        own = _own_tss(s, float((s["structure"] or {}).get("duration_minutes") or 0), ctx)
        s["_own"] = own
        s["estimated_tss"] = own
    if km_first:
        for s in runs:
            s["structure"]["target_tss"] = s["estimated_tss"] = round(s["_own"], 1)
            s.pop("_own", None)
        return notes
    fixed = sum(
        s["estimated_tss"] for s in specs
        if s["session_type"] in ("strength", "plyo")
    )
    lo, hi = budget * (1 - _BAND), budget * (1 + _BAND)

    def run_total() -> float:
        return sum(s["estimated_tss"] for s in runs)

    def scale_runs() -> None:
        base = sum(s["_own"] for s in runs)
        if not base:
            return
        total = fixed + base
        if lo <= total <= hi:
            factor = 1.0
        else:
            edge = hi if total > hi else lo
            # #2216: scale DOWN only. A session's TSS comes from its own type/duration/
            # intensity, never from a share of the week budget (no inflating up to lo).
            factor = min(1.0, max(0.0, edge - fixed) / base)
        for s in runs:
            s["estimated_tss"] = round(max(s["_own"] * _FLOOR, s["_own"] * factor)
                                       if factor < 1 else s["_own"] * factor, 1)

    scale_runs()
    while fixed + run_total() > hi + 0.5:
        easy = [s for s in runs if (s["structure"] or {}).get("run_subtype") == "easy"]
        if not easy:
            break
        drop = max(easy, key=lambda s: s["planned_date"])
        runs.remove(drop)
        drop.update(session_type="rest", name="Rest day", estimated_tss=0.0, notes=None)
        drop["structure"] = {"target_tss": 0.0, "duration_minutes": 0}
        if EASY_DROPPED_NOTE not in notes:
            notes.append(EASY_DROPPED_NOTE)
        scale_runs()
    for s in runs:
        s["structure"]["target_tss"] = s["estimated_tss"]
    # Fill only in load-building phases: taper / race / recovery weeks never grow a session (#2216).
    if (ctx is not None and budget > 0 and fixed + run_total() < lo
            and ctx.get("phase") in FILL_PHASES):
        _fill_to_band(runs, fixed, lo, hi, ctx, specs, notes)
    for s in specs:
        s.pop("_own", None)
    return notes


_HARD_SUBTYPES = {"interval", "tempo", "threshold", "longrun", "race"}


def _hard_info(item: dict) -> Optional[tuple[date, str]]:
    """(date, label) when ``item`` is a hard session (quality, long, race), else None.

    Reads both draft specs (session_type + structure) and Week board items (kind + run_subtype).
    """
    kind = str(item.get("kind") or item.get("session_type") or "").lower()
    sub = str(item.get("run_subtype") or (item.get("structure") or {}).get("run_subtype") or "").lower()
    if str(item.get("status") or "").lower() == "skipped":
        return None
    if kind != "race" and not (kind == "run" and sub in _HARD_SUBTYPES):  # plyo is not hard (slot_catalog)
        return None
    d = item.get("planned_date") or item.get("date")
    if isinstance(d, str):
        try:
            d = date.fromisoformat(d[:10])
        except ValueError:
            return None
    if not isinstance(d, date):
        return None
    return d, str(item.get("name") or kind)


def hard_days_check(items: list[dict], hours_apart: Any = 48) -> dict[str, Any]:
    """The one hard-day rule: hard sessions start at least ``hours_apart`` hours apart (days x 24)."""
    try:
        hrs = int(hours_apart if hours_apart is not None else 48)
    except (TypeError, ValueError):
        hrs = 48
    hard = sorted(h for h in (_hard_info(i) for i in items) if h)
    bad = []
    for a in range(len(hard)):
        for b in range(a + 1, len(hard)):
            gap = (hard[b][0] - hard[a][0]).days * 24
            if 0 < gap < hrs:  # same day is a double (run first, gym after), not a clash
                bad.append({"a": hard[a][0].isoformat(), "b": hard[b][0].isoformat(), "gap_hours": gap})
    return {"ok": not bad, "hours_apart": hrs, "violations": bad}


def _km_check(specs: list[dict[str, Any]], planned_km: Optional[float], pace: Optional[float],
              floors: Optional[dict[str, float]] = None) -> list[str]:
    """S-3 / X-2: drafted run km within ±10 % of planned_km. Easy minutes move between their floor and the cap;
    when the target cannot hold every run at its floor, the lowest-priority easy run is dropped (noted)
    instead of shrinking all runs."""
    if not planned_km:
        return []
    fl = floors or {"easy": float(week_slots.EASY_MIN_MIN), "recovery": 20.0}
    tol = week_slots.KM_TOLERANCE

    def is_easy(s: dict) -> bool:
        return (s["session_type"] == "run" and not _is_race(s) and (s["structure"] or {}).get("run_subtype") == "easy"
                and s["structure"].get("duration_minutes") and "recovery" not in (s.get("notes") or ""))

    def km_of(s: dict) -> float:
        st = s["structure"] or {}
        return week_slots.run_km(float(st.get("duration_minutes") or 0), st.get("run_subtype") or "easy",
                                 st.get("intensity_mix"), pace)

    def floor_of(s: dict) -> float:
        return fl["recovery"] if (s["name"] or "").startswith("Recovery") else fl["easy"]

    def runs() -> list[dict]:
        return [s for s in specs if s["session_type"] == "run" and not _is_race(s)]

    def total() -> float:
        return sum(km_of(s) for s in runs())

    def priority_key(s: dict):  # lowest priority first: plain before strides, most hard neighbours, latest
        hard = [h[0] for h in (_hard_info(x) for x in specs if x is not s) if h]
        nb = sum(1 for h in hard if abs((h - s["planned_date"]).days) == 1)
        return ("strides" not in (s["name"] or ""), -nb, -s["planned_date"].toordinal())

    def has_company(s: dict) -> bool:
        return any(x is not s and x["planned_date"] == s["planned_date"] and x["session_type"] in ("strength", "plyo")
                   for x in specs)

    start = total()
    easy = [s for s in specs if is_easy(s)]
    if week_slots.km_check(start, float(planned_km)) is None or not easy:
        return []
    dropped: list[dict] = []
    target = float(planned_km)

    def rescale() -> None:
        easy_now = [s for s in specs if is_easy(s)]
        easy_km = sum(km_of(s) for s in easy_now)
        if easy_km <= 0:
            return
        want = easy_km + (target - total())
        scale = max(0.5, min(1.5, want / easy_km))
        for s in easy_now:
            m = int(round(float(s["structure"]["duration_minutes"]) * scale))
            m = int(max(floor_of(s), min(week_slots.EASY_MAX_MIN, m)))
            s["structure"]["duration_minutes"] = m
            s["estimated_tss"] = s["structure"]["target_tss"] = week_slots.run_tss(m, "easy", pace=pace)
            pre = "Recovery" if (s["name"] or "").startswith("Recovery") else "Easy"
            s["name"] = f"{pre} {m} min" + (" + strides" if "strides" in (s["name"] or "") else "")

    rescale()
    hi, lo = target * (1 + tol), target * (1 - tol)
    while total() > hi + 1e-9:
        cands = sorted([s for s in specs if is_easy(s) and not has_company(s)], key=priority_key)
        if not cands:
            break
        cand = cands[0]
        if total() - km_of(cand) < lo:  # dropping would undershoot the band: keep every run at its floor
            break
        cand.update(session_type="rest", name="Rest day", estimated_tss=0.0, notes=None)
        cand["structure"] = {"target_tss": 0.0, "duration_minutes": 0}
        dropped.append(cand)
        rescale()
    after = total()
    notes = [f"Easy minutes adjusted to fit {int(round(planned_km))} km (was {start:.0f} km, now {after:.0f} km)"]
    for d in dropped:
        notes.append(f"{d['planned_date'].strftime('%a')} easy run dropped to fit {int(round(planned_km))} km "
                     "· every run stays at its minimum")
    return notes


def _fmt_hours(h: float) -> str:
    return f"{h:g}"


def _cap_hours(specs: list[dict[str, Any]], hours: float) -> list[str]:
    """Keep non-race drafted minutes <= hours x 60: shorten easy, then long (>=60%), then drop easy."""
    cap = float(hours) * 60.0
    notes: list[str] = []
    head = f"Capped at {_fmt_hours(float(hours))} h"

    def mins(s: dict) -> float:
        return float((s["structure"] or {}).get("duration_minutes") or 0)

    def total() -> float:
        return sum(mins(s) for s in specs if not _is_race(s))

    def runs(sub: str) -> list[dict]:
        return [s for s in specs if s["session_type"] == "run" and not _is_race(s)
                and (s["structure"] or {}).get("run_subtype") == sub]

    def shrink(group: list[dict], excess: float) -> None:
        base = sum(mins(s) for s in group)
        if base <= 0:
            return
        factor = max(_HOURS_FLOOR, 1.0 - excess / base)
        for s in group:
            m = mins(s)
            new = round(m * factor)
            ratio = new / m if m else 1.0
            s["structure"]["duration_minutes"] = new
            s["estimated_tss"] = round(float(s["estimated_tss"]) * ratio, 1)
            s["structure"]["target_tss"] = s["estimated_tss"]

    if total() <= cap + 0.5:
        return notes
    easy = runs("easy")
    if easy:
        before = total()
        shrink(easy, before - cap)
        if total() < before:
            notes.append(f"{head} · shortened easy runs")
    if total() > cap + 0.5:
        lr = runs("longrun")
        if lr:
            before = total()
            shrink(lr, before - cap)
            if total() < before:
                notes.append(f"{head} · shortened long run")
    dropped = 0
    while total() > cap + 0.5:
        easy = [s for s in runs("easy")]
        if not easy:
            break
        drop = max(easy, key=lambda s: s["planned_date"])
        drop.update(session_type="rest", name="Rest day", estimated_tss=0.0, notes=None)
        drop["structure"] = {"target_tss": 0.0, "duration_minutes": 0}
        dropped += 1
    if dropped:
        notes.append(f"{head} · dropped {dropped} easy run{'s' if dropped != 1 else ''}")
    return notes


def _race_spec(rd: date, info: dict[str, Any]) -> dict[str, Any]:
    pri, name = info["priority"], info["name"]
    notes = "C race replaces the long run" if pri == "C" else f"RPE {info['rpe'] or '—'} · estimated TSS {int(round(info['tss']))}"
    return _spec(rd, "race" if pri in ("A", "B") else "run", name, info["tss"], minutes=info["minutes"] or 0,
                 subtype="race", notes=notes, race={"priority": pri, "rpe": info["rpe"], "name": name})


LONG_SHARE = 0.275  # V-2: one longer run is about 25-30 % of the week's Z2 minutes
LONG_MIN_OVER_EVEN = 1.15  # ... and always visibly longer than an even run


def split_base_minutes(total: int, n_runs: int, recent_longest: Optional[float] = None) -> list[int]:
    """Z2 minutes over ``n_runs`` runs, summing exactly to ``total``: [long, even, even, ...].

    The long run is ~27.5 % of the week (at least 115 % of an even run), capped at the user's recent longest
    + 10 % (``slot_catalog.max_long_minutes``) and 150 min; the rest is even.
    """
    total, n_runs = int(total), int(n_runs)
    if n_runs <= 0 or total <= 0:
        return []
    if n_runs == 1:
        return [total]
    long_m = max(LONG_SHARE * total, LONG_MIN_OVER_EVEN * total / n_runs)
    cap = float(week_slots.LONG_MAX_MIN)
    if recent_longest:
        cap = min(cap, slot_catalog.max_long_minutes(float(recent_longest)))
    long_m = min(long_m, cap)
    long_m = max(long_m, total / n_runs)  # a cap below an even run: all runs even
    long_i = int(round(long_m))
    rest = total - long_i
    base, extra = divmod(rest, n_runs - 1)
    return [long_i] + [base + (1 if k < extra else 0) for k in range(n_runs - 1)]


def _draft_base_week(ws: date, cfg: dict[str, Any], targets: Optional[dict[str, Any]], *, race_by_day: dict,
                     rec_idx: set, blk_idx: set, rest_set: set, roles: list[str], pace: Optional[float],
                     tagged: dict, layer2: Optional[dict[str, Any]], stage: Optional[str],
                     goal_km: Optional[float], planned_km: Optional[float],
                     notes_out: Optional[list[str]]) -> list[dict[str, Any]]:
    """V-2: a base week. ``run_count`` runs over the open run days carrying the Z2 target (one longer run,
    the rest even), strides on ``strides_sessions`` of them, ``strength_sessions`` A / B sessions at the base
    prescription, no quality unless ``base_allow_quality``. Hours, rest days, closed days and spacing still apply."""
    from backend.services import base_targets as bt

    t = {**bt.DEFAULTS, **(targets or {})}
    hard_hours = int(cfg.get("hard_days_apart_hours") or 48)
    recovery_week = t.get("kind") == "recovery"
    notes: list[str] = []
    specs: list[dict[str, Any]] = [_race_spec(rd, info) for rd, info in sorted(race_by_day.items())]
    race_days = {(rd - ws).days for rd in race_by_day}
    closed = rec_idx | blk_idx
    open_days = [i for i in range(7) if i not in closed and i not in rest_set and i not in race_days
                 and _role_for_day(roles, i) != "rest"]
    n_runs = max(0, min(int(t["run_count"]), len(open_days)))
    if n_runs < int(t["run_count"]):
        notes.append(f"{n_runs} of {int(t['run_count'])} base runs fit the open days")

    # run days: evenly spread over the open days, the long-role day always among them
    if n_runs and n_runs < len(open_days):
        idx = sorted({round(k * (len(open_days) - 1) / (n_runs - 1)) for k in range(n_runs)}) if n_runs > 1 else [len(open_days) // 2]
        run_days = [open_days[k] for k in idx]
        long_role = next((i for i in open_days if _role_for_day(roles, i) == "long"), None)
        if long_role is not None and long_role not in run_days:
            run_days[min(range(len(run_days)), key=lambda k: abs(run_days[k] - long_role))] = long_role
        for i in open_days:  # indexes rounded onto the same day: top up
            if len(run_days) >= n_runs:
                break
            if i not in run_days:
                run_days.append(i)
        run_days = sorted(run_days)
    else:
        run_days = list(open_days[:n_runs])

    def _clash_race(i: int) -> bool:
        return any(0 < abs(i - r) * 24 < hard_hours or i + 1 == r for r in race_days)

    long_i: Optional[int] = None
    if run_days and n_runs > 1:
        long_role = next((i for i in run_days if _role_for_day(roles, i) == "long"), None)
        ok = [i for i in run_days if not _clash_race(i)]
        long_i = long_role if long_role is not None and long_role in ok else (ok[-1] if ok else run_days[-1])
    z2 = int(t["z2_minutes"])
    recent = (((layer2 or {}).get("profile") or {}).get("history") or {}).get("longest_run_4w") or {}
    mins = split_base_minutes(z2, len(run_days), recent.get("minutes"))
    minutes_by_day: dict[int, int] = {}
    if run_days:
        if long_i is None:
            for d, m in zip(run_days, mins):
                minutes_by_day[d] = m
        else:
            others = [d for d in run_days if d != long_i]
            minutes_by_day[long_i] = mins[0]
            for d, m in zip(others, mins[1:]):
                minutes_by_day[d] = m

    # quality: none unless the user opts in (Advanced); never in a recovery week
    q_day: Optional[int] = None
    q_spec = None
    if cfg.get("base_allow_quality") and not recovery_week and run_days:
        hills = str(cfg.get("base_quality_type") or "hills") != "threshold"
        slot, steps = ("intervals", ("I1",)) if hills else ("threshold", ("T1", "T2"))
        q_spec = week_slots.quality_spec(slot, steps, 0.0, pace)
        cands = [d for d in run_days if d != long_i and (long_i is None or abs(d - long_i) > 1) and not _clash_race(d)]
        if cands and len(run_days) > 1:
            q_day = cands[0]
            freed = minutes_by_day[q_day] - q_spec["minutes"]
            minutes_by_day[q_day] = q_spec["minutes"]
            rest_days_ = [d for d in run_days if d not in (q_day, long_i)]
            for k, d in enumerate(rest_days_):  # the freed (or missing) minutes spread over the even runs
                minutes_by_day[d] += freed // len(rest_days_) + (1 if k < freed % len(rest_days_) else 0)
        else:
            notes.append("Base quality skipped · no run day keeps the hard-day spacing")
            q_spec = None

    # strides: on the non-long, non-quality runs furthest from the long run
    strides_n = 0 if recovery_week else min(int(t["strides_sessions"]), max(0, len(run_days) - (1 if long_i is not None else 0) - (1 if q_day is not None else 0)))
    stride_pool = sorted((d for d in run_days if d not in (long_i, q_day)),
                         key=lambda d: (-abs(d - long_i) if long_i is not None else 0, d))
    stride_days = set(stride_pool[:strides_n])

    wk_no, wk_tot = t.get("week_no"), t.get("weeks_total")
    head = f"Base week {wk_no} of {wk_tot}" if wk_no and wk_tot else "Base week"
    if recovery_week:
        head += " · recovery"
    why = f"{head} · Z2 target {z2} min"

    for d in run_days:
        day, m = ws + timedelta(days=d), minutes_by_day[d]
        if d == q_day:
            q = q_spec
            specs.append(_spec(day, "run", q["name"], q["tss"], minutes=q["minutes"], subtype=q["subtype"], notes="quality (opted in)",
                               structure={"intensity_mix": [list(x) for x in q["mix"]], "reps": q["reps"], "work": q["work_label"],
                                          **q["meta"], "why": f"{head} · quality allowed in Advanced settings"}))
        elif d == long_i:
            specs.append(_spec(day, "run", f"Long {m} min", run_tss(m, "longrun", pace=pace), minutes=m, subtype="longrun",
                               structure={**slot_catalog.session_meta("long", "long_easy", None, why), "base_why": why}))
        else:
            variant = "recovery" if recovery_week else ("easy_strides" if d in stride_days else "easy")
            name = (f"Recovery {m} min" if recovery_week else f"Easy {m} min" + (" + strides" if d in stride_days else ""))
            specs.append(_spec(day, "run", name, run_tss(m, "easy", pace=pace), minutes=m, subtype="easy",
                               structure={**slot_catalog.session_meta("easy", variant, None, why), "base_why": why}))

    # strength: strength-role / gym days first, then a run day; never the long day or the day before it
    n_str = max(0, int(t["strength_sessions"]))
    gym = {int(x) for x in (cfg.get("gym_after_run_days") or []) if str(x).isdigit() and 0 <= int(x) <= 6}
    free = [i for i in open_days if i not in run_days]
    blocked_for_str = ({long_i, long_i - 1} if long_i is not None else set()) | {r - 1 for r in race_days}
    ok_str = lambda i: i not in blocked_for_str and i != q_day and i not in closed and i not in rest_set  # noqa: E731
    pri = [i for i in range(7) if ok_str(i) and i not in race_days and (_role_for_day(roles, i) == "strength" or i in gym)]
    sec = [i for i in free if ok_str(i) and i not in pri]
    ter = [i for i in run_days if ok_str(i) and i not in pri]
    str_days = sorted((pri + sec + ter)[:n_str])
    if len(str_days) < n_str:
        notes.append(f"{len(str_days)} of {n_str} strength fit the open days")
    templates = session_builder.templates_from_tagged(tagged)
    for k, d in enumerate(str_days):
        variant = session_builder.strength_variant("base", k)
        built = session_builder.build_strength(variant, "base", None, templates)
        from backend.services.session_schema import strength_estimate

        tss = float(strength_estimate(built["sections"], slot_catalog.BASIC_TEMPLATE_RPE)[1] or week_slots_strength_tss(built["minutes"]))
        specs.append(_spec(ws + timedelta(days=d), "strength", built["title"], tss, minutes=built["minutes"],
                           structure={"sections": built["sections"], **slot_catalog.session_meta("strength", variant, None, why),
                                      "base_why": why},
                           notes="After the run" if d in run_days else None))

    used = {d for d in run_days} | set(str_days) | race_days
    for i in range(7):
        if i in used or i in blk_idx:
            continue
        specs.append(_spec(ws + timedelta(days=i), "rest", "Rest day", 0, minutes=0))

    ctx = {"phase": "base", "hours_available": cfg.get("hours_available"), "free_dates": set(), "closed_dates": set(),
           "hard_hours": hard_hours, "pace": pace}
    if cfg.get("hours_available"):
        notes += _cap_hours(specs, float(cfg["hours_available"]))
    floors_base = run_floors(cfg, recent.get("minutes"), recovery_week or bool(race_days) or bool(blk_idx))
    notes += _km_check(specs, planned_km, pace, floors_base)
    notes += intensity_mix.adjust_week(specs, intensity_mix.target_for("base", stage, goal_km), pace)
    if layer2:
        l2 = {**layer2, "strength_role_days": []}
        session_builder.enrich_specs(specs, l2, "base", stage)
    notes.append(f"{head} · {len(run_days)} runs · Z2 target {z2} min · {len(stride_days)} with strides · {len(str_days)} strength")
    if notes_out is not None:
        notes_out.extend(notes)
    return sorted(specs, key=lambda s: (s["planned_date"], s["name"] or ""))


def _tmpl_minutes(tmpl: dict) -> int:
    """#2346: a strength template's minutes come from its sets (session_schema), not a stored number."""
    from backend.services.session_schema import strength_minutes

    m = strength_minutes({"kind": "strength", "sections": tmpl.get("sections") or []})
    return m if m is not None else int(tmpl.get("duration_minutes") or 0)


def week_slots_strength_tss(minutes: float) -> float:
    from backend.services.training_load import intensity_tss

    return float(intensity_tss("strength", None, minutes) or 0.0)


_SUBTYPE_NORM = {"intervals": "interval", "long": "longrun", "race_pace": "tempo", "recovery": "easy",
                 "easy_strides": "easy"}
_SLOT_SUBTYPE = {"easy": "easy", "long": "longrun", "threshold": "tempo", "intervals": "interval",
                 "race_pace": "tempo"}
_QUALITY_SUBTYPES = {"interval", "tempo", "threshold"}


def fixed_item(day: date, session_type: str, name: Optional[str], subtype: Optional[str], minutes: Optional[float],
               *, source: str, tss: Optional[float] = None, km: Optional[float] = None, mix: Optional[list] = None,
               pace: Optional[float] = None) -> dict[str, Any]:
    """#2331: a session the draft must work around (kept, coach or done). Same keys as a draft spec, so the
    hard-day rule reads it; TSS and km come from week_slots (the one owner) unless the done workout has its own."""
    st = str(session_type or "").lower()
    sub = None
    if st == "run":
        sub = str(subtype or "easy").lower()
        sub = _SUBTYPE_NORM.get(sub, sub)
    mins = float(minutes or 0)
    if tss is None:
        tss = run_tss(mins, sub or "easy", mix, pace) if st == "run" else (
            week_slots_strength_tss(mins) if st == "strength" else 0.0)
    if km is None and st == "run":
        km = week_slots.run_km(mins, sub or "easy", mix, pace) if mins else 0.0
    return {
        "planned_date": day, "session_type": st, "name": name, "plan_source": source, "source": source,
        "structure": {"run_subtype": sub, "duration_minutes": mins} if sub else {"duration_minutes": mins},
        "estimated_tss": round(float(tss or 0), 1), "km": float(km or 0), "minutes": mins,
    }


def load_fixed_sessions(db: Session, user_id: uuid.UUID, ws: date, *, keep_user: bool = True,
                        pace: Optional[float] = None) -> list[dict[str, Any]]:
    """#2331: the week's kept, coach and done sessions, for ``draft_week(fixed=...)`` (preview and apply alike).
    Mirrors what ``persist_draft`` leaves alone, plus done workouts not matched to a planned row."""
    from backend.models import Workout
    from backend.services.session_type import derived_minutes

    we = ws + timedelta(days=6)
    rows = (db.query(PlannedSession)
            .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date >= ws,
                    PlannedSession.planned_date <= we).all())
    out: list[dict[str, Any]] = []
    matched: set = set()
    for r in rows:
        if r.matched_workout_id is not None:
            matched.add(r.matched_workout_id)
        if (r.plan_source or "") == "draft" or (r.status or "") == "skipped":
            continue
        if r.session_type == "rest":
            if keep_user and _is_user_kept(r):  # #2373: a kept rest day stays rest; nothing is drafted on it
                out.append(fixed_item(r.planned_date, "rest", r.name, None, 0, source="kept"))
            continue
        if not ((r.plan_source or "") == "coach" or (keep_user and _is_user_kept(r))):
            continue
        v2 = r.session_v2 if isinstance(r.session_v2, dict) else {}
        st = r.structure if isinstance(r.structure, dict) else {}
        mins = derived_minutes(v2) or st.get("duration_minutes")
        sub = v2.get("run_subtype") or st.get("run_subtype") or _SLOT_SUBTYPE.get(str(v2.get("slot") or st.get("slot") or ""))
        stype = "run" if (st.get("race") or r.session_type == "race") else r.session_type
        out.append(fixed_item(r.planned_date, stype, r.name, sub, mins,
                              source="coach" if (r.plan_source or "") == "coach" else "kept",
                              mix=st.get("intensity_mix"), pace=pace))
    for w in (db.query(Workout).filter(Workout.user_id == user_id, Workout.workout_date >= ws,
                                       Workout.workout_date <= we).all()):
        if w.id in matched:
            continue
        mins = (w.duration_seconds or 0) / 60.0
        wt = (w.workout_type or "").lower()
        stype = "run" if wt == "run" else ("strength" if wt == "strength" else "other")
        out.append(fixed_item(w.workout_date, stype, w.name, w.run_subtype, mins, source="done",
                              tss=w.tss, km=float(w.distance_km) if w.distance_km is not None else None, pace=pace))
    return out


def _kept_note(fixed: list[dict[str, Any]]) -> Optional[str]:
    """'Built around your Wed run.' / 'Built around your Wed run and Fri strength.'"""
    parts = []
    for f in sorted(fixed, key=lambda x: x["planned_date"]):
        if f["session_type"] not in ("run", "strength"):
            continue
        parts.append(f"{f['planned_date'].strftime('%a')} {f['session_type']}")
    if not parts:
        return None
    return "Built around your " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]) + "."


def draft_week(
    week_start: date,
    *,
    phase: str = "build",
    target_tss: float = 303.0,
    training_tss: Optional[float] = None,
    settings: Optional[dict[str, Any]] = None,
    races: Optional[list] = None,
    session: Optional[Session] = None,
    notes_out: Optional[list[str]] = None,
    rest_days: Optional[list[int]] = None,
    days: Optional[list[dict[str, Any]]] = None,
    stage: Optional[str] = None,
    threshold_pace: Optional[float] = None,
    planned_km: Optional[float] = None,
    goal_km: Optional[float] = None,
    tagged_templates: Optional[dict[str, dict[str, Any]]] = None,
    layer2: Optional[dict[str, Any]] = None,
    weeks_to_a: Optional[int] = None,
    base_week: Optional[dict[str, Any]] = None,
    today: Optional[date] = None,
    fixed: Optional[list[dict[str, Any]]] = None,
    options: Optional[dict[str, Any]] = None,
    priority: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Return planned-session specs for week_start (Monday). Pure; no DB writes.

    ``options`` (#2334): guided-draft choices for this week only (see ``draft_session_options``): days, run_count,
    hours, strength_sessions, quality (ordered ladder slots), long_minutes, long_variant, strides, plyo. They
    override the settings for this call; the safety rules (max quality, 48 h, blocked / recovery days, long-run
    growth cap) still hold. No options = the quick draft, unchanged.

    ``priority`` (#2334): {slot, step} that takes the first quality place in a build / peak week and stays
    waiting (with a draft note saying why) in any other.

    ``today`` (X-3): drafting mid-week; today and the days before it never take quality.

    ``base_week`` (V-2): the week's ``base_targets`` (run_count, z2_minutes, strides_sessions, strength_sessions,
    kind, week_no, weeks_total). A base-phase week is drafted by :func:`_draft_base_week`; without targets the
    owner's defaults apply.

    ``fixed`` (#2331): kept, coach and done sessions of the week (see :func:`load_fixed_sessions`). They count
    towards run count, km, TSS, hours, quality, strength, long run and plyo; the draft fills only what is left and
    the placement rules (48 h, nothing before the long run) see them. No draft is placed on a fixed day.

    ``days`` (from build_load_plan): 7 entries with date/phase. Recovery days get easy
    runs or rest only, blocked days nothing, open days the underlying phase mix capped by
    what the open days can hold. Without closed days the draft is exactly as before.

    ``notes_out``, if given, receives target-card notes (e.g. a dropped easy run).

    S-3 structure step: run and quality counts come from the week's training TSS (week_slots),
    the phase (and ``stage`` early / mid / late within build) picks the quality pair, each slot gets
    a TSS budget and minutes, ``threshold_pace`` (s/km, from the athlete profile) prices every run,
    and ``planned_km`` drives the km check.
    """
    ws = monday(week_start)
    cfg = merge_v3_settings(settings)
    roles = list(cfg.get("day_roles") or [])
    if len(roles) < 7:
        roles = (roles + ["run"] * 7)[:7]
    opts = dict(options or {})
    opt_notes: list[str] = []
    if opts.get("days"):
        roles = [{"run": "run", "long": "long", "rest": "rest", "none": "rest"}[d] for d in opts["days"]]
        cfg = {**cfg, "gym_after_run_days": []}
    if opts.get("hours"):
        cfg = {**cfg, "hours_available": float(opts["hours"])}
    if opts.get("run_count"):
        cfg = {**cfg, "min_run_days": int(opts["run_count"])}
    rec_idx: set[int] = set()
    blk_idx: set[int] = set()
    blk_label = "blocked"
    for i, dd in enumerate((days or [])[:7]):
        if dd.get("phase") == "recovery":
            rec_idx.add(i)
        elif dd.get("phase") == "blocked":
            blk_idx.add(i)
            blk_label = dd.get("label") or blk_label
    closed = rec_idx | blk_idx
    mixed_days = bool(closed) and len(closed) < 7
    if not mixed_days:
        rec_idx, blk_idx, closed = set(), set(), set()
    else:
        open_phases = [d["phase"] for i, d in enumerate(days[:7]) if i not in closed]
        phase = max(set(open_phases), key=open_phases.count)  # underlying phase of the open days
    mix = dict(PHASE_MIX.get(phase, PHASE_MIX["build"]))
    n_strength = min(int(mix["strength"]), int(cfg.get("strength_count") or 2))
    mix["strength"] = n_strength
    _pc = cfg.get("plyo_count")  # #2255: 0 allowed (unlike strength's `or 2`)
    mix["plyo"] = min(int(mix["plyo"]), int(2 if _pc is None else _pc))
    race_by_day = _race_specs_for_week(ws, races or [], session=session)
    c_days = {d: v for d, v in race_by_day.items() if v["priority"] == "C"}
    ab_days = {d: v for d, v in race_by_day.items() if v["priority"] in ("A", "B")}
    if c_days:
        mix["long"] = 0
    _opt_phase = phase in ("build", "peak")
    if opts.get("strength_sessions") is not None and phase not in ("recovery", "blocked", "race_week"):
        mix["strength"] = n_strength = int(opts["strength_sessions"])
    if "plyo" in opts:
        mix["plyo"] = 0 if not opts["plyo"] else (max(mix["plyo"], 1) if _opt_phase else mix["plyo"])

    budget = float(training_tss if training_tss is not None else target_tss)
    fixed = [f for f in (fixed or []) if ws <= f["planned_date"] <= ws + timedelta(days=6)]
    fixed_days = {(f["planned_date"] - ws).days for f in fixed}
    fx_runs = [f for f in fixed if f["session_type"] == "run" and not (f.get("structure") or {}).get("race")]
    fx_q = [f for f in fx_runs if (f["structure"].get("run_subtype") in _QUALITY_SUBTYPES)]
    fx_long = [f for f in fx_runs if f["structure"].get("run_subtype") == "longrun"]
    fx_hard_idx = sorted({(f["planned_date"] - ws).days for f in fixed if _hard_info(f)})
    fx_long_idx = {(f["planned_date"] - ws).days for f in fx_long}
    fx_strength = sum(1 for f in fixed if f["session_type"] == "strength")
    fx_plyo = sum(1 for f in fixed if f["session_type"] == "plyo")
    fx_tss = sum(f["estimated_tss"] for f in fixed if f["session_type"] in ("run", "strength", "plyo"))
    fx_km = sum(f["km"] for f in fx_runs)
    fx_hours = sum(f["minutes"] for f in fixed if f["session_type"] in ("run", "strength", "plyo")) / 60.0
    n_q_full = week_slots.quality_count(phase, budget) if mix["quality"] else 0
    opt_q: Optional[list[str]] = None
    if opts.get("quality") is not None and _opt_phase and mix["quality"]:
        opt_q = list(opts["quality"])
        if len(opt_q) > n_q_full:
            opt_notes.append(f"Quality limited to {n_q_full} · the most this week allows")
        n_q_full = min(n_q_full, len(opt_q))
    if fixed:
        mix["strength"] = max(0, mix["strength"] - fx_strength)
        mix["plyo"] = max(0, mix["plyo"] - fx_plyo)
        if fx_long:
            mix["long"] = 0
        budget = max(0.0, budget - fx_tss)
        if planned_km and float(planned_km) > 0:
            planned_km = max(0.0, float(planned_km) - fx_km) or None
        if cfg.get("hours_available"):
            cfg = {**cfg, "hours_available": max(0.0, float(cfg["hours_available"]) - fx_hours)}
        cfg = {**cfg, "min_run_days": max(0, int(cfg.get("min_run_days") or 0) - len(fx_runs))}
    specs: list[dict[str, Any]] = []
    fixed_run_days = {(f["planned_date"] - ws).days for f in fixed if f["session_type"] in ("run", "race", "other")}
    used_days: set[int] = set(fixed_run_days)
    # #2373: days before today are history: never filled, never counted as open. Done/kept sessions stay as fixed.
    past_idx = set(range(0, (today - ws).days)) if today is not None and 0 < (today - ws).days <= 7 else set()
    used_days |= past_idx
    day_notes: list[str] = []
    # #2134: preferred rest days get no draft unless a hard session cannot fit elsewhere.
    rest_set = {int(x) for x in (rest_days or []) if 0 <= int(x) <= 6}
    rest_reason = "On your rest day: no other day fits this session"
    pace_v = float(threshold_pace) if threshold_pace else None

    if phase == "base":
        out_base = _draft_base_week(
            ws, cfg, base_week, race_by_day=race_by_day, rec_idx=rec_idx, blk_idx=blk_idx, rest_set=rest_set,
            roles=roles, pace=pace_v, tagged=tagged_templates or {}, layer2=layer2, stage=stage, goal_km=goal_km,
            planned_km=planned_km, notes_out=notes_out,
        )
        out_base = [x for x in out_base if (x["planned_date"] - ws).days not in past_idx]
        if fixed:
            out_base = [x for x in out_base if (x["planned_date"] - ws).days not in fixed_days]
            if notes_out is not None and _kept_note(fixed):
                notes_out.append(_kept_note(fixed))
        return out_base

    def _rest_note(i: int, notes: Optional[str]) -> Optional[str]:
        if i not in rest_set:
            return notes
        return f"{notes} · {rest_reason}" if notes else rest_reason

    def day_of(role: str) -> Optional[int]:
        for pass_rest in (False, True):
            for i in range(7):
                if i in used_days or i in closed or (i in rest_set) != pass_rest:
                    continue
                if _role_for_day(roles, i) == role:
                    return i
        return None

    # Races first — occupy their calendar day.
    for rd, info in sorted(race_by_day.items()):
        wd = (rd - ws).days
        used_days.add(wd)
        pri = info["priority"]
        name = info["name"]
        if pri == "C":
            notes = "C race replaces the long run"
        else:
            notes = f"RPE {info['rpe'] or '—'} · estimated TSS {int(round(info['tss']))}"
        specs.append(
            _spec(
                rd,
                "race" if pri in ("A", "B") else "run",
                name,
                info["tss"],
                minutes=info["minutes"] or 0,  # finish time, never TSS (#2113)
                subtype="race",
                notes=notes,
                race={"priority": pri, "rpe": info["rpe"], "name": name},
            )
        )

    hard_hours = int(cfg.get("hard_days_apart_hours") or 48)
    pace = float(threshold_pace) if threshold_pace else None
    pace_ctx = {"pace": pace}
    _recent = ((((layer2 or {}).get("profile") or {}).get("history") or {}).get("longest_run_4w") or {}).get("minutes") \
        if layer2 else None
    _reduced = bool(closed) or phase in ("recovery", "blocked", "mini_taper", "taper", "race_week") or bool(race_by_day)
    floors = run_floors(cfg, _recent, _reduced)
    long_move: Optional[tuple[int, str]] = None  # (role day, why): the note is written once placement is final
    n_q = max(0, n_q_full - len(fx_q)) if fixed else (week_slots.quality_count(phase, budget) if mix["quality"] else 0)
    qpair = week_slots.quality_pair(phase, stage, n_q_full, cfg.get("quality_types")) if n_q else []
    if opt_q is not None and n_q_full:  # #2334: the athlete's ordered ladders replace the phase pair
        qpair = [(sl, tuple(x["id"] for x in slot_catalog.ladder(sl))) for sl in opt_q][:n_q_full]
    if fx_q and qpair:  # a kept quality uses a quality place: drop the pair entries its slot already covers
        for f in fx_q:
            slot = {"interval": "intervals"}.get(f["structure"]["run_subtype"], "threshold")
            hit = next((q for q in qpair if q[0] == slot), qpair[0])
            qpair.remove(hit)
        qpair = qpair[:n_q]
    if rec_idx and qpair:  # X-3: a week that still has recovery days: one tempo at most, never intervals / race pace
        qpair = [("threshold", ("T1", "T2", "T3"))]
    if priority:  # #2334: the priority session takes the first quality place, or waits and says why
        prio_why = None
        _all_blocked = len(days or []) >= 7 and all(d.get("phase") == "blocked" for d in (days or [])[:7])
        if _all_blocked:
            prio_why = f"{blk_label} · the whole week is blocked"
        elif phase not in ("build", "peak"):
            prio_why = f"{phase.replace('_', ' ')} week"
        elif rec_idx:
            prio_why = "this week has recovery days"
        elif not mix["quality"] or n_q_full == 0 or (opt_q is not None and not opt_q):
            prio_why = "no quality session this week"
        elif n_q <= 0:
            prio_why = "this week's quality places are already kept"
        if prio_why is None:
            qpair = week_slots.with_priority(qpair, n_q, priority["slot"], priority["step"])
        else:
            opt_notes.append(f"{priority['step']} {week_slots.SLOT_TITLE.get(priority['slot'], priority['slot'])}"
                             f" is waiting · {prio_why}")
    # X-3: no quality on the first open day after an A / B race or the last recovery day (Easy there), nor on
    # today (or earlier) when drafting mid-week.
    no_quality: set[int] = set()
    _after = [max(rec_idx)] if rec_idx else []
    _after += [(rd - ws).days for rd, v in ab_days.items()]
    for a in _after:
        nxt = next((j for j in range(a + 1, 7) if j not in closed), None)
        if nxt is not None:
            no_quality.add(nxt)
    if today is not None and 0 <= (today - ws).days <= 6:
        no_quality |= set(range(0, (today - ws).days + 1))
    if mix["sharpener"] and not qpair:
        qpair = week_slots.quality_pair("taper", None, 1)
    fb = session_builder.feedback_for_week(layer2, ws, layer2["today"]) if layer2 else session_builder.feedback_rules([])
    # T-6 spec table: pain -> first quality, poor sleep / low motivation -> second quality become easy (+ strides);
    # TSB very low -> one fewer hard day. Each carries its reason on the card.
    forced_strides: list[str] = []
    forced_plain: list[str] = []
    if layer2 and qpair:
        by = fb.get("by_rule") or {}
        drop: dict[int, tuple[str, bool]] = {}
        if fb["first_quality_easy"]:
            drop[0] = (by.get("pain") or "Adjusted: pain note", True)
        if fb["second_quality_easy"] and len(qpair) > 1:
            drop[1] = (by.get("sleep") or "Adjusted: poor sleep or low motivation", True)
        if fb["drop_hard_day"] and not drop:
            drop[len(qpair) - 1] = (by.get("tsb") or "Adjusted: freshness very low", False)
        for k in sorted(drop):
            (forced_strides if drop[k][1] else forced_plain).append(drop[k][0])
        qpair = [q for i, q in enumerate(qpair) if i not in drop]

    long_i = day_of("long") if mix["long"] else None
    if mix["long"] and long_i is None and closed:
        # Long-run day is blocked or in recovery: latest open run day before it.
        role_idx = next((i for i in range(7) if _role_for_day(roles, i) == "long"), None)
        if role_idx is not None and role_idx in closed:
            for j in range(role_idx - 1, -1, -1):
                if j in closed or j in used_days or j in rest_set:
                    continue
                if _role_for_day(roles, j) == "run":
                    long_i = j
                    why = blk_label if role_idx in blk_idx else "recovery"
                    long_move = (role_idx, why)
                    break
            else:
                day_notes.append("Long run dropped · no open run day before the closed long-run day")
    if long_i is not None:
        used_days.add(long_i)  # reserve before quality placement

    # --- Quality placement: first Quality role day for the main, the other Quality day for the second;
    # else a run / strength day >= hard_days_apart_hours from other hard days and not the day before long.
    race_hard = [d for d in race_by_day]

    def _hard_ok(i: int, hard_idx: list[int], quality: bool = False) -> bool:
        day = ws + timedelta(days=i)
        if quality and i in no_quality:
            return False
        if (long_i is not None and i == long_i - 1) or (i + 1) in fx_long_idx:
            return False
        others = [ws + timedelta(days=h) for h in hard_idx] + race_hard
        return all(abs((day - o).days) * 24 >= hard_hours for o in others)

    hard_idx: list[int] = ([long_i] if long_i is not None else []) + [h for h in fx_hard_idx if h != long_i]
    q_days: list[Optional[int]] = []
    fallback_notes: list[str] = []
    fallback_notes_by_day: dict[int, str] = {}
    for k in range(len(qpair)):
        pick = None
        for role in ("quality",):
            for i in range(7):
                if i in used_days or i in closed or i in rest_set or _role_for_day(roles, i) != role:
                    continue
                if _hard_ok(i, hard_idx, True):
                    pick = i
                    break
        if pick is None:
            for pass_role in (("run",), ("strength",)):
                for i in range(7):
                    if i in used_days or i in closed or i in rest_set or _role_for_day(roles, i) not in pass_role:
                        continue
                    if _hard_ok(i, hard_idx, True):
                        pick = i
                        break
                if pick is not None:
                    break
        q_days.append(pick)
        if pick is not None:
            used_days.add(pick)
            hard_idx.append(pick)
        elif k == 0:  # X-3: no day keeps the spacing: the quality goes, never the long run
            fallback_notes.append(f"Quality dropped · no day is {hard_hours} h from the other hard days")
        else:
            fallback_notes.append("Second quality became easy + strides · no day is "
                                  f"{hard_hours} h from the other hard days")

    if len(qpair) == 2 and q_days[0] is not None and q_days[1] is None:
        # The quality-role day left no valid slot for the second session: look for any pair of open days that
        # keeps the spacing rules (hard days apart, nothing the day before the long run) before giving one up.
        def _open(i: int) -> bool:
            return (i not in closed and i not in rest_set and (i not in used_days or i == q_days[0])
                    and _role_for_day(roles, i) in ("quality", "run", "strength"))
        base_hard = ([long_i] if long_i is not None else []) + list(fx_hard_idx)
        found = None
        for a in range(7):
            if not _open(a) or a == long_i or not _hard_ok(a, base_hard, True):
                continue
            b = next((b for b in range(a + 1, 7) if b != a and _open(b) and b != long_i
                      and _hard_ok(b, base_hard + [a], True)), None)
            if b is not None:
                found = (a, b)
                break
        if found:
            used_days.discard(q_days[0])
            if q_days[0] in hard_idx:
                hard_idx.remove(q_days[0])
            q_days[:] = list(found)
            for d in found:
                used_days.add(d)
                hard_idx.append(d)
            fallback_notes[:] = [n for n in fallback_notes if not n.startswith("Second quality became easy")]

    # The notes describe the FINAL placement (never a quality that is drafted, never a drop that did not happen).
    _why = f"no day is {hard_hours} h from the other hard days"
    fallback_notes[:] = []
    for k, d in enumerate(q_days):
        if d is None:
            fallback_notes.append(f"Quality dropped · {_why}" if not any(x is not None for x in q_days[:k]) and k == 0
                                  else f"Second quality became easy + strides · {_why}")
    if len(q_days) == 2 and q_days[0] is None and q_days[1] is None:
        fallback_notes[:] = [fallback_notes[0]]

    for d in q_days:
        if d is not None and _role_for_day(roles, d) != "quality":
            fallback_notes_by_day[d] = f"Moved to {(ws + timedelta(days=d)).strftime('%a')} · {hard_hours} h between hard days"
    q_specs = []
    for slot, steps in qpair:
        st_id, st_why = (session_builder.resolve_ladder_step(slot, steps, layer2["ladder_state"].get(slot), fb,
                                                         (layer2.get("ladder_source") or {}).get(slot))
                         if layer2 else (None, None))
        qs = week_slots.quality_spec(slot, (st_id,) if st_id else steps, budget, pace)
        if st_why:
            qs["why"] = st_why
        q_specs.append(qs)
    _light = phase in ("mini_taper", "taper", "race_week")
    # X-4: strength / plyo content comes from the user's tagged templates; the basic template is a last resort.
    strength_tmpl = (template_slots.pick_strength(tagged_templates or {}, light=_light, index=0)
                     or (None, template_slots.fallback_strength_spec("light" if _light else "A_lower")))[1]
    _plyo_tmpl = (template_slots.pick_plyo(tagged_templates or {}, "P1") or template_slots.fallback_plyo_spec())
    # X-1: with a km target, strength is tracked separately and never sizes the run sessions.
    _km_mode = bool(planned_km and float(planned_km) > 0)
    fixed_tss = (0.0 if _km_mode else mix["strength"] * float(strength_tmpl["target_tss"])) \
        + mix["plyo"] * float(_plyo_tmpl["target_tss"])
    open_run_days = 7 - len(closed) - len(race_by_day) - len(rest_set) - len(fixed_run_days - closed - rest_set - {(rd - ws).days for rd in race_by_day})
    n_runs = week_slots.run_count(budget, fixed_tss, int(cfg.get("min_run_days") or 4), max(open_run_days, 0))
    if opts.get("run_count"):  # #2334: exactly the runs asked for (less what is kept), never more than the open days
        _want = max(0, int(opts["run_count"]) - len(fx_runs))
        if _want > max(open_run_days, 0):
            opt_notes.append(f"{opts['run_count']} runs asked, {max(open_run_days, 0) + len(fx_runs)} fit the open days")
        n_runs = min(_want, max(open_run_days, 0))
    has_long = bool(mix["long"] and long_i is not None)
    n_hard_runs = (1 if has_long else 0) + sum(1 for d in q_days if d is not None)
    n_easy = max(0, n_runs - n_hard_runs)
    q_tss = sum(q["tss"] for q, d in zip(q_specs, q_days) if d is not None)
    bud = week_slots.split_budget(budget, len(q_specs), has_long, q_tss, fixed_tss - mix["plyo"] * float(_plyo_tmpl["target_tss"]),
                                  mix["plyo"] * float(_plyo_tmpl["target_tss"]))
    # an unplaced second quality turns into an easy + strides run
    lost = sum(1 for d in q_days if d is None)
    n_easy += lost + len(forced_strides) + len(forced_plain)
    lost += len(forced_strides)
    # The ladder rungs carry their own warm-up / cool-down, so quality can exceed its 20-25 % share in a small
    # week; the long run then gives way (never below its floor) so the week still lands in the band.
    if has_long:
        easy_floor = n_easy * run_tss(int(floors["easy"]), "easy", pace=pace)
        room = budget - fixed_tss - q_tss - easy_floor
        bud["long"] = max(0.0, min(bud["long"], room))
        bud["easy"] = max(easy_floor, budget - fixed_tss - q_tss - bud["long"])
    easy_each = bud["easy"] / n_easy if n_easy else 0.0
    easy_min = week_slots.minutes_for_tss(easy_each, "easy", int(floors["easy"]), week_slots.EASY_MAX_MIN, pace=pace)

    for q, d in zip(q_specs, q_days):
        if d is None:
            continue
        specs.append(
            _spec(
                ws + timedelta(days=d), "run", q["name"], q["tss"], minutes=q["minutes"],
                subtype=q["subtype"],
                notes=_rest_note(d, " · ".join(x for x in (
                    "quality" if q["variant"] != "taper_sharpener" else "sharpener", fallback_notes_by_day.get(d)) if x)),
                structure={"intensity_mix": [list(x) for x in q["mix"]], "reps": q["reps"],
                           "work": q["work_label"], **q["meta"], "why": q["why"]},
            )
        )
    if has_long:
        lm = week_slots.minutes_for_tss(bud["long"], "longrun", int(floors["long"]), LONG_MAX_MIN, pace=pace)
        long_meta = slot_catalog.session_meta("long", "long_easy", None,
                                              f"Long run {int(round(100 * bud['long'] / budget))}% of the week"
                                              if budget else None)
        recent = ((((layer2 or {}).get("profile") or {}).get("history") or {}).get("longest_run_4w") or {}).get("minutes") \
            if layer2 else None
        # #2323: week km = the km target, else the run share of the TSS budget at easy pace
        _wk = float(planned_km) if planned_km and float(planned_km) > 0 else week_slots.run_km(
            week_slots.minutes_for_tss(max(0.0, budget - fixed_tss), "easy", 0, 10 ** 4, pace=pace), "easy", pace=pace)
        if layer2 and recent and fb["long_repeat"]:
            variant = session_builder.long_variant(phase, weeks_to_a, no_race_pace=fb["no_race_pace"], stage=stage)
            lm, lwhy = session_builder.long_minutes(recent, repeat=True)
            if fb["by_rule"].get("long"):
                lwhy = f"{fb['by_rule']['long']} · {lwhy}"
            lm = int(max(floors["long"], min(lm, week_slots.LONG_MAX_MIN)))
            long_meta = slot_catalog.session_meta("long", variant, "R1" if variant == "long_race_pace" else None, lwhy)
        else:
            lm, lwhy = long_run_minutes(
                floor=floors["long"], recent_longest=recent, week_km=_wk, pace=pace, reduced=_reduced,
                budget_min=None if recent else lm, share=(cfg or {}).get("long_run_share_max"))
            if layer2 and recent:
                variant = session_builder.long_variant(phase, weeks_to_a, no_race_pace=fb["no_race_pace"], stage=stage)
                long_meta = slot_catalog.session_meta("long", variant, "R1" if variant == "long_race_pace" else None, lwhy)
            else:
                long_meta = {**long_meta, "why": lwhy}
        if opts.get("long_variant") and opts["long_variant"] != "easy":  # #2334
            if phase in ("taper", "mini_taper", "race_week", "recovery", "easier"):
                opt_notes.append("Long run kept easy · no faster finish or race pace in a " + phase.replace("_", " ") + " week")
            else:
                _v = {"faster_finish": "long_progression", "race_pace": "long_race_pace"}[opts["long_variant"]]
                long_meta = slot_catalog.session_meta("long", _v, "R1" if _v == "long_race_pace" else None,
                                                      long_meta.get("why"))
        elif opts.get("long_variant") == "easy" and (long_meta.get("variant") or "long_easy") != "long_easy":
            long_meta = slot_catalog.session_meta("long", "long_easy", None, long_meta.get("why"))
        if opts.get("long_minutes"):  # #2334: the asked length, held to the long-run growth cap and the floor
            _want = int(opts["long_minutes"])
            _cap = int(slot_catalog.max_long_minutes(float(recent))) if (recent and not _reduced) else week_slots.LONG_MAX_MIN
            _cap = min(_cap, week_slots.LONG_MAX_MIN)
            lm = max(int(floors["long"]) if _want >= floors["long"] else _want, min(_want, _cap))
            if _want > _cap:
                opt_notes.append(f"Long run held to {lm} min · recent longest + 10%")
        lkm = week_slots.run_km(lm, "longrun", pace=pace)
        specs.append(
            _spec(
                ws + timedelta(days=long_i), "run", f"Long run {int(round(lkm))} km",
                run_tss(lm, "longrun", pace=pace), minutes=lm, subtype="longrun",
                notes=_rest_note(long_i, "last 3 km at MP" if phase in ("build", "peak") else None),
                structure={**long_meta},
            )
        )

    # T-4: days flagged "gym after a run" take strength on top of that day's run (run first, gym after).
    gym_days = {int(x) for x in (cfg.get("gym_after_run_days") or []) if str(x).isdigit() and 0 <= int(x) <= 6}
    if opts.get("days") and mix["strength"] > 0:  # #2334: strength goes after runs, spread over the run days
        _cand = [i for i in range(7) if roles[i] == "run" and i not in closed and i not in rest_set
                 and i + 1 != long_i and (i + 1) not in fx_long_idx]
        gym_days = {_cand[(k * len(_cand)) // mix["strength"]] for k in range(min(mix["strength"], len(_cand)))}

    # --- Strength: strength-role days first; short of days it shares a quality day (run first, gym after).
    strength_left = mix["strength"]
    light = phase in ("mini_taper", "taper", "race_week")

    tagged = tagged_templates or {}
    n_strength_added = [0]

    def _add_strength(i: int, share: bool = False) -> None:
        variant = "light" if light else "A_lower"
        tmpl = template_slots.fallback_strength_spec(variant)
        name = tmpl.pop("name")
        # #2278: an admin-tagged template wins over the built-in one (light in taper, A/B alternate).
        pick = template_slots.pick_strength(tagged, light=light, index=n_strength_added[0])
        n_strength_added[0] += 1
        if pick:
            tag, t = pick
            tmpl = {k: v for k, v in t.items() if k not in ("name",)}
            name = t["name"]
            variant = {"strength_a": "A_lower", "strength_b": "B_upper_core", "strength_light": "light"}[tag]
        specs.append(
            _spec(
                ws + timedelta(days=i), "strength",
                name, float(tmpl["target_tss"]),
                minutes=_tmpl_minutes(tmpl),
                structure={**tmpl, **slot_catalog.session_meta("strength", variant)},
                notes="After the run" if share else None,
            )
        )

    # strength-role days: free ones, and ones a quality run took (run first, gym after)
    for i in range(7):
        if strength_left <= 0:
            break
        if i in closed or i in rest_set or (_role_for_day(roles, i) != "strength" and i not in gym_days):
            continue
        if i in used_days and i not in q_days and i not in gym_days:
            continue
        shared = i in q_days or i in used_days
        if shared and (i + 1 == long_i or i + 1 in fx_long_idx):
            continue
        used_days.add(i)
        strength_left -= 1
        _add_strength(i, share=shared)
    if strength_left > 0:  # still short: share the other quality days
        for i in [d for d in q_days if d is not None]:
            if strength_left <= 0:
                break
            if i + 1 == long_i or any(sp["planned_date"] == ws + timedelta(days=i) and sp["session_type"] == "strength"
                                      for sp in specs):
                continue
            strength_left -= 1
            _add_strength(i, share=True)

    # --- Plyo: shares a quality day (after the run) when it can, else a free run / strength day; never the
    # day before quality / long (catalog never_before).
    _pstep = session_builder.plyo_step(phase, stage) if layer2 else None
    if layer2 and (fb["no_plyo"] or _pstep is None):
        mix["plyo"] = 0
    if mix["plyo"]:
        before_hard = {h - 1 for h in hard_idx if h != long_i} | {(r - ws).days - 1 for r in race_by_day}
        plyo_i = None
        strength_days = {(sp["planned_date"] - ws).days for sp in specs if sp["session_type"] == "strength"}
        # a day the spacing rule accepts (a free run / strength day or a gym day it can follow), then any
        # day that is not the day before a hard session (the post-pass then notes or moves it).
        for strict in (True, False):
            for i in range(7):
                if i in closed or i in rest_set or i in before_hard or i in hard_idx:
                    continue
                if i in used_days and i not in strength_days:
                    continue
                if _role_for_day(roles, i) not in ("run", "strength"):
                    continue
                if strict and not _hard_ok(i, hard_idx):
                    continue
                plyo_i = i
                break
            if plyo_i is not None:
                break
        if plyo_i is not None and not (layer2 and _role_for_day(roles, plyo_i) == "run" and plyo_i not in strength_days):
            used_days.add(plyo_i)  # layer 2 (board 20b): plyo on a plain run day goes after that day's easy run
        if plyo_i is not None:
            pt = template_slots.pick_plyo(tagged, "P1")  # #2278 (ladder step wiring: P1 as before)
            tmpl = {k: v for k, v in (pt or template_slots.fallback_plyo_spec()).items() if k != "name"}
            pname = pt["name"] if pt else template_slots.fallback_plyo_spec()["name"]
            specs.append(
                _spec(
                    ws + timedelta(days=plyo_i), "plyo", pname, float(tmpl["target_tss"]),
                    minutes=int(tmpl["duration_minutes"]),
                    structure={**tmpl, **slot_catalog.session_meta("plyo", _pstep or "P1", _pstep or "P1",
                                                               f"{_pstep} · block week" if _pstep else None)},
                    notes="for Economy (focus)",
                )
            )

    compat = {"quality": ("quality", "run"), "long": ("long", "run"), "plyo": ("run", "strength")}

    def _kind_of(sp: dict) -> Optional[str]:
        if sp["session_type"] == "plyo":
            return "plyo"
        sub = (sp["structure"] or {}).get("run_subtype")
        if sp["session_type"] == "run" and sub == "longrun":
            return "long"
        if sp["session_type"] == "run" and sub in ("interval", "tempo"):
            return "quality"
        return None

    def _add_note(sp: dict, text: str) -> None:
        sp["notes"] = f"{sp['notes']} · {text}" if sp.get("notes") else text

    def _clash(day: date, others: list[dict]) -> bool:
        return any(0 < abs((day - h[0]).days) * 24 < hard_hours for h in (_hard_info(o) for o in others) if h)

    for sp in sorted(specs, key=lambda x: x["planned_date"]):
        kind = _kind_of(sp)
        others = [x for x in specs if x is not sp] + fixed
        if kind is None or not _clash(sp["planned_date"], others):
            continue
        cur = (sp["planned_date"] - ws).days
        for j in range(cur + 1, 7):
            if j in used_days or j in closed or j in rest_set or _role_for_day(roles, j) not in compat[kind]:
                continue
            if kind == "quality" and j in no_quality:
                continue
            if _clash(ws + timedelta(days=j), others):
                continue
            used_days.discard(cur)
            used_days.add(j)
            sp["planned_date"] = ws + timedelta(days=j)
            _add_note(sp, f"Moved to {sp['planned_date'].strftime('%a')} · {hard_hours} h between hard days")
            break
        else:
            _add_note(sp, f"Within {hard_hours} h of another hard session · no free day fits")

    easy_days: list[int] = []
    for i in range(7):
        if i in used_days:
            continue
        role = _role_for_day(roles, i)
        day = ws + timedelta(days=i)
        if i in blk_idx:
            continue  # blocked: nothing drafted
        if i in rec_idx:
            if role == "rest" or i in rest_set:
                specs.append(_spec(day, "rest", "Rest day", 0, minutes=0))
            else:
                specs.append(_spec(day, "run", "Easy 35 min", 33.3, minutes=35, subtype="easy", notes="recovery"))
            used_days.add(i)
            continue
        if i in rest_set:
            specs.append(_spec(day, "rest", "Rest day", 0, minutes=0))
            used_days.add(i)
            continue
        if role == "rest" or phase in ("recovery", "blocked") and role != "run":
            if role == "rest" or phase in ("recovery", "blocked"):
                specs.append(
                    _spec(day, "rest", "Rest day", 0, minutes=0)
                )
                used_days.add(i)
                continue
        if mix["easy"] and role in ("run", "quality", "long", "strength"):
            easy_days.append(i)
            used_days.add(i)
        else:
            specs.append(_spec(day, "rest", "Rest day", 0, minutes=0))
            used_days.add(i)

    # Easy runs: n_easy of the open days (run count from week_slots); the rest of them rest.
    # Prefer the days next to a hard day for rest so hard days keep their recovery.
    hard_dates = {h for h in hard_idx}
    # fewest hard neighbours first (Sat before the long run beats Wed between two quality days), then earliest
    easy_days.sort(key=lambda i: ((i - 1 in hard_dates) + (i + 1 in hard_dates), i))
    keep = set(easy_days[:n_easy]) if mix["easy"] else set()
    strides_left = min(lost, len(keep))
    if "strides" in opts:  # #2334: on = at least one easy run gets strides, off = none
        strides_left = min(max(lost, 1), len(keep)) if opts["strides"] else 0
    day_notes.extend(fallback_notes)  # the week notes always say what happened to the second quality
    for i in sorted(easy_days):
        day = ws + timedelta(days=i)
        if i not in keep:
            specs.append(_spec(day, "rest", "Rest day", 0, minutes=0))
            continue
        mins = easy_min if phase in ("build", "peak", "easier") else max(int(floors["easy"]), min(easy_min, 35))
        if strides_left > 0 and i in keep:
            strides_left -= 1
            e = week_slots.run_tss(mins, "easy", pace=pace)
            why = forced_strides.pop(0) if forced_strides else None
            specs.append(_spec(day, "run", f"Easy {mins} min + strides", e, minutes=mins, subtype="easy",
                               notes="; ".join(fallback_notes) or None,
                               structure=slot_catalog.session_meta("easy", "easy_strides", None, why)))
            continue
        why = forced_plain.pop(0) if forced_plain else None
        specs.append(_spec(day, "run", f"Easy {mins} min", week_slots.run_tss(mins, "easy", pace=pace),
                           minutes=mins, subtype="easy",
                           structure=slot_catalog.session_meta("easy", "easy", None, why)))

    # Race TSS is NOT part of the drafted budget (weekly_target already excludes it).
    free_dates = {
        ws + timedelta(days=i) for i in range(7)
        if i not in closed and i not in rest_set and _role_for_day(roles, i) != "rest"
    }
    ctx = {
        "phase": phase, "hours_available": cfg.get("hours_available"), "free_dates": free_dates,
        "closed_dates": {ws + timedelta(days=i) for i in closed}, "hard_hours": hard_hours, "pace": pace,
    }
    km_first = bool(planned_km and float(planned_km) > 0) or bool(opts.get("run_count"))  # X-1; #2334: run count is fixed
    if opts.get("run_count"):  # #2334: say so when the days leave room for fewer runs than asked
        _got = len([x for x in specs if x["session_type"] == "run"]) + len(fx_runs)
        if _got < int(opts["run_count"]) and not any("runs asked" in n for n in opt_notes):
            opt_notes.append(f"{opts['run_count']} runs asked, {_got} fit the days and the 48 h rule")
    notes = day_notes + opt_notes + _fit_to_target(specs, float(budget), ctx, km_first=km_first)
    notes += _km_check(specs, planned_km, pace, floors)
    if cfg.get("hours_available"):
        notes += _cap_hours(specs, float(cfg["hours_available"]))
    if long_move is not None:  # X-2: written after placement, from where the long run actually is
        lr_final = next((x for x in specs if x["session_type"] == "run" and not _is_race(x)
                         and (x["structure"] or {}).get("run_subtype") == "longrun"), None)
        if lr_final is not None:
            notes.insert(len(day_notes), f"Long run moved to {lr_final['planned_date'].strftime('%a')}"
                         f" · {(ws + timedelta(days=long_move[0])).strftime('%a')} is {long_move[1]}")
    if mixed_days:
        n_open_strength = sum(1 for sp in specs if sp["session_type"] == "strength")
        notes.append(f"{n_open_strength} of {n_strength} strength fit the open days")
    notes += intensity_mix.adjust_week(specs, intensity_mix.target_for(phase, stage, goal_km), pace, budget)
    if layer2:
        for sp in specs:
            if (sp["structure"] or {}).get("slot") == "easy" and fb["easy_scale"] < 1:
                sp["structure"]["duration_minutes"] = max(20, int(round(sp["structure"]["duration_minutes"] * fb["easy_scale"])))
                if not sp["structure"].get("why"):
                    sp["structure"]["why"] = f"{fb['by_rule']['rpe']} · easy runs −{round((1 - fb['easy_scale']) * 100)}%"
        layer2 = {**layer2, "strength_role_days": [i for i in range(7) if _role_for_day(roles, i) == "strength"]}
        session_builder.enrich_specs(specs, layer2, phase, stage)
        if fb["calf_work"]:  # feet 2+: light calf work on the strength sessions
            for sp in specs:
                st = sp["structure"] or {}
                if st.get("slot") == "strength" and st.get("sections"):
                    st["sections"][0]["exercises"].append(
                        {"name": "Calf raise (light)", "sets": [{"reps": 12, "rpe": 5} for _ in range(2)]})
                    st["why"] = f"{st.get('why') or 'Strength'} · {fb['by_rule']['feet']}, light calf work"
                    sp["why"] = st["why"]
        notes += fb["reasons"]
    specs = [x for x in specs if (x["planned_date"] - ws).days not in past_idx]  # #2373
    if fixed:
        specs = [x for x in specs if (x["planned_date"] - ws).days not in fixed_days]
        _kn = _kept_note(fixed)
        if _kn:
            notes.insert(0, _kn)
    out = sorted(specs, key=lambda s: (s["planned_date"], s["name"] or ""))
    if notes_out is not None:
        notes_out.extend(notes)
    return out


def _is_user_kept(row: PlannedSession) -> bool:
    src = (row.plan_source or "user").lower()
    if src in ("user", "mine", "support"):
        return True
    if row.matched_workout_id is not None:
        return True
    if (row.status or "") not in ("planned", "skipped", "draft", ""):
        return True
    return False


def persist_draft(
    db: Session,
    user_id: uuid.UUID,
    specs: list[dict[str, Any]],
    *,
    keep_user: bool = True,
    replace_coach: bool = True,
) -> list[PlannedSession]:
    if not specs:
        return []
    dates = {s["planned_date"] for s in specs}
    existing = (
        db.query(PlannedSession)
        .filter(
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date.in_(list(dates)),
        )
        .all()
    )
    kept_dates: set[date] = set()
    for row in existing:
        if (row.plan_source or "") == "coach" or (keep_user and _is_user_kept(row)):
            kept_dates.add(row.planned_date)
            continue
        if replace_coach and (row.plan_source or "") == "draft":
            db.delete(row)
    db.flush()
    created: list[PlannedSession] = []
    for spec in specs:
        if spec["planned_date"] in kept_dates:
            continue
        stype = spec["session_type"] if spec["session_type"] != "race" else "run"
        st = spec.get("structure") or {}
        meta = {k: st.get(k) for k in ("slot", "variant", "ladder_step", "why")}
        v2 = build_session_v2(stype, spec["name"], st, spec.get("notes"), slot_meta=meta if meta.get("slot") else None)
        row = PlannedSession(
            user_id=user_id,
            planned_date=spec["planned_date"],
            session_type=stype,
            name=spec["name"],
            structure=mirror_structure(v2, spec.get("structure")),
            session_v2=v2,
            notes=spec.get("notes"),
            plan_source="draft",
            status="draft",
        )
        db.add(row)
        created.append(row)
    db.flush()
    return created


def build_stage(weeks: list[dict[str, Any]], ws: date) -> Optional[str]:
    """early / mid / late within the run of build weeks that contains ``ws`` (thirds), else None."""
    def _d(v):
        return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])

    rows = sorted(weeks, key=lambda w: _d(w["week_start"]))
    idx = next((i for i, w in enumerate(rows) if _d(w["week_start"]) == ws), None)
    if idx is None or rows[idx].get("phase") != "build":
        return None
    in_block = ("build", "peak")  # spec: "late build / peak" is one block, so the thirds span both
    lo = idx
    while lo > 0 and rows[lo - 1].get("phase") in in_block:
        lo -= 1
    hi = idx
    while hi + 1 < len(rows) and rows[hi + 1].get("phase") in in_block:
        hi += 1
    n = hi - lo + 1
    pos = (idx - lo) / max(1, n - 1) if n > 1 else 0.5
    return "early" if pos < 1 / 3 else ("mid" if pos < 2 / 3 else "late")


def _base_owner(db: Session, user_id: uuid.UUID, ws: date) -> Optional[dict[str, Any]]:
    from backend.services.base_targets import base_targets

    return base_targets(db, user_id, ws)


def preview_week(
    db: Session,
    user_id: uuid.UUID,
    week_start: date,
    *,
    keep_user: bool = True,
    checkin: Optional[dict[str, Any]] = None,
    with_signals: bool = False,
    options: Optional[dict[str, Any]] = None,
    priority: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """``checkin`` (T-5): the Next week block inputs for this week only; None drafts with defaults.
    Default (``checkin`` None) behaviour is unchanged, except that a COMPLETED check-in covering
    this week is read automatically so every drafting path agrees."""
    from backend.services import checkin_next_week as cnw

    ws = monday(week_start)
    if checkin is None:
        checkin = cnw.inputs_for_week(db, user_id, ws)
    from backend.services import draft_session_options as dso, session_priority as sp_

    options = dso.normalize(options)  # #2334: this week only; the stored settings are never written
    checkin = dso.checkin_view(options, checkin)  # options win over the check-in (hours, cannot-train days)
    if priority is None:
        priority = sp_.active_priority(db, user_id, ws)
    settings = settings_from_row(db.get(RevampLoadSettings, user_id))
    ci_over = cnw.draft_settings(checkin, settings, ws)
    settings = {**settings, **ci_over} if ci_over else settings
    applied = week_from_applied(db, user_id, ws)
    plan = plan_from_user(db, user_id, today=ws, draft_settings=ci_over or None)
    row = next((w for w in plan.get("weeks") or [] if w["week_start"] == ws), None)
    days = (row or {}).get("days")
    if applied is None:
        phase = (row or {}).get("phase") or "build"
        training = float((row or {}).get("training_tss") or 303)
        target = float((row or {}).get("target_tss") or training)
    else:
        phase = applied["phase"]
        training = float(applied["training_tss"])
        target = float(applied["target_tss"])
    focus_note = None
    if checkin and checkin.get("focus") in ("easier", "push"):
        from backend.services.v3_load_plan import _live_ctl

        prev = next((w for w in (plan.get("weeks") or []) if w["week_start"] == ws - timedelta(days=7)), None)
        prev_ctl = float(prev["ctl_end_raw"]) if prev else _live_ctl(db, user_id, today_bangkok())
        training, target, focus_note = cnw.focus_adjust(
            training, target, checkin["focus"], prev_ctl, float(settings.get("max_ramp_ctl") or 4.0))
    # one races query for the week's races AND the A race (no second round trip)
    from sqlalchemy import and_, or_

    _wk_end = ws + timedelta(days=6)
    _rows = (
        db.query(Race)
        .filter(Race.user_id == user_id, Race.race_date >= ws,
                or_(and_(Race.status != "abandoned", Race.race_date <= _wk_end),
                    and_(Race.priority == "A", Race.status == "planned")))
        .order_by(Race.race_date).all()
    )
    races = [r for r in _rows if r.status != "abandoned" and r.race_date <= _wk_end]
    a_race = next((r for r in _rows if r.priority == "A" and r.status == "planned"), None)
    draft_notes: list[str] = []
    from backend.services.training_prefs import active_dict

    try:
        rest_days = list(((active_dict(db, user_id).get("payload") or {}).get("rest_days")) or [])
    except Exception:
        rest_days = []
    from backend.services.athlete_profile import athlete_profile

    weeks = plan.get("weeks") or []
    layer2 = None
    try:
        prof = athlete_profile(db, user_id, today_bangkok())  # built once per request, cached per user and day
        pace = ((prof.get("thresholds") or {}).get("threshold_pace") or {}).get("value")
        layer2 = session_builder.load_context(db, user_id, ws, today_bangkok(), prof)
        layer2["today"] = today_bangkok()
        layer2 = cnw.layer2_with_checkin(layer2, checkin)
    except Exception:
        pace = None
        layer2 = None
    tagged = template_slots.load_tagged(db, user_id)  # one query per draft
    if layer2 is not None:
        layer2["strength_templates"] = session_builder.templates_from_tagged(tagged)
    weeks_to_a = None
    if a_race is not None:
        weeks_to_a = (a_race.race_date - ws).days // 7
    fixed = load_fixed_sessions(db, user_id, ws, keep_user=keep_user, pace=pace)
    specs = draft_week(
        ws,
        fixed=fixed,
        notes_out=draft_notes,
        phase=phase,
        target_tss=target,
        training_tss=training,
        settings=settings,
        races=races,
        session=db,
        rest_days=rest_days,
        days=days,
        stage=build_stage(weeks, ws),
        threshold_pace=pace,
        planned_km=(row or {}).get("planned_km") if applied is None else applied.get("planned_km"),
        tagged_templates=tagged,
        layer2=layer2,
        weeks_to_a=weeks_to_a,
        options=options or None,
        priority=priority,
        today=today_bangkok(),
        base_week=(row or {}).get("base_targets") or (_base_owner(db, user_id, ws) if phase == "base" else None),
    )
    draft_notes += cnw.light_notes(checkin)
    if options:
        from backend.services.week_slots import quality_count

        dso.check_week_rules(options, phase=phase, training_tss=training,
                             n_quality_max=quality_count(phase, training))
    existing = (
        db.query(PlannedSession)
        .filter(
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= ws,
            PlannedSession.planned_date <= ws + timedelta(days=6),
        )
        .all()
    )
    kept = [r for r in existing if keep_user and _is_user_kept(r)]
    out_specs = [{**{k: (v.isoformat() if isinstance(v, date) else v) for k, v in s.items()}} for s in specs]
    return {
        **_review_summary(out_specs, kept, cfg_hours=(settings or {}).get("hours_available"), options=options,
                          hard_hours=(settings or {}).get("hard_days_apart_hours")),
        **_preview_body(ws, phase, days, target, training, out_specs, draft_notes, kept, focus_note, options, priority,
                        layer2, with_signals)}


def _preview_body(ws, phase, days, target, training, specs, draft_notes, kept, focus_note, options, priority,
                  layer2, with_signals) -> dict[str, Any]:
    return {
        "week_start": ws.isoformat(),
        "phase": phase,
        "days": days,
        "target_tss": target,
        "training_tss": training,
        "sessions": specs,
        "draft_notes": draft_notes,
        "kept_user_sessions": [str(r.id) for r in kept],
        "planned_tss": round(sum(s["estimated_tss"] for s in specs), 1),
        "focus_note": focus_note,
        "options": options or None,
        "priority": priority,
        **({"signals": _signals(layer2, ws)} if with_signals else {}),
    }


def _review_summary(specs: list[dict[str, Any]], kept: list, *, cfg_hours: Any, options: Optional[dict],
                    hard_hours: Any = None) -> dict[str, Any]:
    """#2335 Step 3 of the guided draft: the kept sessions, the totals and the checks, owned here (no maths in JS)."""
    kept_out = []
    for r in kept:
        if r.session_type == "rest" or (r.status or "") == "skipped":
            continue
        v2 = r.session_v2 if isinstance(r.session_v2, dict) else {}
        mins = v2.get("duration_minutes") or (r.structure or {}).get("duration_minutes") if isinstance(r.structure, dict) else v2.get("duration_minutes")
        kept_out.append({"id": str(r.id), "planned_date": r.planned_date.isoformat(), "session_type": r.session_type,
                         "name": r.name, "minutes": mins})
    runs = [s for s in specs if s["session_type"] in ("run", "race")]
    km = round(sum(_item_km(s) for s in runs), 1)
    minutes = sum(float((s.get("structure") or {}).get("duration_minutes") or 0) for s in specs)
    hours_cap = (options or {}).get("hours") or cfg_hours
    share = long_run_share_check(specs)
    hard = hard_days_check(specs, hard_hours)
    return {
        "kept_sessions": kept_out,
        "totals": {"run_km": km, "minutes": int(round(minutes)), "duration_label": f"{int(round(minutes)) // 60} h {int(round(minutes)) % 60:02d}", "run_count": len(runs),
                   "strength_count": sum(1 for s in specs if s["session_type"] == "strength"),
                   "hours_cap": float(hours_cap) if hours_cap else None},
        "checks": [
            {"key": "hard_days", "ok": hard["ok"], "text": f"Hard days {hard['hours_apart']} h apart" if hard["ok"]
             else "Hard days are closer than " + str(hard["hours_apart"]) + " h"},
            {"key": "long_share", "ok": share["ok"],
             "text": f"Long run {round(share['share'] * 100)}% of km" if share["ok"]
             else f"Long run is {round(share['share'] * 100)}% of km, over {round(share['max'] * 100)}%"},
        ],
    }


def _signals(layer2: Optional[dict[str, Any]], ws: date) -> dict[str, Any]:
    """This week's feedback signals as applied to the draft: ladder steps, long-run change, two-in-a-row notes."""
    if not layer2:
        return {"rows": [], "two_in_a_row": []}
    fb = session_builder.feedback_for_week(layer2, ws, layer2["today"])
    rows = []
    for slot in ("threshold", "intervals"):
        step = (layer2.get("ladder_state") or {}).get(slot)
        if step:
            _, why = session_builder.resolve_ladder_step(slot, tuple(x["id"] for x in slot_catalog.ladder(slot)), step, fb,
                                                  (layer2.get("ladder_source") or {}).get(slot))
            rows.append({"key": slot, "label": f"{slot.capitalize()} {step}", "detail": why or f"draft {step}"})
    recent = ((layer2["profile"].get("history") or {}).get("longest_run_4w") or {}).get("minutes")
    if recent:
        lm, lwhy = session_builder.long_minutes(recent, repeat=fb["long_repeat"])
        rows.append({"key": "long", "label": f"Long {int(recent)} min", "detail": f"next long {int(lm)} min · {lwhy}"})
    return {"rows": rows, "two_in_a_row": [r for r in fb["reasons"]]}


def apply_draft(
    db: Session,
    user_id: uuid.UUID,
    week_start: date,
    *,
    keep_user: bool = True,
    checkin: Optional[dict[str, Any]] = None,
    options: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    from backend.services import draft_session_options as dso

    from backend.services import session_priority as sp_

    sp_.end_if_kept(db, user_id)  # a kept or done priority session ends the priority (#2334)
    preview = preview_week(db, user_id, week_start, keep_user=keep_user, checkin=checkin, options=options)
    specs = []
    for s in preview["sessions"]:
        item = dict(s)
        item["planned_date"] = date.fromisoformat(str(s["planned_date"])[:10])
        specs.append(item)
    persist_draft(db, user_id, specs, keep_user=keep_user, replace_coach=True)
    clear_discarded(db, user_id, monday(week_start))  # an explicit draft lifts the discard marker
    dso.save(db, user_id, monday(week_start), preview.get("options") or {})  # #2334: stored with the week
    preview["applied"] = True
    return preview


def ensure_week_drafted(db: Session, user_id: uuid.UUID, week_start: date) -> bool:
    """Draft this week if it has no coach sessions or drafts. Drafts only; never
    replaces coach or mine rows. Returns True if a draft was written."""
    ws = monday(week_start)
    if week_from_applied(db, user_id, ws) is None:
        try:
            from backend.services.v3_load_plan import apply_load_plan

            apply_load_plan(db, user_id, today=ws)
        except Exception:
            pass
    n_coach = (
        db.query(PlannedSession)
        .filter(
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= ws,
            PlannedSession.planned_date <= ws + timedelta(days=6),
            PlannedSession.plan_source.in_(("coach", "draft")),
        )
        .count()
    )
    if n_coach or was_discarded(db, user_id, ws):  # #2331: never silently refill a week the athlete discarded
        return False
    apply_draft(db, user_id, ws, keep_user=True)
    return True


def auto_draft_empty_weeks(
    db: Session,
    user_id: uuid.UUID,
    *,
    today: Optional[date] = None,
) -> list[date]:
    """Draft the current week only (if empty). Future weeks are drafted by the
    user opening them and pressing Draft the week (#2265)."""
    today = today or today_bangkok()
    done: list[date] = []
    for ws in (monday(today),):
        n_coach = (
            db.query(PlannedSession)
            .filter(
                PlannedSession.user_id == user_id,
                PlannedSession.planned_date >= ws,
                PlannedSession.planned_date <= ws + timedelta(days=6),
                PlannedSession.plan_source.in_(("coach", "draft")),
            )
            .count()
        )
        if n_coach or was_discarded(db, user_id, ws):
            continue
        apply_draft(db, user_id, ws, keep_user=True)
        from backend.services.checkin_next_week import mark_defaults_drafted

        mark_defaults_drafted(db, user_id, ws)
        done.append(ws)
    return done


def auto_draft_all_users(db: Session, *, today: Optional[date] = None) -> int:
    today = today or today_bangkok()
    users = db.query(User.id).filter(User.is_active.is_(True)).all()
    n = 0
    for (uid,) in users:
        drafted = auto_draft_empty_weeks(db, uid, today=today)
        n += len(drafted)
    return n



# ── Draft lifecycle (A-1) ─────────────────────────────────────────────────

def _week_drafts(db: Session, user_id: uuid.UUID, week_start: date) -> list[PlannedSession]:
    ws = monday(week_start)
    return (
        db.query(PlannedSession)
        .filter(
            PlannedSession.user_id == user_id,
            PlannedSession.planned_date >= ws,
            PlannedSession.planned_date <= ws + timedelta(days=6),
            PlannedSession.plan_source == "draft",
        )
        .all()
    )


def accept_draft_row(row: PlannedSession, new_date: Optional[date] = None) -> PlannedSession:
    """draft -> mine (or coach when it came from a coach import), status planned."""
    if (row.plan_source or "") != "draft":
        raise ValueError("not a draft")
    row.plan_source = "coach" if getattr(row, "import_batch_id", None) else "mine"
    row.status = "planned"
    if new_date is not None:
        row.planned_date = new_date
    return row


def accept_week_drafts(db: Session, user_id: uuid.UUID, week_start: date, ids_out: Optional[list] = None) -> int:
    rows = _week_drafts(db, user_id, week_start)
    for r in rows:
        accept_draft_row(r)
        if ids_out is not None:
            ids_out.append(str(r.id))
    db.flush()
    return len(rows)


def revert_week_drafts(db: Session, user_id: uuid.UUID, ids: list[str]) -> int:
    """#2134 Undo for Keep all: put just-kept rows back to draft (own rows only)."""
    n = 0
    for raw in ids:
        try:
            rid = uuid.UUID(str(raw))
        except ValueError:
            continue
        row = db.query(PlannedSession).filter(PlannedSession.id == rid, PlannedSession.user_id == user_id).first()
        if row is None or (row.plan_source or "") == "draft":
            continue
        row.plan_source = "draft"
        row.status = "draft"
        n += 1
    db.flush()
    return n


_SNAP_COLS = ("id", "planned_date", "session_type", "name", "structure", "session_v2", "notes", "plan_source",
              "status", "import_batch_id", "skip_reason", "short_reason", "count_as_done")


def was_discarded(db: Session, user_id: uuid.UUID, week_start: date) -> bool:
    return db.get(WeekDraftDiscard, (user_id, monday(week_start))) is not None


def clear_discarded(db: Session, user_id: uuid.UUID, week_start: date) -> None:
    row = db.get(WeekDraftDiscard, (user_id, monday(week_start)))
    if row is not None:
        db.delete(row)
        db.flush()


def _snapshot(row: PlannedSession) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for c in _SNAP_COLS:
        v = getattr(row, c, None)
        out[c] = v.isoformat() if isinstance(v, date) else (str(v) if isinstance(v, uuid.UUID) else v)
    return out


def discard_week_drafts(db: Session, user_id: uuid.UUID, week_start: date,
                        snapshot_out: Optional[list] = None) -> int:
    """Delete the week's drafts and remember the week so auto-draft leaves it empty (#2331).
    ``snapshot_out`` receives each row's full content so :func:`restore_week_drafts` can put them back exactly."""
    ws = monday(week_start)
    rows = _week_drafts(db, user_id, ws)
    for r in rows:
        if snapshot_out is not None:
            snapshot_out.append(_snapshot(r))
        db.delete(r)
    if db.get(WeekDraftDiscard, (user_id, ws)) is None:
        db.add(WeekDraftDiscard(user_id=user_id, week_start=ws))
    db.flush()
    return len(rows)


def discard_one_draft(db: Session, user_id: uuid.UUID, draft_id: uuid.UUID) -> Optional[dict[str, Any]]:
    """#2332 Discard one draft from the drawer. Returns its snapshot for Undo (restore_week_drafts), None if it
    is not the user's open draft. The week is not marked discarded: the other drafts stay."""
    row = db.get(PlannedSession, draft_id)
    if row is None or row.user_id != user_id or row.plan_source != "draft" or row.status != "draft":
        return None
    snap = _snapshot(row)
    db.delete(row)
    db.flush()
    return snap


def restore_week_drafts(db: Session, user_id: uuid.UUID, week_start: date, drafts: list[dict[str, Any]]) -> int:
    """Undo for Discard drafts: re-create the discarded rows with their ids, day and content. Own week only;
    an id that already exists is left alone."""
    ws = monday(week_start)
    n = 0
    for d in drafts:
        try:
            rid = uuid.UUID(str(d["id"]))
            day = date.fromisoformat(str(d["planned_date"])[:10])
        except (KeyError, ValueError):
            continue
        if not (ws <= day <= ws + timedelta(days=6)) or db.get(PlannedSession, rid) is not None:
            continue
        db.add(PlannedSession(
            id=rid, user_id=user_id, planned_date=day, session_type=d.get("session_type") or "run",
            name=d.get("name"), structure=d.get("structure"), session_v2=d.get("session_v2"),
            notes=d.get("notes"), plan_source="draft", status="draft",
            import_batch_id=d.get("import_batch_id"),
        ))
        n += 1
    clear_discarded(db, user_id, ws)
    db.flush()
    return n


def redraft_after_recovery_change(
    db: Session,
    user_id: uuid.UUID,
    race_date: date,
    old_days: int,
    new_days: int,
    *,
    today: Optional[date] = None,
) -> dict[str, Any]:
    """Re-apply the load plan and re-draft weeks touched by a changed recovery window.

    Explicit user action (the one exception to Q-7): the current week is included.
    Only rows still in draft are replaced; kept and coach sessions are never touched.
    """
    from backend.services.v3_load_plan import apply_load_plan

    today = today or today_bangkok()
    apply_load_plan(db, user_id, today=today)
    lo = race_date + timedelta(days=1)
    hi = race_date + timedelta(days=max(old_days, new_days, 1))
    first_ws = max(monday(lo), monday(today))
    redrafted: list[str] = []
    ws = first_ws
    while ws <= monday(hi):
        end = ws + timedelta(days=6)
        # Whole week: every draft row goes (former recovery days included); kept, coach and done stay.
        for row in (
            db.query(PlannedSession)
            .filter(
                PlannedSession.user_id == user_id,
                PlannedSession.planned_date >= ws,
                PlannedSession.planned_date <= end,
                PlannedSession.plan_source == "draft",
            )
            .all()
        ):
            if not _is_user_kept(row):
                db.delete(row)
        db.flush()
        res = apply_draft(db, user_id, ws, keep_user=True)
        occupied = {
            r.planned_date
            for r in db.query(PlannedSession.planned_date)
            .filter(PlannedSession.user_id == user_id, PlannedSession.planned_date >= ws, PlannedSession.planned_date <= end)
            .all()
        }
        for spec in res.get("sessions") or []:
            d = date.fromisoformat(str(spec["planned_date"])[:10])
            if d >= today and d in occupied:
                redrafted.append(d.isoformat())
        ws += timedelta(days=7)
    return {"old": old_days, "new": new_days, "redrafted_days": sorted(set(redrafted))}
