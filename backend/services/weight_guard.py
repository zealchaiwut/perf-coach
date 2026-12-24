"""V-4 weight trend and deficit guard: one owner, training signals only (no food, no calories).

Weights come from the Body weigh-in owner (``weight_stats``: WeightEntry rows + the OLS-on-EWMA slope); the
goal from the existing ``WeightTarget``; week type from ``v3_load_plan.weekly_target`` (plan phase); RPE and long
run rules from ``session_builder.feedback_rules`` (T-6 owner); HR at the easy reference from
``aerobic_efficiency`` (V-5 owner); race estimate from ``race_finish_estimate``. Bands are % of body weight
per week, per user (``UserPreferences.weight_guard_bands``). The pure functions take plain values so each
rule is unit-testable. No maths in JS.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any, Optional

# Rate bands, % of body weight lost per week: (lower edge, upper edge).
DEFAULT_BANDS: dict[str, tuple[float, float]] = {"base": (0.5, 0.8), "build": (0.25, 0.4), "maintenance": (0.0, 0.0)}
# #2355: peak weeks before the taper are Lose (as on board 24a); only taper and race week are Hold.
MAINTENANCE_PHASES = ("taper", "race_week")
# #2355: day/week phases that are Hold in the weight plan. weight_plan and the guard share hold_phase().
HOLD_PHASES = ("blocked", "recovery", "taper", "race_week")
BASE_PHASES = ("base",)
HR_RISE_BPM = 3.0  # HR at the easy reference up by this much vs the earlier weeks = "rising"
SUGGEST = "Eat at maintenance for 3–4 days."
# Rough rule, used because race_finish_estimate does not take body weight: 1% body weight ~ 1% finish time.
TIME_PCT_PER_BODY_PCT = 1.0
SLEEP_BAD_BUCKET = "0-2"


# ── pure rules ───────────────────────────────────────────────────────────────

def hold_phase(phase: Optional[str]) -> bool:
    """The one Hold/Lose rule (#2355): travel/blocked, recovery, taper and race week hold; every other phase loses."""
    return phase in HOLD_PHASES


def week_type(phase: Optional[str]) -> str:
    if phase in MAINTENANCE_PHASES:
        return "maintenance"
    if phase in BASE_PHASES:
        return "base"
    return "build"


def resolve_bands(stored: Optional[dict]) -> dict[str, tuple[float, float]]:
    out = dict(DEFAULT_BANDS)
    for k, v in (stored or {}).items():
        if k in ("base", "build") and isinstance(v, (list, tuple)) and len(v) == 2:
            lo, hi = float(v[0]), float(v[1])
            if 0 <= lo <= hi <= 3:
                out[k] = (lo, hi)
    return out


def window_avg(entries: list[dict], end: date, days: int = 7) -> Optional[float]:
    vals = [e["weight_kg"] for e in entries if end - timedelta(days=days - 1) <= e["date"] <= end]
    return sum(vals) / len(vals) if vals else None


def weekly_avgs(entries: list[dict], today: date, n: int = 3) -> list[Optional[float]]:
    """Newest first: 7-day averages ending today, today-7, ..."""
    return [window_avg(entries, today - timedelta(days=7 * i)) for i in range(n)]


def band_status(wtype: str, loss_pct: Optional[float], bands: dict[str, tuple[float, float]]) -> Optional[str]:
    if wtype == "maintenance":
        return "maintenance week"
    if loss_pct is None:
        return None
    lo, hi = bands[wtype]
    if loss_pct > hi:
        return "too fast"
    if loss_pct < lo:
        return "too slow"
    return "on track"


def hr_rising(points: list[Optional[float]]) -> bool:
    """points oldest -> newest weekly HR at the easy reference."""
    pts = [p for p in points if p is not None]
    if len(pts) < 3:
        return False
    return pts[-1] - sum(pts[:-1]) / len(pts[:-1]) >= HR_RISE_BPM


def fast_two_weeks(avgs: list[Optional[float]], upper_pct: float) -> bool:
    """avgs newest first (>= 3). True when both of the last two weekly losses exceed the upper edge."""
    if len(avgs) < 3 or any(a is None for a in avgs[:3]):
        return False
    return all((avgs[i + 1] - avgs[i]) / avgs[i + 1] * 100 > upper_pct for i in (0, 1))


def pick_warning(*, sleep_poor: bool, rpe_over: bool, hr_up: bool, long_hard: bool, fast_loss: bool) -> Optional[dict[str, str]]:
    """First match in the spec priority order."""
    for key, hit, reason in (
        ("sleep", sleep_poor, "Poor sleep in your weekly check-in"),
        ("rpe", rpe_over, "RPE 2+ above plan twice in a row"),
        ("hr", hr_up, "HR at your easy reference pace is rising"),
        ("long", long_hard, "Long run cut short or RPE 8+ twice in a row"),
        ("fast", fast_loss, "Losing faster than your band for 2 weeks"),
    ):
        if hit:
            return {"key": key, "reason": reason, "suggest": SUGGEST}
    return None


def project_goal(current: float, goal: float, rate_kg_wk: Optional[float], today: date) -> Optional[str]:
    if rate_kg_wk is None or abs(rate_kg_wk) < 1e-6 or (goal - current) * rate_kg_wk <= 0:
        return None
    return (today + timedelta(days=round((goal - current) / rate_kg_wk * 7))).isoformat()


def race_effect(est_sec: Optional[int], weight_kg: float, kg: float = 1.0) -> Optional[dict[str, Any]]:
    if not est_sec or not weight_kg:
        return None
    body_pct = kg / weight_kg * 100.0
    saved = int(round(est_sec * body_pct * TIME_PCT_PER_BODY_PCT / 100.0))
    return {"kg": kg, "seconds_saved": saved, "rough": True, "note": "Rough estimate: 1% body weight ≈ 1% time"}


# ── DB owner ─────────────────────────────────────────────────────────────────

def settings(session, user_id) -> dict[str, Any]:
    from backend.models import UserPreferences

    p = session.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    bands = resolve_bands(getattr(p, "weight_guard_bands", None))
    return {"enabled": bool(p is None or p.weight_guard_enabled is not False),
            "sleep": bool(getattr(p, "weight_guard_sleep", False)),
            "bands": {k: list(v) for k, v in bands.items()}, "_bands": bands}


def weight_trend(session, user_id, today: date) -> Optional[dict[str, Any]]:
    """7-day average, weekly change (kg and % body weight), 4-week slope, goal and projected date."""
    from backend.models import WeightTarget
    from backend.services import weight_stats as ws_mod

    entries = ws_mod._load_weight_entries(session, user_id, today)
    avgs = weekly_avgs(entries, today, 3)
    if avgs[0] is None:
        return None
    prev = avgs[1]
    change = None if prev is None else avgs[0] - prev
    stats = ws_mod.weight_stats(session, user_id, window_days=28, as_of=today)
    slope = stats.get("rate_kg_wk")
    goal_row = (session.query(WeightTarget).filter(WeightTarget.user_id == user_id, WeightTarget.status == "active").first())
    goal = float(goal_row.target_weight_kg) if goal_row is not None else None
    return {
        "avg_7d_kg": round(avgs[0], 2),
        "prev_avg_7d_kg": None if prev is None else round(prev, 2),
        "change_kg": None if change is None else round(change, 2),
        "change_pct": None if change is None else round(change / prev * 100, 2),
        "slope_kg_wk": None if slope is None else round(float(slope), 2),
        "goal_kg": goal,
        "goal_date_projected": project_goal(avgs[0], goal, slope, today) if goal is not None else None,
        "_avgs": avgs,
    }


def _signals(session, user_id, today: date, sleep_on: bool) -> dict[str, bool]:
    from backend.models import WeeklyCheckIn
    from backend.services import aerobic_efficiency as ae
    from backend.services import session_builder

    ctx = session_builder.load_context(session, user_id, today - timedelta(days=today.weekday()), today, {"inputs": {}})
    fb = session_builder.feedback_rules(ctx.get("history") or [])
    sleep_poor = False
    if sleep_on:
        ci = (session.query(WeeklyCheckIn.bed_bucket).filter(WeeklyCheckIn.user_id == user_id)
              .order_by(WeeklyCheckIn.week_start.desc()).first())
        sleep_poor = bool(ci and ci[0] == SLEEP_BAD_BUCKET)
    res = ae.aerobic_efficiency(session, user_id, today - timedelta(weeks=ae.TILE_WEEKS - 1 + 2), today)
    best: list = []
    for k in ("outdoor", "treadmill"):
        pts = [p["hr_at_reference"] for p in res.get(k, []) if p.get("hr_at_reference") is not None]
        if len(pts) > len(best):
            best = pts
    return {"sleep_poor": sleep_poor, "rpe_over": "rpe" in fb["by_rule"], "hr_up": hr_rising(best),
            "long_hard": "long" in fb["by_rule"]}


def _next_race_effect(session, user_id, today: date, weight_kg: float) -> Optional[dict[str, Any]]:
    from backend.models import Race
    from backend.services.race_finish_estimate import estimate_race_finish

    race = (session.query(Race).filter(Race.user_id == user_id, Race.priority == "A", Race.race_date >= today)
            .order_by(Race.race_date).first())
    if race is None:
        return None
    est = estimate_race_finish(user_id, race, today, db=session)
    eff = race_effect((est or {}).get("est_sec"), weight_kg)
    if eff:
        eff["race_name"] = getattr(race, "name", None)
        eff["race_date"] = race.race_date.isoformat()
    return eff


def current_week_type(session, user_id, today: date) -> str:
    from backend.services.v3_load_plan import weekly_target

    wt = weekly_target(session, user_id, today - timedelta(days=today.weekday()))
    return week_type((wt or {}).get("phase"))


def weight_guard_card(session, user_id, today: date) -> Optional[dict[str, Any]]:
    """Home card payload. None when the feature is off or there are no weigh-ins (card hidden)."""
    cfg = settings(session, user_id)
    if not cfg["enabled"]:
        return None
    tr = weight_trend(session, user_id, today)
    if tr is None:
        return None
    avgs = tr.pop("_avgs")
    wtype = current_week_type(session, user_id, today)
    bands = cfg["_bands"]
    loss_pct = None if tr["change_pct"] is None else -tr["change_pct"]
    status = band_status(wtype, loss_pct, bands)
    warning = None
    if wtype != "maintenance":
        sig = _signals(session, user_id, today, cfg["sleep"])
        warning = pick_warning(fast_loss=fast_two_weeks(avgs, bands[wtype][1]), **sig)
    lo, hi = bands[wtype]
    return {**tr, "enabled": True, "week_type": wtype, "band": {"lo_pct": lo, "hi_pct": hi},
            "status": status, "warning": warning,
            "race_effect": _next_race_effect(session, user_id, today, tr["avg_7d_kg"])}


def maintenance_week(session, user_id, week_start: date) -> bool:
    """Week board label: True on peak / taper / race weeks when the feature is on."""
    from backend.services.v3_load_plan import weekly_target

    if not settings(session, user_id)["enabled"]:
        return False
    wt = weekly_target(session, user_id, week_start)
    return week_type((wt or {}).get("phase")) == "maintenance"
