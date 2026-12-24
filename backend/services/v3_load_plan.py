"""V3-3 load plan: weekly targets from races + settings, applied to Training."""
from __future__ import annotations

from types import SimpleNamespace

from backend.services.request_memo import memoized
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import LoadPlanWeek, LoadPlanWeekSnapshot, Race, RevampLoadSettings
from backend.services.race_tss_estimate import estimate_race_tss
from backend.services.season import current_season_index, recovery_days_for, seasons_for_user
from backend.utils.time import today_bangkok
from backend.services.weekly_rollup import normalize_week_start

CTL_TAU = 42.0
ATL_TAU = 7.0
ACWR_CEILING_MULT = 1.3

PHASE_LABELS = {
    "build": "Build",
    "base": "Base",
    "easier": "Deload",
    "mini_taper": "Mini-taper",
    "recovery": "Recovery",
    "blocked": "Blocked",
    "peak": "Peak",
    "taper": "Taper",
    "race_week": "Race week",
}

# Single owner of the CTL <-> weekly TSS conversion (peak CTL 58 == 440 TSS/wk).
TSS_PER_CTL = 440 / 58


def weekly_tss_for_ctl(ctl: float) -> int:
    """Weekly TSS that sustains the given CTL."""
    return round(float(ctl) * TSS_PER_CTL)


def ctl_for_weekly_tss(tss: float) -> float:
    """CTL sustained by the given weekly TSS."""
    return float(tss) / TSS_PER_CTL


V3_PLAN_DEFAULTS: dict[str, Any] = {
    "peak_ctl": 58.0,
    "max_ramp_ctl": 4.0,
    "easier_every": 3,
    "easier_pct": 0.25,
    "build_ramp_pct": 0.05,
    "a_taper_factors": [0.77, 0.61, 0.39],  # marathon default; half uses default_a_taper_factors
    "b_mini_taper_days": 5,
    "b_mini_taper_pct": 0.30,
    "recovery_after_a_days": 14,
    "recovery_after_b_days": 4,
    "c_train_through": True,
    "guardrail_mult": ACWR_CEILING_MULT,
    "day_roles": ["strength", "strength", "quality", "run", "rest", "run", "long"],
    "hours_available": 8,
    "strength_count": 2,
    "run_tss_band_pct": 0.20,  # X-1: soft check band around the week's run TSS (warns, never cuts)
    "easy_min_minutes": 30,  # X-2: floor for an easy run (never shortened below it)
    "recovery_easy_min_minutes": 20,  # X-2: floor for a recovery-variant easy run
    "long_min_minutes": 60,  # X-2: floor for the long run
    "long_recent_pct": 0.75,  # X-2: long run is at least this share of the recent longest (athlete profile)
    "long_reduced_min_minutes": 45,  # X-2: long-run floor in recovery / taper / race / blocked weeks
    "long_run_share_max": 0.38,  # X-2: warning only: longest long run / the week's run km
    "plyo_count": 1,
    "blocked_ranges": [],
    "hard_days_apart_hours": 48,
    "min_run_days": 4,  # S-3: minimum runs in a drafted week
    "quality_types": None,  # S-6 Advanced: override of the phase quality pair
    "gym_after_run_days": [],  # T-4: weekday indexes (0=Mon) that add a gym session after that day's run
    "base_allow_quality": False,  # V-2 Advanced: one hills / short threshold session a week in base
    "base_quality_type": "hills",  # V-2: "hills" | "threshold" (only read when base_allow_quality)
    # BB-4 (#2357) Advanced: race warning week numbers (owner: race_warnings.WARN_DEFAULTS)
    "warn_marathon_weeks": 8, "warn_a_weeks": 4, "warn_half_weeks": 3, "warn_many_weeks": 8, "warn_many_count": 3, "warn_easy_c_days": 7,
    "ai_refine_enabled": False,  # S-6: stored only, works from sprint U
    "ai_refine_checked": False,  # U-4: remembered Refine with AI checkbox (check-in / Draft the week)
    "ai_read_notes": False,  # S-6: stored only, works from sprint U
}


