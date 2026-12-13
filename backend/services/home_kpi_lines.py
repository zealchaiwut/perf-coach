"""Home v4 number-card sub lines and bar fills (#2148).

Formatting of values the owners already computed (training_load, week_view, race_hero,
body_log_weight_card). Lives here, not in the browser and not in the assembler.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.services.revamp_home import format_race_time, _MONTHS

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




# ---------------------------------------------------------------------------
# This week strip (#2151): board 16f/16g. Formatting of the Week board's own items; no new maths.
_QUALITY = frozenset({"interval", "tempo"})
_PLYO_STRENGTH = frozenset({"strength", "plyo", "mobility", "support"})
WEEK_STRIP_KEY = [("easy", "easy"), ("quality", "quality"), ("strength", "strength"), ("race", "race")]


def strip_color_key(item: dict[str, Any]) -> str:
    """Colour key of a session row: race / quality / strength / easy (the board's four dots)."""
    kind = (item.get("kind") or "").lower()
    if kind == "race":
        return "race"
    if kind in _PLYO_STRENGTH:
        return "strength"
    if (item.get("run_subtype") or "").lower() in _QUALITY:
        return "quality"
    return "easy"


def week_strip_payload(board: dict[str, Any], today: Any) -> dict[str, Any]:
    from datetime import date as _date

    days = board.get("days") or []
    if not days:
        return {"sessions": [], "days": []}
    tot, view = board.get("totals") or {}, board.get("view") or {}
    first, last = _date.fromisoformat(days[0]["date"]), _date.fromisoformat(days[-1]["date"])
    rng = f"{first.day} – {last.day} {_MONTHS[last.month - 1]}" if first.month == last.month else \
        f"{first.day} {_MONTHS[first.month - 1]} – {last.day} {_MONTHS[last.month - 1]}"
    target = tot.get("target_tss") or tot.get("planned_tss")
    done = tot.get("done_tss")
    apart = view.get("race_planned_tss")
    out_days = []
    for d in days:
        dd = _date.fromisoformat(d["date"])
        sessions = []
        for it in d.get("items") or []:
            tss = it.get("estimated_tss") if it.get("tss") is None else it.get("tss")
            sessions.append({
                "id": it.get("id"), "date": d["date"], "kind": it.get("kind"), "name": it.get("name"), "tss": tss,
                "state": it.get("status"), "color": strip_color_key(it), "workout_id": it.get("workout_id"),
                "planned_id": it.get("planned_id"), "race_id": it.get("race_id"),
                "label": (it.get("name") or "Session") + (f" · {it['priority']}" if it.get("kind") == "race" and it.get("priority") else ""),
            })
        out_days.append({"date": d["date"], "dow": dd.strftime("%a"), "day": dd.day, "today": dd == today,
                         "future_empty": dd > today, "sessions": sessions})
    return {
        "week_start": board.get("week_start"), "range_label": rng,
        "done_tss": done, "target_tss": target, "km": tot.get("km"), "race_apart": apart or None,
        "pct": min(100, round(100 * done / target)) if done is not None and target else 0,
        "days": out_days, "key": [{"id": k, "label": l} for k, l in WEEK_STRIP_KEY],
        "sessions": [s for d in out_days for s in d["sessions"]],
    }


# ---------------------------------------------------------------------------
# Daily check-in card (#2152): board 16f Home E. Formatting of the owners' values; no new maths.
CHECKIN_TREND_DAYS = 14


def checkin_card_payload(daily: dict[str, Any], weight_rows: Any, weekly: dict[str, Any], today) -> dict[str, Any]:
    """Card fields from body_log_day_payload + the weight rows + the weekly check-in meta."""
    from datetime import timedelta

    start = today - timedelta(days=CHECKIN_TREND_DAYS - 1)
    by_day: dict[Any, float] = {}
    for d, w in sorted(weight_rows or []):
        if start <= d <= today:
            by_day[d] = float(w)
    rate = ((daily or {}).get("stats") or {}).get("weekly_rate_kg")
    steps = (daily or {}).get("steps")
    return {
        "trend14": [{"date": d.isoformat(), "value": v} for d, v in sorted(by_day.items())],
        "weekly_change": f"{signed(rate, 1)} kg" if rate is not None else None,
        "steps_label": f"{int(steps):,}" if steps is not None else None,
        "steps_source": (daily or {}).get("steps_source"),
        "weekly_due": bool((weekly or {}).get("available")) and not (weekly or {}).get("completed"),
        "weekly_href": "/v2/performance/check-in",
        "weekly_endpoint": "/api/weekly-check-in",
    }
