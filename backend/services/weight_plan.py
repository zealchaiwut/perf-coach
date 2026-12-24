"""Weight plan math: interpolation, gap analysis, milestone generation (issue #420)."""
from __future__ import annotations

import datetime
from datetime import timedelta
from decimal import Decimal
from typing import Optional


def compute_planned_series(plan, as_of_date) -> dict:
    """Build a daily planned-weight series from a weight plan row.

    Pure function — no DB calls, no I/O, no mutation of inputs.

    Parameters
    ----------
    plan : mapping
        Must supply: ``start_date``, ``start_weight``.
        Rate resolution (first match wins):
        1. ``target_rate_kg_per_week`` — explicit weekly change.
        2. ``goal_weight`` + ``goal_date`` — straight line; rate is implied.
    as_of_date : date
        Upper bound of the generated series.

    Returns
    -------
    dict
        ``{"dates": {date: planned_weight, ...}, "debug": {...}}``

        *dates* covers every day from ``start_date`` up to and including
        ``min(as_of_date, goal_date)``.  String or date keys are consistent
        with the date-key type resolved from ``as_of_date``.

        *debug* always contains ``method`` (``"explicit"`` or ``"implied"``),
        ``rate``, ``start_date``, ``start_weight``.

        On any validation failure the function returns
        ``{"dates": {}, "debug": {"reason": "<explanation>"}}`` and never
        raises.

    Worked example
    --------------
    start_weight=90 kg, target_rate_kg_per_week=-0.4::

        After 14 days (2 full weeks):
            planned = 90 + (14 / 7) * (-0.4) = 90 + 2 * (-0.4) = 89.2 kg

    Plain-words summary of the math
    --------------------------------
    Each day's planned weight = start weight + (days elapsed / 7) × weekly rate.
    The weekly rate is either read directly from the plan or derived from the
    slope of the straight line that connects (start_date, start_weight) and
    (goal_date, goal_weight).  Dividing elapsed days by 7 converts the integer
    day count into fractional weeks so the rate stays in kg-per-week units.
    """
    def _err(reason: str) -> dict:
        return {"dates": {}, "debug": {"reason": reason}}

    # ── validate required fields ──────────────────────────────────────────────
    raw_start_date = plan.get("start_date") if hasattr(plan, "get") else getattr(plan, "start_date", None)
    raw_start_weight = plan.get("start_weight") if hasattr(plan, "get") else getattr(plan, "start_weight", None)

    if raw_start_date is None:
        return _err("start_date is required")
    if raw_start_weight is None:
        return _err("start_weight is required")

    try:
        start_date = _as_date(raw_start_date)
    except (ValueError, TypeError):
        return _err(f"start_date is invalid: {raw_start_date!r}")

    try:
        start_weight = float(raw_start_weight)
    except (ValueError, TypeError):
        return _err(f"start_weight is invalid: {raw_start_weight!r}")

    # ── resolve rate ──────────────────────────────────────────────────────────
    def _get(key):
        return plan.get(key) if hasattr(plan, "get") else getattr(plan, key, None)

    raw_rate = _get("target_rate_kg_per_week")
    raw_goal_weight = _get("goal_weight")
    raw_goal_date = _get("goal_date")

    rate: Optional[float] = None
    method: str
    goal_date: Optional[datetime.date] = None

    if raw_rate is not None:
        try:
            rate = float(raw_rate)
        except (ValueError, TypeError):
            return _err(f"target_rate_kg_per_week is invalid: {raw_rate!r}")
        method = "explicit"
        if raw_goal_date is not None:
            try:
                goal_date = _as_date(raw_goal_date)
            except (ValueError, TypeError):
                pass
    elif raw_goal_weight is not None and raw_goal_date is not None:
        try:
            goal_weight = float(raw_goal_weight)
            goal_date = _as_date(raw_goal_date)
        except (ValueError, TypeError) as exc:
            return _err(f"goal_weight or goal_date is invalid: {exc}")
        total_days = (goal_date - start_date).days
        if total_days == 0:
            return _err("goal_date equals start_date; cannot derive rate")
        rate = (goal_weight - start_weight) / total_days * 7
        method = "implied"
    else:
        return _err(
            "cannot determine planned weight: target_rate_kg_per_week is not set "
            "and goal_weight/goal_date are incomplete"
        )

    # ── determine end date ────────────────────────────────────────────────────
    try:
        end_date = _as_date(as_of_date)
    except (ValueError, TypeError):
        return _err(f"as_of_date is invalid: {as_of_date!r}")

    if goal_date is not None and goal_date < end_date:
        end_date = goal_date

    if end_date < start_date:
        return {
            "dates": {},
            "debug": {
                "method": method,
                "rate": rate,
                "start_date": str(start_date),
                "start_weight": start_weight,
            },
        }

    # ── build series ──────────────────────────────────────────────────────────
    dates: dict = {}
    total_days = (end_date - start_date).days
    for i in range(total_days + 1):
        d = start_date + datetime.timedelta(days=i)
        planned = start_weight + (i / 7) * rate
        dates[d] = round(planned, 6)

    return {
        "dates": dates,
        "debug": {
            "method": method,
            "rate": rate,
            "start_date": str(start_date),
            "start_weight": start_weight,
        },
    }


# ── pure plan-line functions (issue #863) ────────────────────────────────────

def compute_plan_line(plan, today: datetime.date) -> list:
    """Generate the original daily plan line from plan.start_date to yesterday.

    Each point is a dict with keys: date (ISO string), weight_kg (float),
    segment (always "original").  The line covers every calendar day from
    plan.start_date up to but not including today.  Weight at each day is
    linearly interpolated between plan.start_weight_kg and plan.goal_weight_kg
    over the full period from plan.start_date to plan.goal_date.
    """
    if getattr(plan, "goal_date", None) is None:
        return []
    start_d = _as_date(plan.start_date)
    goal_d = _as_date(plan.goal_date)
    yesterday = today - datetime.timedelta(days=1)
    end_d = min(yesterday, goal_d)

    points = []
    current = start_d
    while current <= end_d:
        points.append({
            "date": str(current),
            "weight_kg": float(round(_plan_weight_at(plan, current), 4)),
            "segment": "original",
        })
        current += datetime.timedelta(days=1)
    return points


