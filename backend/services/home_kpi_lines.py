"""Home v4 number-card sub lines and bar fills (#2148).

Formatting of values the owners already computed (training_load, week_view, race_hero,
body_log_weight_card). Lives here, not in the browser and not in the assembler.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.services.revamp_home import format_race_time

def signed(n: Optional[float], digits: int = 0) -> Optional[str]:
    """+5 / −3 / 0 with a true minus sign (the board's number format)."""
    if n is None:
        return None
    r = round(float(n), digits)
    body = f"{abs(r):.{digits}f}"
    return f"+{body}" if r > 0 else (f"−{body}" if r < 0 else body)


V4_RACE_BAR_DAYS = 45  # board 16f: the countdown bar fills over the last 45 days


def kpi_lines(k: dict[str, Any]) -> dict[str, Any]:
    """Sub lines and bar fills for the six number cards (#2148); formatting only, from the owners' values."""
    def trend_vals(key):
        return [t["value"] for t in (k.get(key) or {}).get("trend") or [] if t.get("value") is not None]

    out: dict[str, Any] = {}
    fit = trend_vals("fitness")
    out["fitness"] = f"{signed(fit[-1] - fit[0])} in {len(fit) - 1} weeks" if len(fit) > 1 else None
    fat = trend_vals("fatigue")
    out["fatigue"] = ("easing" if fat[-1] < fat[-2] else "building" if fat[-1] > fat[-2] else "steady") if len(fat) > 1 else None
    out["freshness"] = (k.get("freshness") or {}).get("line")
    wk = k.get("week") or {}
    tot = wk.get("totals") or {}
    done, tgt = tot.get("done_tss"), tot.get("target_tss") or tot.get("planned_tss")
    race_planned = wk.get("race_planned_tss")
    parts = [f"{tot['km']:.1f} km"] if tot.get("km") is not None else []
    if race_planned:
        parts.append(f"race {race_planned} apart")
    out["week"] = {
        "sub": " · ".join(parts) or None, "of": tgt,
        "pct": min(100, round(100 * done / tgt)) if done is not None and tgt else 0,
    }
    race = k.get("race")
    if race:
        est = (race.get("estimate") or {})
        bits = [race.get("priority"), f"est {format_race_time(est['est_sec'])}" if est.get("est_sec") else None,
                f"goal {race['goal_label']}" if race.get("goal_label") else None]
        d = race.get("days_to_race")
        out["race"] = {"sub": " · ".join(b for b in bits if b),
                       "pct": max(0, min(100, round(100 * (V4_RACE_BAR_DAYS - d) / V4_RACE_BAR_DAYS))) if d is not None else 0}
    w = k.get("weight") or {}
    rate = w.get("weekly_rate_kg")
    out["weight"] = {"value": w.get("seven_day_avg_kg"),
                     "sub": f"{signed(rate, 1)} kg this week".replace("+0.0", "0.0") if rate is not None else None,
                     "trend": [p for p in (w.get("sparkline_6w") or []) if p.get("value") is not None]}
    return out


