"""V3-3 load plan: weekly targets from races + settings, applied to Training."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.models import LoadPlanWeek, LoadPlanWeekSnapshot, Race, RevampLoadSettings
from backend.services.race_tss_estimate import estimate_race_tss
from backend.services.season import current_season_index, seasons_for_user
from backend.utils.time import today_bangkok
from backend.services.weekly_rollup import normalize_week_start

CTL_TAU = 42.0
ATL_TAU = 7.0
ACWR_CEILING_MULT = 1.3

PHASE_LABELS = {
    "build": "Build",
    "easier": "Deload",
    "mini_taper": "Mini-taper",
    "recovery": "Recovery",
    "blocked": "Blocked",
    "peak": "Peak",
    "taper": "Taper",
    "race_week": "Race week",
}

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
    "plyo_count": 1,
    "blocked_ranges": [{"start": "2026-12-27", "end": "2027-01-01", "label": "Travel"}],
    "hard_days_apart_hours": 48,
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
    if not raw.get("blocked_ranges"):
        out["blocked_ranges"] = list(V3_PLAN_DEFAULTS["blocked_ranges"])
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
    }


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


def _blocked_ranges(settings: dict[str, Any]) -> list[tuple[date, date, str]]:
    out = []
    for item in settings.get("blocked_ranges") or []:
        label = "Travel"
        if isinstance(item, dict):
            a, b = item.get("start") or item.get("from"), item.get("end") or item.get("to")
            label = str(item.get("label") or item.get("name") or "Travel")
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
        out.append((lo, hi, label))
    return out


def _tss_for_ctl(ctl: float, next_ctl: float, tau: float = CTL_TAU) -> float:
    k = ((tau - 1.0) / tau) ** 7
    daily = (next_ctl - k * ctl) / (1.0 - k) if (1.0 - k) else next_ctl
    return max(0.0, daily * 7.0)


def _race_tss_map(races: list, session: Optional[Session] = None) -> dict[date, list[dict[str, Any]]]:
    by_day: dict[date, list[dict[str, Any]]] = {}
    for r in races:
        pri = str(getattr(r, "priority", None) or "C").upper()
        est_sec = None
        if pri != "C":
            # Prefer explicit estimate on the object (tests pass it); else goal.
            est_sec = getattr(r, "status_estimate_sec", None)
            if est_sec is None and pri in ("A", "B") and getattr(r, "planned_rpe", None) and int(r.planned_rpe or 0) >= 8:
                # All-out: tests pass status_estimate_sec; live path fills later.
                est_sec = getattr(r, "_status_estimate_sec", None)
        tss = estimate_race_tss(r, est_sec, session=session).get("tss") or 0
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
) -> dict[str, Any]:
    """One row per week: phase, training_tss, race_tss, target_tss, planned_km, ctl_end.

    Solve backwards from race day: peak weeks, then A-taper (including race week
    as the last factor), then ramp from today's CTL at most max_ramp per week.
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
    rec_b = int(cfg["recovery_after_b_days"])
    rec_a = int(cfg["recovery_after_a_days"])
    blocked = _blocked_ranges(cfg)
    guard = float(cfg["guardrail_mult"])
    peak_training = round(peak_ctl * 440.0 / 58.0)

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

    rows: list[dict[str, Any]] = []
    ctl_now = float(ctl)
    atl_now = float(ctl)
    trailing: list[float] = [ctl_now * 7.0] * 4
    build_step = 0
    prev_cut = False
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

        recov = False
        blocked_hit = False
        blocked_label = "Travel"
        mini_days = 0
        for br in b_races:
            rec_lo = br.race_date + timedelta(days=1)
            rec_hi = br.race_date + timedelta(days=rec_b)
            if _overlaps(ws, we, rec_lo, rec_hi):
                recov = True
            win_lo = br.race_date - timedelta(days=b_days - 1)
            win_hi = br.race_date
            overlap = 0
            dd = ws
            while dd <= we:
                if win_lo <= dd <= win_hi:
                    overlap += 1
                dd += timedelta(days=1)
            if overlap:
                mini_days = max(mini_days, overlap)
        for ar in a_races:
            rec_lo = ar.race_date + timedelta(days=1)
            rec_hi = ar.race_date + timedelta(days=rec_a)
            if _overlaps(ws, we, rec_lo, rec_hi) and ar.race_date < start:
                recov = True
        for lo, hi, lab in blocked:
            if _overlaps(ws, we, lo, hi):
                blocked_hit = True
                blocked_label = lab

        if i == race_i:
            phase = "race_week"
        elif i in taper_idxs and i != race_i:
            phase = "taper"
        elif recov:
            phase = "recovery"
        elif blocked_hit:
            phase = "blocked"
        elif mini_days:
            phase = "mini_taper"
        elif i in peak_idxs:
            phase = "peak"
        else:
            phase = "build"

        if phase in ("build", "peak"):
            if phase == "peak" or i in peak_idxs:
                phase = "peak"
                base = float(peak_training)
            else:
                build_step += 1
                uncut = min(peak_training, start_training * ((1.0 + ramp_pct) ** (build_step - 1)))
                if easier_every and build_step % easier_every == 0:
                    base = uncut * (1.0 - easier_pct)
                    phase = "easier"
                else:
                    base = uncut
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

        if mini_days and phase in ("mini_taper", "build", "easier"):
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
        load_for_ctl = float(training)
        ctl_end = _ctl_step_week(ctl_now, load_for_ctl)
        if phase in ("build", "peak") and not prev_cut and ctl_end - ctl_now > max_ramp + 0.05:
            load_for_ctl = _tss_for_ctl(ctl_now, ctl_now + max_ramp)
            if phase != "peak":
                training = load_for_ctl
                if c_tss and cfg.get("c_train_through") and phase not in ("mini_taper",):
                    training = max(0.0, load_for_ctl - c_tss)
                target = training + race_tss_used
            ctl_end = _ctl_step_week(ctl_now, load_for_ctl)
        if phase in ("mini_taper", "recovery", "blocked", "easier"):
            ctl_end = max(ctl_end, ctl_now - 0.4)
        elif phase in ("build", "peak"):
            step = max_ramp if i >= taper_start - 6 else rate
            ctl_end = min(peak_ctl, max(ctl_end, ctl_now + min(step, max_ramp)))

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
        rows.append(
            {
                "week_start": ws,
                "week_end": we,
                "phase": phase,
                "phase_label": label,
                "training_tss": round(float(training), 1),
                "race_tss": round(float(race_tss_used), 1),
                "target_tss": round(float(training), 1),
                "planned_km": round(max(0.0, training) / 12.0, 1),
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
    if not reachable:
        out["reachable_peak"] = round(min(peak_ctl, peak_seen, reachable_peak), 1)
        out["warning"] = warning
    return out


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
    return build_load_plan(season_dict, settings, today, ctl=ctl, races=in_season, session=session)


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
    row_settings = session.get(RevampLoadSettings, user_id)
    if row_settings is not None:
        phase = dict(row_settings.phase or {}) if isinstance(row_settings.phase, dict) else {}
        if not phase.get("blocked_ranges"):
            phase["blocked_ranges"] = list(V3_PLAN_DEFAULTS["blocked_ranges"])
            row_settings.phase = phase
    if persist_settings and draft_settings is not None:
        row = session.get(RevampLoadSettings, user_id)
        if row is None:
            row = RevampLoadSettings(user_id=user_id)
            session.add(row)
        phase = dict(row.phase or {}) if isinstance(row.phase, dict) else {}
        phase.update(draft_settings)
        row.phase = phase
        if "peak_ctl" in draft_settings:
            row.peak_tss = float(draft_settings["peak_ctl"]) * 7.5
    weeks = plan["weeks"]
    existing = {
        r.week_start: r
        for r in session.query(LoadPlanWeek).filter(LoadPlanWeek.user_id == user_id).all()
    }
    keep = set()
    for spec in weeks:
        ws = spec["week_start"]
        keep.add(ws)
        row = existing.get(ws)
        if row is None:
            row = LoadPlanWeek(user_id=user_id, week_start=ws)
            session.add(row)
        row.phase = spec["phase"]
        row.training_tss = spec["training_tss"]
        row.race_tss = spec["race_tss"]
        row.target_tss = spec["target_tss"]
        row.planned_km = spec["planned_km"]
        row.ctl_end = spec["ctl_end"]
        _upsert_snapshot(session, user_id, spec)
    for ws, row in existing.items():
        if ws not in keep and ws >= monday(today):
            session.delete(row)
    session.flush()
    try:
        from backend.services.week_draft import auto_draft_empty_weeks

        auto_draft_empty_weeks(session, user_id, today=today)
    except Exception:
        pass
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
    first = plan["weeks"][0]
    if abs(float(first.get("ctl_end") or 0) - live) >= threshold:
        apply_load_plan(session, user_id, today=today)
        return True
    return False