def recompute_plan_from_progress(plan, actual_trend, today: datetime.date) -> tuple:
    """Anchor a new forward plan segment at today's actual trend weight.

    The original segment (plan.start_date to yesterday) is preserved as-is
    from compute_plan_line.  The recomputed segment (today onward) starts at
    actual_trend and advances at the plan rate until plan.goal_date.

    Worked example — user is behind by 1 kg at week four
    ----------------------------------------------------
    Plan: start_weight_kg=90, goal_weight_kg=86, start_date=2026-01-05,
    goal_date=2026-03-30 (12 weeks), target_rate_kg_per_week=0.33.
    today = 2026-02-02 (week 4); plan value at today = 88.67.
    actual_trend = 89.67 (1 kg above plan — behind on a loss plan).

    The forward line restarts from 89.67 on 2026-02-02 and advances at
    minus 0.33 kg per week (loss direction).  It reaches 86 kg on or near
    2026-03-30.  debug.gap_kg is +1.0 (actual minus plan at today).
    debug.rate_source is "plan".

    Math in words
    -------------
    1. Determine rate direction: if goal_weight_kg is less than start_weight_kg
       the plan is a loss plan, so the effective rate is negative; otherwise
       positive.
    2. rate_per_day = effective_rate divided by 7.
    3. For each date from today to goal_date, weight equals actual_trend plus
       rate_per_day multiplied by the number of days elapsed since today.
    4. gap_kg = actual_trend minus the original plan value at today (positive
       means heavier than planned, i.e. behind on a loss plan).

    Parameters
    ----------
    plan
        An object with attributes: start_date, start_weight_kg, goal_weight_kg,
        goal_date (may be None), target_rate_kg_per_week (may be None).
    actual_trend
        Today's actual trend weight in kg (float), or None if unavailable.
    today
        The reference date as datetime.date.

    Returns
    -------
    (points, debug) where:
        points is a list of dicts, each with date, weight_kg, and segment.
        debug is a dict with: actual_trend_used, rate_used_kg_per_week,
        rate_source ("plan" or "derived"), gap_kg, and reason.
    When any required input is missing, returns ([], {"reason": "<description>"}).
    """
    # --- validate required inputs ---
    if actual_trend is None:
        return [], {"reason": "actual_trend is required"}

    if getattr(plan, "goal_date", None) is None:
        return [], {"reason": "plan.goal_date is required"}

    if getattr(plan, "start_date", None) is None:
        return [], {"reason": "plan.start_date is required"}

    if getattr(plan, "start_weight_kg", None) is None:
        return [], {"reason": "plan.start_weight_kg is required"}

    if getattr(plan, "goal_weight_kg", None) is None:
        return [], {"reason": "plan.goal_weight_kg is required"}

    start_d = _as_date(plan.start_date)
    goal_d = _as_date(plan.goal_date)
    start_w = Decimal(str(plan.start_weight_kg))
    goal_w = Decimal(str(plan.goal_weight_kg))

    # --- determine effective rate ---
    raw_rate = getattr(plan, "target_rate_kg_per_week", None)
    if raw_rate is not None:
        rate = Decimal(str(raw_rate))
        rate_source = "plan"
    else:
        total_weeks = Decimal((goal_d - start_d).days) / Decimal(7)
        if total_weeks == 0:
            return [], {"reason": "plan.start_date and plan.goal_date must not be the same"}
        rate = (goal_w - start_w) / total_weeks
        rate_source = "derived"

    # Apply direction: loss plan → rate must be negative; gain plan → positive.
    if goal_w < start_w:
        effective_rate = -abs(rate)
    else:
        effective_rate = abs(rate)

    rate_per_day = effective_rate / Decimal(7)

    # --- original segment (start to yesterday) via compute_plan_line ---
    original_points = compute_plan_line(plan, today)

    # --- gap: actual trend vs plan value at today ---
    plan_today = _plan_weight_at(plan, today)
    gap_kg = float(round(Decimal(str(actual_trend)) - plan_today, 4))

    # --- recomputed forward segment (today to goal_date) ---
    forward_points = []
    actual_dec = Decimal(str(actual_trend))
    current = today
    days_elapsed = 0
    while current <= goal_d:
        w = actual_dec + rate_per_day * days_elapsed
        forward_points.append({
            "date": str(current),
            "weight_kg": float(round(w, 4)),
            "segment": "recomputed",
        })
        current += datetime.timedelta(days=1)
        days_elapsed += 1

    debug = {
        "actual_trend_used": float(actual_trend),
        "rate_used_kg_per_week": float(round(effective_rate, 6)),
        "rate_source": rate_source,
        "gap_kg": gap_kg,
        "reason": "",
    }

    return original_points + forward_points, debug


def _plan_weight_at(plan, on_date: datetime.date) -> Decimal:
    """Linear interpolation of plan weight at a date (clamped at boundaries)."""
    start_d = _as_date(plan.start_date)
    goal_d = _as_date(plan.goal_date)
    start_w = Decimal(str(plan.start_weight_kg))
    goal_w = Decimal(str(plan.goal_weight_kg))

    if on_date <= start_d:
        return start_w
    if on_date >= goal_d:
        return goal_w

    total_days = Decimal((goal_d - start_d).days)
    elapsed = Decimal((on_date - start_d).days)
    t = elapsed / total_days
    return start_w + (goal_w - start_w) * t


def plan_at(target, on_date: datetime.date) -> Decimal:
    """Linear interpolation between start and target weight; clamped at both ends."""
    start_d = _as_date(target.start_date)
    target_d = _as_date(target.target_date)
    start_w = Decimal(str(target.start_weight_kg))
    target_w = Decimal(str(target.target_weight_kg))

    if on_date <= start_d:
        return start_w
    if on_date >= target_d:
        return target_w

    total_days = (target_d - start_d).days
    elapsed = (on_date - start_d).days
    t = Decimal(elapsed) / Decimal(total_days)
    return start_w + (target_w - start_w) * t