def merge_v3_settings(raw: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    out = dict(V3_PLAN_DEFAULTS)
    out["a_taper_factors"] = list(out["a_taper_factors"])
    out["day_roles"] = list(out["day_roles"])
    out["blocked_ranges"] = [dict(x) for x in (out.get("blocked_ranges") or [])]
    if not raw:
        return out
    for k, v in raw.items():
        if v is not None:
            out[k] = v
    # Legacy revamp_load_settings.phase keys
    if raw.get("peak_tss") is not None and raw.get("peak_ctl") is None:
        try:
            out["peak_ctl"] = round(float(raw["peak_tss"]) / 7.0, 1)
        except (TypeError, ValueError):
            pass
    taper = raw.get("taper_factors")
    if raw.get("a_taper_factors"):
        out["a_taper_factors"] = [float(x) for x in raw["a_taper_factors"]]
    elif taper:
        old_half = [round(float(x), 2) for x in taper]
        if old_half not in ([0.75, 0.55], [0.75]):
            out["a_taper_factors"] = [float(x) for x in taper]
    return out


def default_a_taper_factors(distance_km: Optional[float]) -> list[float]:
    """Marathon 3 weeks at 77/61/39%; half 2 weeks."""
    try:
        km = float(distance_km or 0)
    except (TypeError, ValueError):
        km = 0.0
    if km >= 40:
        return [0.77, 0.61, 0.39]
    return [0.75, 0.55]


def weekly_target(session: Session, user_id, week_start: date) -> Optional[dict[str, Any]]:
    """Training target for a week from load_plan_weeks only. None if the week is not on the plan."""
    applied = week_from_applied(session, user_id, week_start)
    if applied is None:
        return None
    race = float(applied.get("race_tss") or 0)
    training = applied.get("training_tss")
    stored = applied.get("target_tss")
    if training is None and stored is not None:
        training = max(0.0, float(stored) - race)
    if training is None:
        return None
    return {
        "week_start": applied["week_start"],
        "phase": applied.get("phase"),
        "training_tss": float(training),
        "target_tss": int(round(float(training))),
        "race_tss": int(round(race)),
        "ctl_end": applied.get("ctl_end"),
        "planned_km": applied.get("planned_km"),
        "phase_label": applied.get("phase_label") or applied.get("phase"),
    }


def live_phase_label(session: Session, user_id, week_start: date, *, today: Optional[date] = None) -> Optional[str]:
    """#2338: the per-day phase label, built by phase_label_from_days from the live plan, not the stored row."""
    ws = monday(week_start)
    try:
        plan = plan_from_user(session, user_id, today=today)
    except Exception:
        return None
    for w in plan.get("weeks") or []:
        if w.get("week_start") == ws:
            return w.get("phase_label")
    return None


def settings_from_row(row: Optional[RevampLoadSettings]) -> dict[str, Any]:
    phase = {}
    if row is not None and isinstance(row.phase, dict):
        phase = dict(row.phase)
    if row is not None and row.peak_tss is not None and "peak_ctl" not in phase:
        phase["peak_tss"] = row.peak_tss
    return merge_v3_settings(phase)


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _ctl_step_week(ctl: float, weekly_tss: float, tau: float = CTL_TAU) -> float:
    k = ((tau - 1.0) / tau) ** 7
    daily = weekly_tss / 7.0
    return k * ctl + (1.0 - k) * daily


def _atl_step_week(atl: float, weekly_tss: float, tau: float = ATL_TAU) -> float:
    k = ((tau - 1.0) / tau) ** 7
    daily = weekly_tss / 7.0
    return k * atl + (1.0 - k) * daily


def _overlaps(ws: date, we: date, lo: date, hi: date) -> bool:
    return not (we < lo or ws > hi)


BLOCKED_MODES = ("easy", "none")


def validate_blocked_ranges(items: Any) -> Optional[dict[str, str]]:
    """First problem in a blocked_ranges list as {"field", "error"}, else None."""
    if items is None:
        return None
    if not isinstance(items, list):
        return {"field": "blocked_ranges", "error": "must be a list"}
    spans: list[tuple[date, date]] = []
    for i, it in enumerate(items):
        f = f"blocked_ranges[{i}]"
        if not isinstance(it, dict):
            return {"field": f, "error": "must be an object"}
        try:
            lo = date.fromisoformat(str(it.get("start"))[:10])
        except ValueError:
            return {"field": f + ".start", "error": "start must be YYYY-MM-DD"}
        try:
            hi = date.fromisoformat(str(it.get("end"))[:10])
        except ValueError:
            return {"field": f + ".end", "error": "end must be YYYY-MM-DD"}
        if lo > hi:
            return {"field": f + ".end", "error": "start must be on or before end"}
        if (hi - lo).days + 1 > 366:
            return {"field": f + ".end", "error": "a range can be at most 1 year long"}
        if len(str(it.get("label") or "")) > 30:
            return {"field": f + ".label", "error": "label must be at most 30 characters"}
        if it.get("mode") is not None and it.get("mode") not in BLOCKED_MODES:
            return {"field": f + ".mode", "error": "mode must be easy or none"}
        for a, b in spans:
            if not (hi < a or lo > b):
                return {"field": f, "error": "ranges must not overlap"}
        spans.append((lo, hi))
    return None


def _blocked_ranges(settings: dict[str, Any]) -> list[tuple[date, date, str, str]]:
    """(start, end, label, mode); mode easy|none, missing reads as none."""
    out = []
    for item in settings.get("blocked_ranges") or []:
        label = "Travel"
        mode = "none"
        if isinstance(item, dict):
            a, b = item.get("start") or item.get("from"), item.get("end") or item.get("to")
            label = str(item.get("label") or item.get("name") or "Travel")
            mode = "easy" if item.get("mode") == "easy" else "none"
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            a, b = item[0], item[1]
            if len(item) >= 3:
                label = str(item[2])
        else:
            continue
        try:
            lo = a if isinstance(a, date) else date.fromisoformat(str(a)[:10])
            hi = b if isinstance(b, date) else date.fromisoformat(str(b)[:10])
        except ValueError:
            continue
        if hi < lo:
            lo, hi = hi, lo
        out.append((lo, hi, label, mode))
    return out


def recovery_days_after(cfg: dict[str, Any], priority: str) -> int:
    """Settings default for a priority; delegates to season.recovery_days_for."""
    return recovery_days_for(SimpleNamespace(priority=priority, recovery_days=None), cfg)


_WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _day_kinds(ws, cfg, b_races, a_races, start, blocked) -> list[dict[str, Any]]:
    """Per day: window kind (blocked > recovery > mini_taper) or None for an open day."""
    b_days = int(cfg["b_mini_taper_days"] or 5)
    out = []
    for k in range(7):
        d = ws + timedelta(days=k)
        kind, label, bmode = None, None, None
        for lo, hi, lab, mode in blocked:
            if lo <= d <= hi:
                # easy mode: easy runs only, priced and drafted like a recovery day
                kind, label, bmode = ("recovery" if mode == "easy" else "blocked"), lab, mode
                break
        if kind is None:
            for br in b_races:
                if br.race_date + timedelta(days=1) <= d <= br.race_date + timedelta(days=recovery_days_for(br, cfg)):
                    kind = "recovery"
            for ar in a_races:
                if ar.race_date < start and ar.race_date + timedelta(days=1) <= d <= ar.race_date + timedelta(days=recovery_days_for(ar, cfg)):
                    kind = "recovery"
        if kind is None:
            for br in b_races:
                if br.race_date - timedelta(days=b_days - 1) <= d <= br.race_date:
                    kind = "mini_taper"
        out.append({"date": d, "kind": kind, "blocked_label": label, "blocked_mode": bmode})
    return out


def phase_label_from_days(days: list[dict[str, Any]], fallback: str) -> str:
    """e.g. 'Recovery Mon–Thu · Build Fri–Sat · Travel Sun'; fallback when the week is uniform."""
    if len({x["phase"] for x in days}) <= 1 and not any(x.get("label") for x in days):
        return fallback
    parts: list[str] = []
    i = 0
    while i < len(days):
        j = i
        name = days[i].get("label") or PHASE_LABELS.get(days[i]["phase"], days[i]["phase"])
        while j + 1 < len(days) and (days[j + 1].get("label") or PHASE_LABELS.get(days[j + 1]["phase"], days[j + 1]["phase"])) == name:
            j += 1
        span = _WD[i] if i == j else f"{_WD[i]}–{_WD[j]}"
        parts.append(f"{name} {span}")
        i = j + 1
    return " · ".join(parts)


def _tss_for_ctl(ctl: float, next_ctl: float, tau: float = CTL_TAU) -> float:
    k = ((tau - 1.0) / tau) ** 7
    daily = (next_ctl - k * ctl) / (1.0 - k) if (1.0 - k) else next_ctl
    return max(0.0, daily * 7.0)


def _race_tss_map(races: list, session: Optional[Session] = None) -> dict[date, list[dict[str, Any]]]:
    from backend.services.race_day_tss import race_estimate

    by_day: dict[date, list[dict[str, Any]]] = {}
    for r in races:
        pri = str(getattr(r, "priority", None) or "C").upper()
        try:  # #2133: the one race estimate
            tss = (race_estimate(session, r) or {}).get("tss") or 0
        except Exception:
            tss = 0
        by_day.setdefault(r.race_date, []).append(
            {
                "race": r,
                "priority": pri,
                "tss": float(tss),
                "name": r.name,
            }
        )
    return by_day


def build_load_plan(
    season: dict[str, Any],
    settings: Optional[dict[str, Any]],
    today: date,
    *,
    ctl: float = 41.0,
    races: Optional[list] = None,
    session: Optional[Session] = None,
    base_weeks: Optional[dict[date, dict[str, Any]]] = None,
) -> dict[str, Any]:
    """One row per week: phase, training_tss, race_tss, target_tss, planned_km, ctl_end.

    Solve backwards from race day: peak weeks, then A-taper (including race week
    as the last factor), then ramp from today's CTL at most max_ramp per week.
    Weeks in ``base_weeks`` ({monday: {"tss", "targets", ...}}, owner:
    base_targets.base_week_map) are phase base at the target-minutes TSS; race,
    taper, recovery, blocked and mini-taper weeks still win over base.
    Mini-taper / blocked / recovery / deload are local cuts, not a ramp reset.
    Build weeks rise by build_ramp_pct (5%) from the uncut series; a deload
    week drops from that week's uncut value, and the next build week continues
    the 5% series as if the deload had not happened.
    """
    cfg = merge_v3_settings(settings)
    start = season.get("start") or today
    end = season.get("end") or (today + timedelta(days=90))
    if isinstance(start, str):
        start = date.fromisoformat(start[:10])
    if isinstance(end, str):
        end = date.fromisoformat(end[:10])
    races = list(races or season.get("race_objs") or [])
    peak_ctl = float(cfg["peak_ctl"])
    max_ramp = float(cfg["max_ramp_ctl"])
    taper_factors = [float(x) for x in cfg["a_taper_factors"]]
    taper_n = max(1, len(taper_factors))
    easier_every = int(cfg["easier_every"] or 0)
    easier_pct = float(cfg["easier_pct"])
    ramp_pct = float(cfg.get("build_ramp_pct") or 0.05)
    b_days = int(cfg["b_mini_taper_days"] or 5)
    b_pct = float(cfg["b_mini_taper_pct"])
    blocked = _blocked_ranges(cfg)
    guard = float(cfg["guardrail_mult"])
    peak_training = weekly_tss_for_ctl(peak_ctl)

    a_week = monday(end)
    first_week = monday(start)
    weeks_dates: list[date] = []
    w = first_week
    while w <= a_week:
        weeks_dates.append(w)
        w += timedelta(days=7)
    n = len(weeks_dates)
    race_i = n - 1
    taper_start = max(0, race_i - taper_n + 1)
    peak_hold = 2
    peak_start = max(0, taper_start - peak_hold)
    peak_idxs = set(range(peak_start, taper_start))
    taper_idxs = {i: taper_factors[i - taper_start] for i in range(taper_start, n)}

    b_races = [r for r in races if str(getattr(r, "priority", "")).upper() == "B"]
    a_races = [r for r in races if str(getattr(r, "priority", "")).upper() == "A"]
    race_days = _race_tss_map(races, session=session)

    weeks_to_peak = max(1, peak_start)
    needed_rate = (peak_ctl - float(ctl)) / weeks_to_peak
    reachable = needed_rate <= max_ramp + 1e-9
    rate = min(max_ramp, max(0.2, needed_rate))
    reachable_peak = float(ctl) + max_ramp * weeks_to_peak
    warning = None
    if not reachable:
        warning = (
            f"Peak CTL {int(round(peak_ctl))} is not reachable at +{max_ramp:g}/wk; "
            f"plan peaks near {int(round(reachable_peak))}."
        )
    start_training = float(ctl) * 7.8

    base_week_map = base_weeks or {}
    rows: list[dict[str, Any]] = []
    cap_warnings: list[str] = []
    cap_details: list[str] = []
    ctl_now = float(ctl)
    atl_now = float(ctl)
    trailing: list[float] = [ctl_now * 7.0] * 4
    build_step = 0
    prev_cut = False
    pct_cap = 0.0
    n_build = max(1, peak_start)

    for i, ws in enumerate(weeks_dates):
        we = ws + timedelta(days=6)
        week_races: list[dict[str, Any]] = []
        d = ws
        while d <= we:
            week_races.extend(race_days.get(d) or [])
            d += timedelta(days=1)
        c_tss = sum(x["tss"] for x in week_races if x["priority"] == "C")
        ab_tss = sum(x["tss"] for x in week_races if x["priority"] in ("A", "B"))

        kinds = _day_kinds(ws, cfg, b_races, a_races, start, blocked)
        kind_set = [k["kind"] for k in kinds]
        mini_days = sum(1 for k in kind_set if k == "mini_taper")
        n_rec = sum(1 for k in kind_set if k == "recovery")
        n_blk = sum(1 for k in kind_set if k == "blocked")
        recov = n_rec > 0
        blocked_hit = n_blk > 0
        mixed = (n_rec + n_blk) > 0 and (n_rec + n_blk) < 7
        blocked_label = next((k["blocked_label"] for k in kinds if k["blocked_label"]), "Travel")

        if i == race_i:
            phase = "race_week"
        elif i in taper_idxs and i != race_i:
            phase = "taper"
        elif recov:
            phase = "recovery"
        elif blocked_hit:
            phase = "blocked"
        elif ws in base_week_map and not mini_days:
            phase = "base"
        elif mini_days:
            phase = "mini_taper"
        elif i in peak_idxs:
            phase = "peak"
        else:
            phase = "build"

        if phase == "base":
            base = float(base_week_map[ws]["tss"])
        elif phase in ("build", "peak"):
            if phase == "peak" or i in peak_idxs:
                phase = "peak"
                base = float(peak_training)
                pct_cap = base
            else:
                build_step += 1
                uncut = min(peak_training, start_training * ((1.0 + ramp_pct) ** (build_step - 1)))
                if easier_every and build_step % easier_every == 0:
                    base = uncut * (1.0 - easier_pct)
                    phase = "easier"
                else:
                    base = uncut
                pct_cap = uncut
        elif phase == "taper":
            base = peak_training * taper_idxs[i]
        elif phase == "race_week":
            base = peak_training * taper_factors[-1]
        elif phase == "recovery":
            base = _tss_for_ctl(ctl_now, max(float(ctl), ctl_now - 1.0))
        elif phase == "blocked":
            base = _tss_for_ctl(ctl_now, max(float(ctl), ctl_now - 1.0))
        else:
            uncut = min(peak_training, start_training * ((1.0 + ramp_pct) ** max(0, build_step)))
            base = uncut

        day_phases: Optional[list[str]] = None
        if mixed and phase in ("recovery", "blocked"):
            # Per-day pricing: open days at the underlying phase's weekly load x open/7,
            # recovery days at the recovery budget, blocked days 0, mini-taper days via the cut.
            open_phase = "peak" if i in peak_idxs else "build"
            if open_phase == "peak":
                open_load = float(peak_training)
            else:
                open_load = min(peak_training, start_training * ((1.0 + ramp_pct) ** max(0, build_step)))
            rec_budget = min(
                _tss_for_ctl(ctl_now, max(float(ctl), ctl_now - 1.0)) / 7.0,
                open_load / 7.0,
            )
            ref = min(open_load, start_training * 0.85 + 20.0)
            mini_active = max(0, mini_days - (1 if ab_tss else 0))
            open_n = 7 - n_rec - n_blk - mini_days
            base = (
                open_load * open_n / 7.0
                + rec_budget * n_rec
                + ref * mini_active * (1.0 - b_pct) / 7.0
            )
            day_phases = [k["kind"] or open_phase for k in kinds]
        elif mini_days and phase in ("mini_taper", "build", "easier"):
            # Cut only the days inside the window. Race day itself has no training.
            ref = min(float(base), start_training * 0.85 + 20.0)
            active = max(0, mini_days - (1 if ab_tss else 0))
            base = ref * (active * (1.0 - b_pct)) / 7.0
            phase = "mini_taper"

        ceiling = guard * (sum(trailing) / len(trailing) if trailing else base)
        if base > ceiling and phase in ("build", "easier") and not prev_cut:
            base = ceiling

        # C train-through: race TSS replaces long-run TSS, week total stays on the ramp.
        if c_tss and cfg.get("c_train_through") and phase not in ("race_week", "mini_taper"):
            training = max(0.0, base - c_tss)
            race_tss_used = c_tss + ab_tss
            target = training + race_tss_used
        else:
            training = float(base)
            race_tss_used = c_tss + ab_tss
            target = training + race_tss_used

        # CTL/ATL follow training load only — race TSS is stacked on the chart, not Banister.
        # ctl_end is always the Banister step from training_tss. In build/peak weeks
        # we solve the LOAD that reaches the wanted CTL step, then cap it.
        if phase in ("build", "peak") and not prev_cut:
            step = max_ramp if i >= taper_start - 6 else rate
            wanted = min(peak_ctl, ctl_now + min(step, max_ramp))
            solved = _tss_for_ctl(ctl_now, max(wanted, ctl_now))
            ramp_cap = _tss_for_ctl(ctl_now, ctl_now + max_ramp)
            guard_cap = guard * (sum(trailing) / len(trailing)) if trailing else solved
            from backend.services.week_draft import run_tss  # local: avoid import cycle
            hours_cap = run_tss(float(cfg["hours_available"]) * 60.0, "longrun")
            load = max(solved, float(training) + c_tss if (c_tss and cfg.get("c_train_through")) else float(training))
            binding = []
            for name, cap in (("ramp", ramp_cap), ("build_ramp", pct_cap), ("guardrail", guard_cap), ("hours", hours_cap)):
                if load > cap + 1e-9:
                    load, binding = cap, [name]
            if binding and wanted - _ctl_step_week(ctl_now, load) > 0.05 and binding[0] not in ("ramp",) and we >= today:
                # X-8: only weeks that have not ended are checks; plain words, technical cause in detail.
                plain = {
                    "guardrail": "stay within %gx your recent weeks" % guard,
                    "build_ramp": "stay within a %g%% rise on last week" % (ramp_pct * 100),
                    "hours": "fit the %g h/wk you have available" % float(cfg["hours_available"]),
                }[binding[0]]
                tech = {
                    "guardrail": "guardrail (%gx trailing load)" % guard,
                    "build_ramp": "build ramp (%g%% week on week)" % (ramp_pct * 100),
                    "hours": "%g h/wk available" % float(cfg["hours_available"]),
                }[binding[0]]
                got = _ctl_step_week(ctl_now, load)
                cap_warnings.append(
                    f"{ws.day} {ws.strftime('%b')} \u00b7 load held back to {plain} "
                    f"(CTL {got:.1f} instead of {wanted:.1f})."
                )
                cap_details.append(f"Load capped by {tech}; week of {ws.isoformat()}.")
            training = max(0.0, load - c_tss) if (c_tss and cfg.get("c_train_through")) else load
            target = training + race_tss_used
        load_for_ctl = float(training)
        ctl_end = _ctl_step_week(ctl_now, load_for_ctl)

        atl_now = _atl_step_week(atl_now, load_for_ctl)
        tsb_end = ctl_end - atl_now
        ctl_now = ctl_end
        trailing.append(target)
        if len(trailing) > 4:
            trailing.pop(0)
        prev_cut = phase in ("easier", "recovery", "blocked", "mini_taper")

        label = PHASE_LABELS.get(phase, phase.replace("_", " ").title())
        if phase == "blocked":
            label = f"Blocked · {blocked_label}"
        days_out = []
        for k, dk in enumerate(kinds):
            if day_phases is not None:
                dph = day_phases[k]
            elif dk["kind"] in ("recovery", "blocked"):
                dph = dk["kind"]
            elif phase == "mini_taper" and dk["kind"] is None:
                dph = "build"
            elif phase in ("recovery", "blocked") and dk["kind"] is None:
                dph = "peak" if i in peak_idxs else "build"
            else:
                dph = phase
            entry = {"date": dk["date"].isoformat(), "phase": dph}
            if dk["blocked_label"] and dph == dk["kind"] and dph in ("blocked", "recovery"):
                entry["label"] = dk["blocked_label"]
                if dk["blocked_mode"]:
                    entry["blocked_mode"] = dk["blocked_mode"]
            days_out.append(entry)
        if len({x["phase"] for x in days_out}) > 1:
            label = phase_label_from_days(days_out, label)
        rows.append(
            {
                "week_start": ws,
                "week_end": we,
                "phase": phase,
                "phase_label": label,
                "days": days_out,
                "training_tss": round(float(training), 1),
                "race_tss": round(float(race_tss_used), 1),
                "target_tss": round(float(training), 1),
                "planned_km": round(max(0.0, training) / 12.0, 1),
                **({"base_targets": base_week_map[ws]["targets"]} if phase == "base" else {}),
                "ctl_end": int(round(ctl_end)),
                "ctl_end_raw": round(ctl_end, 2),
                "atl_end": round(atl_now, 2),
                "tsb_end": round(tsb_end, 1),
                "races": [
                    {"name": x["name"], "priority": x["priority"], "tss": x["tss"]}
                    for x in week_races
                ],
            }
        )

    race_day_tsb = rows[-1]["tsb_end"] if rows else 0.0
    peak_seen = max((r["ctl_end_raw"] for r in rows), default=float(ctl))
    peak_week = max((r["training_tss"] for r in rows if r["phase"] in ("peak", "build")), default=0)
    out = {
        "today": today.isoformat(),
        "season_name": season.get("name"),
        "season_start": start.isoformat(),
        "season_end": end.isoformat(),
        "starting_ctl": float(ctl),
        "weeks": rows,
        "peak_week_tss": peak_week,
        "race_day_tsb": race_day_tsb,
        "settings": {
            "peak_ctl": peak_ctl,
            "max_ramp_ctl": max_ramp,
            "a_taper_factors": taper_factors,
        },
    }
    out["warnings"] = ([warning] if warning else []) + cap_warnings
    out["checks"] = (
        ([{"text": warning, "detail": "Peak CTL needs a steeper ramp than your max weekly rise."}] if warning else [])
        + [{"text": t, "detail": d} for t, d in zip(cap_warnings, cap_details)]
    )
    if not reachable:
        out["reachable_peak"] = round(min(peak_ctl, peak_seen, reachable_peak), 1)
        out["warning"] = warning
    elif cap_warnings:
        out["warning"] = cap_warnings[0]
    return out


def changed_days(base: dict[str, Any], new: dict[str, Any]) -> list[dict[str, str]]:
    """Days whose phase differs between two plans: [{date, from, to}] (owner of the popover's live note)."""
    old = {d["date"]: d["phase"] for w in base.get("weeks") or [] for d in w.get("days") or []}
    out = []
    for w in new.get("weeks") or []:
        for d in w.get("days") or []:
            was = old.get(d["date"])
            if was is not None and was != d["phase"]:
                out.append({"date": d["date"], "from": was, "to": d["phase"]})
    return sorted(out, key=lambda x: x["date"])


def plan_from_user(
    session: Session,
    user_id: uuid.UUID,
    *,
    today: Optional[date] = None,
    draft_settings: Optional[dict[str, Any]] = None,
    ctl: Optional[float] = None,
) -> dict[str, Any]:
    today = today or today_bangkok()
    row = session.get(RevampLoadSettings, user_id)
    settings = merge_v3_settings({**settings_from_row(row), **(draft_settings or {})})
    seasons = seasons_for_user(session, user_id, today=today, settings=settings)
    idx = current_season_index(seasons, today)
    season = seasons[idx] if seasons else {"start": today, "end": today + timedelta(days=90), "name": "Open season"}
    # Races inside the season (plus the closing A race).
    q = session.query(Race).filter(Race.user_id == user_id, Race.status != "abandoned")
    races = q.order_by(Race.race_date).all()
    start, end = season.get("start"), season.get("end")
    in_season = []
    for r in races:
        if start and r.race_date < start:
            continue
        if end and r.race_date > end:
            continue
        in_season.append(r)
    if ctl is None:
        ctl = _live_ctl(session, user_id, today)
    stored_phase = row.phase if row is not None and isinstance(row.phase, dict) else {}
    if not stored_phase.get("a_taper_factors"):
        a_races = [r for r in in_season if str(getattr(r, "priority", "")).upper() == "A"]
        if a_races:
            settings["a_taper_factors"] = default_a_taper_factors(getattr(a_races[-1], "distance_km", None))
    season_dict = {
        "name": season.get("name"),
        "start": start,
        "end": end,
        "a_race": season.get("a_race"),
    }
    # Attach Status estimates for A/B so RPE ≥ 8 uses all-out time.
    _attach_estimates(session, in_season)
    base_weeks = _base_weeks(session, user_id, settings)
    return build_load_plan(season_dict, settings, today, ctl=ctl, races=in_season, session=session, base_weeks=base_weeks)


def _base_weeks(session: Session, user_id, settings: dict[str, Any]) -> dict[date, dict[str, Any]]:
    from backend.services.base_targets import base_week_map, blocks_for_user

    blocks = blocks_for_user(session, user_id)
    if not blocks:
        return {}
    pace = None
    try:
        from backend.services.athlete_profile import athlete_profile

        prof = athlete_profile(session, user_id, today_bangkok())
        pace = ((prof.get("thresholds") or {}).get("threshold_pace") or {}).get("value")
    except Exception:
        pace = None
    return base_week_map(session, user_id, settings=settings, threshold_pace=pace, blocks=blocks)


def _attach_estimates(session: Session, races: list) -> None:
    from backend.services.race_finish_estimate import estimate_race_finish

    for r in races:
        if str(getattr(r, "priority", "")).upper() == "C":
            continue
        try:
            est = estimate_race_finish(r.user_id, r, db=session)
            if est and not est.get("unavailable") and est.get("est_sec"):
                r.status_estimate_sec = int(est["est_sec"])
        except Exception:
            pass


def _live_ctl(session: Session, user_id, today: date) -> float:
    try:
        from backend.models import TrainingLoadSnapshot

        row = (
            session.query(TrainingLoadSnapshot)
            .filter(
                TrainingLoadSnapshot.user_id == user_id,
                TrainingLoadSnapshot.snapshot_date <= today,
            )
            .order_by(TrainingLoadSnapshot.snapshot_date.desc())
            .first()
        )
        if row is not None and row.ctl is not None:
            return float(row.ctl)
    except Exception:
        pass
    return 41.0


def apply_load_plan(
    session: Session,
    user_id: uuid.UUID,
    *,
    today: Optional[date] = None,
    draft_settings: Optional[dict[str, Any]] = None,
    persist_settings: bool = False,
) -> dict[str, Any]:
    today = today or today_bangkok()
    plan = plan_from_user(session, user_id, today=today, draft_settings=draft_settings)
    if persist_settings and draft_settings is not None:
        row = session.get(RevampLoadSettings, user_id)
        if row is None:
            row = RevampLoadSettings(user_id=user_id)
            session.add(row)
        phase = dict(row.phase or {}) if isinstance(row.phase, dict) else {}
        phase.update(draft_settings)
        row.phase = phase
        if "peak_ctl" in draft_settings:
            row.peak_tss = float(weekly_tss_for_ctl(draft_settings["peak_ctl"]))
    weeks = plan["weeks"]
    existing = {
        r.week_start: r
        for r in session.query(LoadPlanWeek).filter(LoadPlanWeek.user_id == user_id).all()
    }
    keep = set()
    next_week = monday(today) + timedelta(days=7)
    for spec in weeks:
        ws = spec["week_start"]
        keep.add(ws)
        row = existing.get(ws)
        if ws < next_week and row is not None:
            # Current/past weeks stay as applied; only Draft-the-rest, session
            # edits or a race recovery_days change touch them.
            continue
        if row is None:
            row = LoadPlanWeek(user_id=user_id, week_start=ws)
            session.add(row)
        row.phase = spec["phase"]
        row.training_tss = spec["training_tss"]
        row.race_tss = spec["race_tss"]
        row.target_tss = spec["target_tss"]
        row.planned_km = spec["planned_km"]
        row.ctl_end = spec["ctl_end"]
        row.phase_label = spec.get("phase_label")
        _upsert_snapshot(session, user_id, spec)
    for ws, row in existing.items():
        if ws not in keep and ws >= next_week:
            session.delete(row)
    session.flush()
    session.flush()
    plan["applied"] = True
    return plan


def _upsert_snapshot(session: Session, user_id, spec: dict[str, Any]) -> None:
    ws = spec["week_start"]
    row = (
        session.query(LoadPlanWeekSnapshot)
        .filter(LoadPlanWeekSnapshot.user_id == user_id, LoadPlanWeekSnapshot.week_start == ws)
        .first()
    )
    if row is None:
        row = LoadPlanWeekSnapshot(user_id=user_id, week_start=ws, target_tss=spec["target_tss"], phase=spec["phase"][:20])
        session.add(row)
    else:
        row.target_tss = spec["target_tss"]
        row.phase = spec["phase"][:20]


@memoized("week_from_applied")
def week_from_applied(session: Session, user_id, week_start: date) -> Optional[dict[str, Any]]:
    ws = normalize_week_start(week_start)
    row = (
        session.query(LoadPlanWeek)
        .filter(LoadPlanWeek.user_id == user_id, LoadPlanWeek.week_start == ws)
        .first()
    )
    if row is None:
        return None
    try:
        target = float(row.target_tss)
        training = float(row.training_tss)
        race_tss = float(row.race_tss or 0)
        ws = row.week_start.isoformat()
    except (TypeError, ValueError, AttributeError):
        return None
    return {
        "week_start": ws,
        "phase": str(row.phase),
        "training_tss": training,
        "race_tss": race_tss,
        "target_tss": target,
        "planned_km": row.planned_km,
        "ctl_end": row.ctl_end,
        "phase_label": getattr(row, "phase_label", None),
    }


def rebuild_if_ctl_moved(
    session: Session,
    user_id: uuid.UUID,
    *,
    today: Optional[date] = None,
    threshold: float = 1.0,
) -> bool:
    today = today or today_bangkok()
    live = _live_ctl(session, user_id, today)
    plan = plan_from_user(session, user_id, today=today, ctl=live)
    if not plan.get("weeks"):
        return False
    stored = week_from_applied(session, user_id, monday(today))
    if stored is None:
        apply_load_plan(session, user_id, today=today)
        return True
    # Compare the plan's CTL at next week's start (this week's ctl_end) with
    # a fresh projection from live CTL; the current week itself is frozen.
    cur = next((w for w in plan["weeks"] if w["week_start"] == monday(today)), plan["weeks"][0])
    if abs(float(cur.get("ctl_end") or 0) - float(stored.get("ctl_end") or 0)) >= threshold:
        apply_load_plan(session, user_id, today=today)
        return True
    return False