def compute_gap(target, session, as_of_date: datetime.date) -> dict:
    """Return gap analysis dict for the given target and date.

    Shape: {plan_today_kg, current_basis_kg, basis, gap_kg, gap_direction}

    ``current_basis_kg`` is resolved by delegating to ``_weight_rollup`` —
    the same "current weight" rule used by the Hermes weight brief
    (``compute_weight_status``) and, via this function, every gap/pace/
    progress consumer in the app. This used to be its own rule (3+ entries
    in the trailing 7 days else the single latest entry within 14 days),
    which could disagree with ``_weight_rollup``'s rule (2+ entries in 7
    days else a wider-window average over up to ``_ROLLUP_LOOKBACK_DAYS``
    days) on identical data. They are now unified on ``_weight_rollup``'s
    rule — the more conservative of the two — see that function's docstring
    for the full contract, including why the label below has three non-null
    values rather than two.

    ``basis`` truthfully reports which branch produced the number:
        'avg_7d'       — the trailing 7-day window itself had >= 2 entries.
        'avg_wide'     — fewer than 2 in 7 days, but >= 2 entries exist
                         somewhere in the wider ``_ROLLUP_LOOKBACK_DAYS``-day
                         lookback; a genuine multi-entry average.
        'single_entry' — exactly one entry exists in the entire lookback;
                         current_basis_kg is that entry's raw value (there
                         is nothing to average against) — this is reported
                         honestly rather than mislabeled 'avg_wide'.
        None           — no entries at all within the lookback (gap_direction
                         is 'no_data' in this case).
    gap_direction: 'behind' | 'ahead' | 'on_plan' | 'no_data'
    """
    from backend.models import WeightEntry  # local import to avoid circular dep

    plan_today = plan_at(target, as_of_date)

    lookback_start = as_of_date - datetime.timedelta(days=_ROLLUP_LOOKBACK_DAYS)
    rows = (
        session.query(WeightEntry)
        .filter(
            WeightEntry.user_id == target.user_id,
            WeightEntry.entry_date >= lookback_start,
            WeightEntry.entry_date <= as_of_date,
        )
        .all()
    )
    weight_rows = [(e.entry_date, float(e.weight_kg)) for e in rows]
    rollup = _weight_rollup(weight_rows, as_of_date)
    current_kg = rollup["current_kg"]
    basis_label = rollup["basis"]

    if current_kg is None:
        return {
            "plan_today_kg": float(round(plan_today, 1)),
            "current_basis_kg": None,
            "basis": None,
            "gap_kg": None,
            "gap_direction": "no_data",
        }

    current_basis = Decimal(str(current_kg))
    gap = current_basis - plan_today
    gap_direction = _gap_direction(gap, target)

    return {
        "plan_today_kg": float(round(plan_today, 1)),
        "current_basis_kg": round(current_kg, 2),
        "basis": basis_label,
        "gap_kg": float(round(gap, 2)),
        "gap_direction": gap_direction,
    }


def generate_milestones(target, as_of_date: datetime.date) -> list:
    """Return milestone list: today + 0-2 intermediate stones + goal.

    Each stone: {date, plan_kg, kind}
    Intermediate stones are at 1/3 and 2/3 of remaining days, rounded to 1st of nearest month.
    Collisions are deduped.
    """
    target_d = _as_date(target.target_date)
    remaining_days = (target_d - as_of_date).days

    today_stone = {
        "date": str(as_of_date),
        "plan_kg": float(round(plan_at(target, as_of_date), 1)),
        "kind": "today",
    }
    goal_stone = {
        "date": str(target_d),
        "plan_kg": float(round(Decimal(str(target.target_weight_kg)), 1)),
        "kind": "goal",
    }

    if remaining_days <= 0:
        return [today_stone, goal_stone]

    # Intermediate stones at 1/3 and 2/3 of remaining days
    d1 = as_of_date + datetime.timedelta(days=remaining_days // 3)
    d2 = as_of_date + datetime.timedelta(days=remaining_days * 2 // 3)

    m1 = _snap_to_month_start(d1)
    m2 = _snap_to_month_start(d2)

    seen_dates = {str(as_of_date), str(target_d)}
    intermediates = []
    for ms in [m1, m2]:
        key = str(ms)
        if key in seen_dates:
            continue
        seen_dates.add(key)
        intermediates.append({
            "date": key,
            "plan_kg": float(round(plan_at(target, ms), 1)),
            "kind": "intermediate",
        })

    return [today_stone] + intermediates + [goal_stone]


# ── private helpers ───────────────────────────────────────────────────────────

def _as_date(d) -> datetime.date:
    if isinstance(d, datetime.date):
        return d
    return datetime.date.fromisoformat(str(d))


def _gap_direction(gap: Decimal, target) -> str:
    """Determine gap direction accounting for target type (loss vs gain)."""
    is_loss = Decimal(str(target.target_weight_kg)) < Decimal(str(target.start_weight_kg))
    if abs(gap) <= Decimal("0.2"):
        return "on_plan"
    if is_loss:
        return "behind" if gap > 0 else "ahead"
    return "ahead" if gap > 0 else "behind"


def project_hit_date(target, session, as_of_date: datetime.date) -> Optional[datetime.date]:
    """Extrapolate 7-day pace to project when goal weight will be reached.

    Returns None if pace is zero, insufficient data (<2 entries in window),
    or pace is moving away from the goal.
    """
    from backend.models import WeightEntry  # local import to avoid circular dep

    window_start = as_of_date - datetime.timedelta(days=6)
    entries = (
        session.query(WeightEntry)
        .filter(
            WeightEntry.user_id == target.user_id,
            WeightEntry.entry_date >= window_start,
            WeightEntry.entry_date <= as_of_date,
        )
        .order_by(WeightEntry.entry_date.asc())
        .all()
    )

    if len(entries) < 2:
        return None

    first_e = entries[0]
    last_e = entries[-1]
    days_span = (last_e.entry_date - first_e.entry_date).days
    if days_span == 0:
        return None

    # Positive = losing weight; negative = gaining
    kg_change_per_week = (
        Decimal(str(first_e.weight_kg)) - Decimal(str(last_e.weight_kg))
    ) / Decimal(days_span) * 7

    target_w = Decimal(str(target.target_weight_kg))
    is_loss = target_w < Decimal(str(target.start_weight_kg))
    current_w = Decimal(str(last_e.weight_kg))

    if is_loss:
        if kg_change_per_week <= 0:
            return None
        kg_to_go = current_w - target_w
        if kg_to_go <= 0:
            return None
        weeks_needed = kg_to_go / kg_change_per_week
    else:
        if kg_change_per_week >= 0:
            return None
        kg_to_go = target_w - current_w
        if kg_to_go <= 0:
            return None
        weeks_needed = kg_to_go / abs(kg_change_per_week)

    days_needed = int(weeks_needed * 7)
    return as_of_date + datetime.timedelta(days=days_needed)


# ── Hermes weight-brief status (issue: Hermes weight block) ─────────────────
#
# The functions below back the worker's GET /api/weight/status read endpoint.
# They are DB-read functions (like compute_gap/project_hit_date above) rather
# than strictly pure — same established pattern in this module — but they
# never mutate anything and never raise for missing data; every branch has an
# explicit null/None fallback so the read endpoint can always return HTTP 200.
#
# Design rule (do not relax): the brief must never surface a single day's
# weight. current_kg is always a rolling average over several days, and
# trend_7d/trend_28d are always window-average deltas, never a point-to-point
# day-over-day delta.

_ROLLUP_LOOKBACK_DAYS: int = 55
"""Wide enough to cover two full trailing 28-day windows (current + prior)."""


def _weight_rollup(rows: list, as_of_date: datetime.date) -> dict:
    """Pure helper: rows is a list of (entry_date, weight_kg) tuples, any order,
    expected to span at least the trailing _ROLLUP_LOOKBACK_DAYS days from
    as_of_date (callers fetch that window from the DB before calling this).

    Returns {"current_kg", "basis", "trend_7d", "trend_28d"}.

    current_kg: average weight_kg over the trailing 7-day window
    [as_of_date-6, as_of_date]. Falls back to the average of every row given
    (i.e. "whatever's available" over the wider lookback) when the 7-day
    window has fewer than 2 entries, and to None when there are no rows at
    all.

    The rule's whole point is that current_kg is never computed by
    PREFERRING the single most recent entry over other available context —
    when >= 2 entries exist anywhere in the lookback, it is always a genuine
    multi-entry average, never just "whichever reading happened last." That
    said, when the ENTIRE lookback truly contains only one reading, there is
    no other data to average against, and current_kg necessarily equals that
    reading's raw value — no rule can average what isn't there. `basis`
    reports this case honestly (see below) rather than mislabeling it as an
    average that didn't happen.

    basis: which branch produced current_kg —
        "avg_7d"       — the trailing 7-day window itself had >= 2 entries.
        "avg_wide"     — fewer than 2 in 7 days, but >= 2 entries exist
                         somewhere in the wider lookback; current_kg is a
                         genuine average across them.
        "single_entry" — exactly one entry exists in the entire lookback
                         (the trailing 7 days included); current_kg is that
                         entry's raw value — there is nothing to average.
        None           — no entries at all (current_kg is also None).
    This is the single source of truth every other "current weight" call
    site in the app (weight_plan.compute_gap, backend/main.py's Home/
    Weight-page summaries) is unified on, so the label a caller surfaces
    always describes what was actually computed — never "avg_*" when only
    one raw reading exists anywhere.

    trend_7d / trend_28d: (average over the current N-day window) minus
    (average over the immediately preceding N-day window), in kg. None
    whenever either window is empty — always a window-to-window delta, never
    a single day-over-day comparison.
    """
    def _window(start_days_ago: int, end_days_ago: int) -> list:
        lo = as_of_date - datetime.timedelta(days=end_days_ago)
        hi = as_of_date - datetime.timedelta(days=start_days_ago)
        return [w for (d, w) in rows if lo <= d <= hi]

    def _avg(vals: list) -> Optional[float]:
        return round(sum(vals) / len(vals), 2) if vals else None

    window_7 = _window(0, 6)
    if len(window_7) >= 2:
        current_kg = _avg(window_7)
        basis = "avg_7d"
    else:
        # Fallback: fewer than 2 readings in the last week — average whatever
        # is available in the wider lookback rather than surfacing one entry
        # ... unless the wider lookback ALSO has only one entry total, in
        # which case there is nothing to average and the label must say so.
        all_vals = [w for (_, w) in rows]
        current_kg = _avg(all_vals)
        if len(all_vals) >= 2:
            basis = "avg_wide"
        elif len(all_vals) == 1:
            basis = "single_entry"
        else:
            basis = None

    prior_7 = _window(7, 13)
    trend_7d = None
    if window_7 and prior_7:
        trend_7d = round(sum(window_7) / len(window_7) - sum(prior_7) / len(prior_7), 2)

    window_28 = _window(0, 27)
    prior_28 = _window(28, 55)
    trend_28d = None
    if window_28 and prior_28:
        trend_28d = round(sum(window_28) / len(window_28) - sum(prior_28) / len(prior_28), 2)

    return {"current_kg": current_kg, "basis": basis, "trend_7d": trend_7d, "trend_28d": trend_28d}


def compute_current_pace_kg_per_week(target, session, as_of_date: datetime.date) -> Optional[float]:
    """Kg/week pace from weigh-ins logged since the target was created.

    Mirrors the pace calc in backend/main.py's _compute_weight_target_active
    (14-day window, filtered to entries created since the target's creation
    time) so the worker read-API reports the same number the webapp's active-
    target view shows. Kept here as its own directly-callable function rather
    than imported from backend.main, which starts daemon threads at import
    time and must never be imported by the worker (see worker_app.py's module
    docstring).

    Positive = losing weight over the window; negative = gaining. None when
    there's fewer than 1 entry in the window, or a single entry logged on the
    same day the target started (zero elapsed days).
    """
    from backend.models import WeightEntry  # local import to avoid circular dep

    cutoff_14 = as_of_date - datetime.timedelta(days=14)
    entries_14 = (
        session.query(WeightEntry)
        .filter(
            WeightEntry.user_id == target.user_id,
            WeightEntry.entry_date >= cutoff_14,
            WeightEntry.created_at >= target.created_at,
        )
        .order_by(WeightEntry.entry_date.asc())
        .all()
    )

    if len(entries_14) >= 2:
        first_e, last_e = entries_14[0], entries_14[-1]
        days_span = (last_e.entry_date - first_e.entry_date).days
        if days_span <= 0:
            return None
        kg_change = float(first_e.weight_kg) - float(last_e.weight_kg)
        return round(kg_change / days_span * 7, 4)

    if len(entries_14) == 1:
        start_date = _as_date(target.start_date)
        days_elapsed = (as_of_date - start_date).days
        if days_elapsed <= 0:
            return None
        kg_change = float(target.start_weight_kg) - float(entries_14[0].weight_kg)
        return round(kg_change / days_elapsed * 7, 4)

    return None


def compute_required_pace_kg_per_week(target, session, as_of_date: datetime.date) -> Optional[float]:
    """Required kg/week pace to reach target.target_date, based on the same
    current-basis (_weight_rollup's rule: 7d avg when >= 2 entries, else a
    wider-lookback average) compute_gap already uses. None once target_date
    has passed (weeks_remaining <= 0).
    """
    target_date = _as_date(target.target_date)
    days_remaining = (target_date - as_of_date).days
    weeks_remaining = days_remaining / 7.0
    if weeks_remaining <= 0:
        return None

    gap_data = compute_gap(target, session, as_of_date)
    current_basis_kg = gap_data.get("current_basis_kg")
    current_weight = current_basis_kg if current_basis_kg is not None else float(target.start_weight_kg)
    kg_to_go = current_weight - float(target.target_weight_kg)
    return round(kg_to_go / weeks_remaining, 4)


def compute_on_track(
    target,
    current_pace_kg_per_week: Optional[float],
    required_pace_kg_per_week: Optional[float],
) -> Optional[bool]:
    """True when current pace is moving toward the target at or ahead of the
    pace required to hit target_date on time. Direction-aware:

    - Loss target (target_weight_kg < start_weight_kg): required/current pace
      are both positive while the goal isn't yet reached; on_track requires
      current_pace_kg_per_week >= required_pace_kg_per_week.
    - Gain target: required/current pace are both negative (per this module's
      "positive = losing" sign convention) while the goal isn't yet reached;
      on_track requires current_pace_kg_per_week <= required_pace_kg_per_week
      (i.e. gaining at least as fast, expressed as a more-negative pace).
    - Either way, once required_pace_kg_per_week implies the goal is already
      met/exceeded (<=0 for a loss target, >=0 for a gain target), returns
      True regardless of current pace.

    Returns None when either pace is unavailable (insufficient weigh-in data
    to judge) — never guesses.
    """
    if current_pace_kg_per_week is None or required_pace_kg_per_week is None:
        return None

    is_loss = float(target.target_weight_kg) < float(target.start_weight_kg)
    if is_loss:
        if required_pace_kg_per_week <= 0:
            return True
        return current_pace_kg_per_week >= required_pace_kg_per_week
    else:
        if required_pace_kg_per_week >= 0:
            return True
        return current_pace_kg_per_week <= required_pace_kg_per_week


def compute_weight_status(session, user_id, as_of_date: datetime.date) -> dict:
    """Assemble the Hermes-brief weight block for a user: 7-day rolling-average
    current weight, 7d/28d trend deltas, active target info, current vs.
    required pace, on-track flag, and a hit-date projection.

    Always returns a fully-keyed dict — never raises for a user with zero
    weigh-ins or no active WeightTarget; every field is simply None in those
    cases (see _weight_rollup's fallback rules for current_kg specifically).

    Returns
    -------
    dict with keys: current_kg, trend_7d, trend_28d, target_kg, target_date
    (ISO string or None), pace_kg_per_week, on_track (bool or None),
    projection_date (ISO string or None).
    """
    from backend.models import WeightEntry, WeightTarget  # local import to avoid circular dep

    rollup_window_start = as_of_date - datetime.timedelta(days=_ROLLUP_LOOKBACK_DAYS)
    rows = (
        session.query(WeightEntry)
        .filter(
            WeightEntry.user_id == user_id,
            WeightEntry.entry_date >= rollup_window_start,
            WeightEntry.entry_date <= as_of_date,
        )
        .all()
    )
    weight_rows = [(r.entry_date, float(r.weight_kg)) for r in rows]
    rollup = _weight_rollup(weight_rows, as_of_date)

    target = (
        session.query(WeightTarget)
        .filter(WeightTarget.user_id == user_id, WeightTarget.status == "active")
        .first()
    )

    if target is None:
        return {
            "current_kg": rollup["current_kg"],
            "trend_7d": rollup["trend_7d"],
            "trend_28d": rollup["trend_28d"],
            "target_kg": None,
            "target_date": None,
            "pace_kg_per_week": None,
            "on_track": None,
            "projection_date": None,
        }

    current_pace = compute_current_pace_kg_per_week(target, session, as_of_date)
    required_pace = compute_required_pace_kg_per_week(target, session, as_of_date)
    on_track = compute_on_track(target, current_pace, required_pace)
    hit_date = project_hit_date(target, session, as_of_date)

    return {
        "current_kg": rollup["current_kg"],
        "trend_7d": rollup["trend_7d"],
        "trend_28d": rollup["trend_28d"],
        "target_kg": float(target.target_weight_kg),
        "target_date": str(_as_date(target.target_date)),
        "pace_kg_per_week": current_pace,
        "on_track": on_track,
        "projection_date": hit_date.isoformat() if hit_date is not None else None,
    }


# ── active-target lookup (issue #1604 — merged replacement for the retired
# weight_plans_repo.get_active_plan) ─────────────────────────────────────────

def get_active_target(session, user_id):
    """Return the user's active WeightTarget row, or None.

    Thin DB helper. Before #1604's schema consolidation, "the active plan"
    (phase, target_rate_kg_per_week) and "the active goal" (start/target
    weight and date) were two different tables (weight_plans, weight_targets)
    with two different repos. They are now one table and one row — this is
    the single lookup every caller that used to reach for
    weight_plans_repo.get_active_plan should use instead.
    """
    from backend.models import WeightTarget  # local import to avoid circular dep

    return (
        session.query(WeightTarget)
        .filter(WeightTarget.user_id == user_id, WeightTarget.status == "active")
        .first()
    )


def _snap_to_month_start(d: datetime.date) -> datetime.date:
    """Round date to nearest 1st-of-month."""
    # First of current month
    first_this = d.replace(day=1)
    # First of next month
    if d.month == 12:
        first_next = datetime.date(d.year + 1, 1, 1)
    else:
        first_next = datetime.date(d.year, d.month + 1, 1)

    days_to_this = abs((d - first_this).days)
    days_to_next = abs((first_next - d).days)

    return first_this if days_to_this <= days_to_next else first_next


# ═══ #2355 Weight plan that follows the season ═══════════════════════════════
# One owner for phases, speed, healthy floor, next step and the one-line message. Hold/Lose comes from
# weight_guard.hold_phase (shared with the guard). No food, calories or grams are stored or computed.

MIN_PHASE_DAYS = 14
SPEEDS = (0.25, 0.4, 0.5)
DEFAULT_SPEED = 0.4
HEALTHY_BMI_FLOOR = 18.5
GUARD_HOLD_DAYS = 4
RISE_EXPLAIN_KG = 0.4
HOLD_SUCCESS_KG = 1.0
_PROTECTED = ("taper", "race_week")  # never absorbed into a neighbour
_CAPPED = ("build", "peak")  # speed never above the upper guard band here


def healthy_min_kg(height_cm) -> Optional[float]:
    if not height_cm:
        return None
    m = float(height_cm) / 100.0
    return round(HEALTHY_BMI_FLOOR * m * m, 1)


def goal_floor_error(height_cm, goal_kg) -> Optional[str]:
    """Plain refusal text when a goal is below a healthy weight for the height; None when fine or height unknown."""
    floor = healthy_min_kg(height_cm)
    if floor is None or goal_kg is None or float(goal_kg) >= floor:
        return None
    return (f"{float(goal_kg):g} kg is below a healthy weight for your height (at least {floor:g} kg). "
            f"Pick a goal of {floor:g} kg or more.")


def resolve_speed(value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return DEFAULT_SPEED
    return v if any(abs(v - s) < 1e-9 for s in SPEEDS) else DEFAULT_SPEED


def segments_from_days(days: list, min_days: int = MIN_PHASE_DAYS) -> list[dict]:
    """days: [(date, phase)] in order. Hold/Lose runs from weight_guard.hold_phase; runs under ``min_days``
    join their neighbour (the previous one, else the next). Taper / race-week runs are never absorbed."""
    from backend.services.weight_guard import hold_phase

    runs: list[dict] = []
    for d, ph in sorted(days, key=lambda x: x[0]):
        kind = "Hold" if hold_phase(ph) else "Lose"
        prot = ph in _PROTECTED
        if runs and runs[-1]["kind"] == kind and (d - runs[-1]["end"]).days == 1:
            runs[-1]["end"] = d
            runs[-1]["protected"] = runs[-1]["protected"] or prot
        else:
            runs.append({"kind": kind, "start": d, "end": d, "protected": prot})

    def _len(r):
        return (r["end"] - r["start"]).days + 1

    changed = True
    while changed and len(runs) > 1:
        changed = False
        for i, r in enumerate(runs):
            if _len(r) >= min_days or r["protected"]:
                continue
            j = i - 1 if i > 0 else i + 1
            n = runs[j]
            n["start"], n["end"] = min(n["start"], r["start"]), max(n["end"], r["end"])
            del runs[i]
            k = 0
            while k < len(runs) - 1:  # merge equal neighbours
                if runs[k]["kind"] == runs[k + 1]["kind"]:
                    runs[k]["end"] = runs[k + 1]["end"]
                    runs[k]["protected"] = runs[k]["protected"] or runs[k + 1]["protected"]
                    del runs[k + 1]
                else:
                    k += 1
            changed = True
            break
    return runs


def project_phases(segments: list, day_phase: dict, start_kg: Optional[float], goal_kg: Optional[float], today,
                   speed: float, build_hi_pct: float, guard_warning: Optional[dict] = None) -> list[dict]:
    """Phases from today on with targets worked out from the speed. The goal date is a result, not an input."""
    out: list[dict] = []
    w = start_kg
    reached = False
    pieces: list[dict] = []
    for s in segments:
        if s["end"] < today:
            continue
        a = max(s["start"], today)
        if guard_warning and s["kind"] == "Lose" and a == today:
            hold_end = min(s["end"], today + timedelta(days=GUARD_HOLD_DAYS - 1))
            pieces.append({"kind": "Hold", "start": a, "end": hold_end, "reason": guard_warning.get("reason") or "Deficit guard",
                           "guard": True})
            if hold_end < s["end"]:
                pieces.append({"kind": "Lose", "start": hold_end + timedelta(days=1), "end": s["end"]})
            continue
        pieces.append({"kind": s["kind"], "start": a, "end": s["end"]})
    for p in pieces:
        row = {"kind": p["kind"], "start": p["start"].isoformat(), "end": p["end"].isoformat(),
               "start_kg": None if w is None else round(w, 1), "target_kg": None if w is None else round(w, 1),
               "speed_kg_wk": None, "speed_capped": False, "reason": p.get("reason")}
        if p["kind"] == "Lose" and w is not None:
            if reached or (goal_kg is not None and w <= goal_kg):
                row.update(kind="Hold", reason="Goal reached", target_kg=round(w, 1))
            else:
                d, capped = p["start"], False
                while d <= p["end"]:
                    ph = day_phase.get(d)
                    rate = speed
                    if ph in _CAPPED:
                        cap = build_hi_pct / 100.0 * w
                        if rate > cap:
                            rate, capped = cap, True
                    w2 = w - rate / 7.0
                    if goal_kg is not None and w2 <= goal_kg:
                        w, reached = goal_kg, True
                        break
                    w = w2
                    d += timedelta(days=1)
                row.update(target_kg=round(w, 1), speed_kg_wk=speed, speed_capped=capped)
        out.append(row)
    return out


def plan_message(*, avg_7d: Optional[float], prev_avg_7d: Optional[float], today_kg: Optional[float],
                 yesterday_kg: Optional[float], kind: Optional[str], target_kg: Optional[float],
                 speed: float, explain: Optional[str] = None) -> Optional[str]:
    """One line. A one-day rise of 0.4 kg+ after a long run, hard day or travel is explained as normal; the
    7-day average decides the state, never one day. On Hold, within 1 kg of the target is the success state."""
    if avg_7d is None:
        return None
    if today_kg is not None and yesterday_kg is not None and today_kg - yesterday_kg >= RISE_EXPLAIN_KG and explain:
        return f"Up {today_kg - yesterday_kg:.1f} kg after {explain} — normal water and fuel, it settles in a few days."
    if kind == "Hold" and target_kg is not None:
        if abs(avg_7d - target_kg) <= HOLD_SUCCESS_KG:
            return f"Holding: your 7-day average is within 1 kg of {target_kg:g} kg. That is the goal right now."
        side = "above" if avg_7d > target_kg else "below"
        return f"7-day average is {abs(avg_7d - target_kg):.1f} kg {side} the {target_kg:g} kg hold. Keep eating enough."
    if kind == "Lose" and prev_avg_7d is not None:
        lost = prev_avg_7d - avg_7d
        if lost >= 0.5 * speed:
            return f"On track: 7-day average down {lost:.1f} kg this week."
        if lost < 0:
            return "7-day average is flat or up this week. One week is noise; the trend decides."
        return f"Slower than plan: 7-day average down {lost:.1f} kg this week."
    return f"7-day average is {avg_7d:.1f} kg."


def _day_phase_map(plan: dict) -> dict:
    out = {}
    for w in plan.get("weeks") or []:
        for d in w.get("days") or []:
            try:
                out[datetime.date.fromisoformat(str(d["date"])[:10])] = d["phase"]
            except (KeyError, ValueError):
                continue
    return out


def weight_plan_payload(session, user_id, today: datetime.date, *, plan: Optional[dict] = None,
                        guard_warning: Optional[dict] = None, with_guard: bool = True) -> Optional[dict]:
    """The weight plan, or None when the user has no active long goal (the plan is optional)."""
    from backend.models import User, UserPreferences, WeightTarget
    from backend.services import weight_guard as wg

    tgt = session.query(WeightTarget).filter(WeightTarget.user_id == user_id, WeightTarget.status == "active").first()
    if tgt is None:
        return None
    user = session.get(User, user_id)
    height = getattr(user, "height_cm", None)
    prefs = session.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    speed = resolve_speed(getattr(prefs, "weight_plan_speed_kg_wk", None))
    saved = getattr(prefs, "weight_plan_speed_kg_wk", None) is not None
    goal = float(tgt.target_weight_kg)
    trend = wg.weight_trend(session, user_id, today)
    avg = None if trend is None else trend["avg_7d_kg"]
    if plan is None:
        from backend.services.v3_load_plan import plan_from_user
        plan = plan_from_user(session, user_id, today=today)
    dmap = _day_phase_map(plan)
    segs = segments_from_days(list(dmap.items()))
    if guard_warning is None and with_guard:
        try:
            card = wg.weight_guard_card(session, user_id, today)
            guard_warning = (card or {}).get("warning")
        except Exception:
            guard_warning = None
    bands = wg.settings(session, user_id)["_bands"]
    phases = project_phases(segs, dmap, avg, goal, today, speed, bands["build"][1], guard_warning)
    has_lose = any(p["kind"] == "Lose" for p in phases)
    needs_height = bool(has_lose and not height)
    cur = next((p for p in phases if p["start"] <= today.isoformat() <= p["end"]), None)
    lose = next((p for p in phases if p["kind"] == "Lose" and p["end"] >= today.isoformat()), None)
    next_step = None
    if lose is not None and avg is not None:
        t = lose["target_kg"]
        next_step = {"target_kg": t, "start": lose["start"], "end": lose["end"],
                     "kg_done": round(max(0.0, float(tgt.start_weight_kg) - avg), 1),
                     "kg_to_go": round(max(0.0, avg - t), 1), "kg_to_goal": round(max(0.0, avg - goal), 1),
                     "race_effect": (wg.weight_guard_card(session, user_id, today) or {}).get("race_effect") if with_guard else None}
    floor = healthy_min_kg(height)
    reach = {}
    for sp in SPEEDS:  # the edit panel shows the date each speed reaches the goal (a result, not an input)
        alt = project_phases(segs, dmap, avg, goal, today, sp, bands["build"][1], guard_warning)
        reach[f"{sp:g}"] = goal_reach_date({"long_goal_kg": goal, "phases": alt})
    reach_labels = {k: (None if v is None else _fmt_long(v)) for k, v in reach.items()}
    return {"target_id": str(tgt.id), "reach_by_speed": reach, "reach_labels": reach_labels, "long_goal_kg": goal, "working_goal_kg": None if lose is None else lose["target_kg"],
            "speed_kg_wk": speed, "speeds": list(SPEEDS), "saved": saved, "phases": phases,
            "current_kind": None if cur is None else cur["kind"], "next_step": next_step,
            "needs_height": needs_height, "healthy_min_kg": floor,
            "refused": goal_floor_error(height, goal), "guard_warning": guard_warning}


# ── #2356 card view: the one owner of what the Home check-in card shows (no maths in JS) ──────────────────────
CHART_DAYS = 14
CHART_W, CHART_H = 560, 74
MIN_CHART_WEIGHTS = 3


def _fmt_day(iso: str) -> str:
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b')}"


def _fmt_long(iso: str) -> str:
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b %Y')}"


def goal_reach_date(plan: Optional[dict]) -> Optional[str]:
    """First day of the plan on which the long goal is reached (the end of the Lose phase that gets there)."""
    if not plan:
        return None
    goal = plan.get("long_goal_kg")
    for p in plan.get("phases") or []:
        if p["kind"] == "Lose" and goal is not None and p["target_kg"] is not None and p["target_kg"] <= goal + 0.05:
            return p["end"]
    return None


def card_view(plan: Optional[dict], wrows: list, today: datetime.date, avg_fn) -> dict:
    """Everything the card draws: title, phase bar with today's marker, the 14-day chart in pixel coordinates.
    ``avg_fn(rows, day)`` is body_log.seven_day_avg. Returns chart=None-like ``few`` state when < 3 weights."""
    start = today - datetime.timedelta(days=CHART_DAYS - 1)
    byd = {d: float(w) for d, w in wrows if start <= d <= today}
    few = len(byd) < MIN_CHART_WEIGHTS
    out: dict = {"few_weights": few, "weights_in_14": len(byd), "title": None, "subtitle": None, "phases": [],
                 "marker_pct": None, "chart": None, "goal_reach_date": None, "goal_reach_label": None}
    if plan:
        phases = plan.get("phases") or []
        total = sum((datetime.date.fromisoformat(p["end"]) - datetime.date.fromisoformat(p["start"])).days + 1 for p in phases) or 1
        run = 0
        cur_iso = today.isoformat()
        for p in phases:
            n = (datetime.date.fromisoformat(p["end"]) - datetime.date.fromisoformat(p["start"])).days + 1
            row = {"kind": p["kind"], "label": p["kind"], "until": "to " + _fmt_day(p["end"]), "days": n,
                   "reason": p.get("reason"), "start": p["start"], "end": p["end"],
                   "start_kg": p.get("start_kg"), "target_kg": p.get("target_kg"),
                   "now": p["start"] <= cur_iso <= p["end"]}
            if row["now"]:
                span = max(n, 1)
                done = (today - datetime.date.fromisoformat(p["start"])).days
                out["marker_pct"] = round(100.0 * (run + done) / total, 1)
                row["marker_in_pct"] = round(100.0 * done / span, 1)
            run += n
            out["phases"].append(row)
        cur = next((r for r in out["phases"] if r["now"]), None)
        nxt = plan.get("next_step")
        if cur and cur["kind"] == "Hold":
            tgt = cur["target_kg"]
            out["title"] = f"Hold at about {tgt:g} kg" if tgt is not None else "Hold"
            after = next((r for r in out["phases"] if r["start"] > cur["end"]), None)
            out["subtitle"] = (f"Until {_fmt_day(cur['end'])}, then " + ("lose slowly" if after and after["kind"] == "Lose" else "hold")
                               ) if after else f"Until {_fmt_day(cur['end'])}"
            if cur.get("reason"):
                out["subtitle"] = cur["reason"] + ". " + out["subtitle"]
        elif nxt:
            out["title"] = f"Next step: {nxt['target_kg']:g} kg by {_fmt_day(nxt['end'])}"
            out["subtitle"] = f"{nxt['kg_done']:g} of {nxt['kg_done'] + nxt['kg_to_go']:g} kg done · {nxt['kg_to_go']:g} kg to go"
        r = goal_reach_date(plan)
        out["goal_reach_date"] = r
        out["goal_reach_label"] = _fmt_day(r) if r else None
    if byd:
        vals = list(byd.values())
        avgs = {}
        for i in range(CHART_DAYS):
            d = start + datetime.timedelta(days=i)
            a = None if few else avg_fn(wrows, d)  # a line needs enough days; dots alone are honest
            if a is not None:
                avgs[d] = a
        band = {}
        cur = None if few else next((p for p in (plan or {}).get("phases") or [] if p["start"] <= today.isoformat() <= p["end"]), None)
        if cur and cur.get("target_kg") is not None:
            lo_c = cur.get("start_kg") if cur["kind"] == "Lose" else cur["target_kg"]
            for i in range(CHART_DAYS):
                d = start + datetime.timedelta(days=i)
                if cur["kind"] == "Lose":
                    a0, a1 = datetime.date.fromisoformat(cur["start"]), datetime.date.fromisoformat(cur["end"])
                    t = min(1.0, max(0.0, (d - a0).days / max((a1 - a0).days, 1)))
                    c = lo_c + (cur["target_kg"] - lo_c) * t
                    band[d] = (c - 0.5, c + 0.5)
                else:
                    band[d] = (cur["target_kg"] - HOLD_SUCCESS_KG, cur["target_kg"] + HOLD_SUCCESS_KG)
        pool = vals + [x for a in avgs.values() for x in (a,)] + [x for b in band.values() for x in b]
        lo, hi = min(pool), max(pool)
        lo, hi = float(int(lo)) , float(int(hi) + 1)
        if hi - lo < 2:
            hi = lo + 2
        def X(i): return round(CHART_W * i / (CHART_DAYS - 1), 1)
        def Y(v): return round(8 + (CHART_H - 16) * (1 - (v - lo) / (hi - lo)), 1)
        days = [start + datetime.timedelta(days=i) for i in range(CHART_DAYS)]
        out["chart"] = {
            "width": CHART_W, "height": CHART_H + 18,
            "grid": [{"y": Y(v), "label": f"{v:g}"} for v in (lo, (lo + hi) / 2, hi)],
            "dots": [{"x": X(i), "y": Y(byd[d]), "kg": round(byd[d], 1), "date": d.isoformat()} for i, d in enumerate(days) if d in byd],
            "line": [[X(i), Y(avgs[d])] for i, d in enumerate(days) if d in avgs],
            "band": [[X(i), Y(band[d][1]), Y(band[d][0])] for i, d in enumerate(days) if d in band],
            "last": None,
        }
        if out["chart"]["line"]:
            out["chart"]["last"] = out["chart"]["line"][-1]
    return out
