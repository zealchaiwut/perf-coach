"""Home v4 number-card sub lines and bar fills (#2148).

Formatting of values the owners already computed (training_load, week_view, race_hero,
body_log_weight_card). Lives here, not in the browser and not in the assembler.
"""
from __future__ import annotations

from datetime import date as _date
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
    from backend.services.weight_numbers import avg_7d_number
    n7 = avg_7d_number(w.get("seven_day_avg_kg"))
    out["weight"] = {"value": n7["display"], "label": n7["label"],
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


def week_strip_payload(board: dict[str, Any], today: Any, week_target: Any = None) -> dict[str, Any]:
    from datetime import date as _date

    days = board.get("days") or []
    if not days:
        return {"sessions": [], "days": []}
    view = board.get("view") or {}
    tot = board.get("totals") or view.get("totals") or {}
    first, last = _date.fromisoformat(days[0]["date"]), _date.fromisoformat(days[-1]["date"])
    rng = f"{first.day} – {last.day} {_MONTHS[last.month - 1]}" if first.month == last.month else \
        f"{first.day} {_MONTHS[first.month - 1]} – {last.day} {_MONTHS[last.month - 1]}"
    target = week_target if week_target is not None else (tot.get("target_tss") or tot.get("planned_tss"))
    done = tot.get("done_tss")
    done = 0 if done is None else done
    apart = view.get("race_planned_tss")
    out_days = []
    drafts_by_day: dict[str, list] = {}
    for dr in board.get("drafts") or []:  # drafts live beside the day cards (week_payload), not inside them
        drafts_by_day.setdefault(str(dr.get("date") or dr.get("planned_date")), []).append(dr)
    for d in days:
        dd = _date.fromisoformat(d["date"])
        sessions = []
        from backend.services.revamp_home import _v4_start, sort_day_items
        have = {str(it.get("id")) for it in d.get("items") or []}
        items = sort_day_items([{**it, **_v4_start(it)} for it in (d.get("items") or []) +
                                [x for x in drafts_by_day.get(d["date"], []) if str(x.get("id")) not in have]])
        for it in items:
            tss = it.get("estimated_tss") if it.get("tss") is None else it.get("tss")
            sessions.append({
                "id": it.get("id"), "date": d["date"], "kind": it.get("kind"), "name": it.get("name"), "tss": tss,
                "state": it.get("status"), "draft": it.get("status") == "draft", "color": strip_color_key(it), "workout_id": it.get("workout_id"),
                "planned_id": it.get("planned_id"), "race_id": it.get("race_id"),
                "subtitle": it.get("subtitle"), "result_label": it.get("result_label"),
                "start_label": it.get("start_label"), "is_night": it.get("is_night"),
                "label": (it.get("name") or "Session") + (f" · {it['priority']}" if it.get("kind") == "race" and it.get("priority") else ""),
            })
        out_days.append({"date": d["date"], "dow": dd.strftime("%a"), "day": dd.day, "today": dd == today,
                         "recovery": d.get("recovery"), "future_empty": dd > today, "sessions": sessions})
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


# ---------------------------------------------------------------------------
# Lower cards (#2153, K-6): board 16f Home E bottom two rows. Formatting of the owners' values; no new maths
# beyond scaling a value onto a bar (a percentage of a stated range).
RADAR_SHORT = {"endurance": "End", "speed": "Spd", "economy": "Eco", "strength": "Str", "mobility": "Mob",
               "power_to_weight": "P/W", "durability": "Dur"}
LB_MIN, LB_MAX = 0.5, 1.8  # board gauge range


def _pct(v: float, lo: float, hi: float) -> float:
    return round(max(0.0, min(100.0, 100.0 * (v - lo) / (hi - lo))), 1)


def signal_card(radar: dict, focus: dict, session_rows: list, past: dict) -> dict:
    from backend.services.score_format import display_score

    axes, no_data = [], []
    for a in (radar or {}).get("axes") or []:
        name = a.get("axis")
        never = bool(a.get("never_measured")) or a.get("score_display") is None
        last = display_score(past.get(name)) if past.get(name) is not None else None
        axes.append({"axis": name, "label": RADAR_SHORT.get(name, a.get("label")), "full": a.get("label"),
                     "now": None if never else a.get("score_display"), "last": last,
                     "focus": bool(a.get("focus")) or (focus or {}).get("axis") == name and not never, "moved": None})
        if never:
            no_data.append(RADAR_SHORT.get(name, a.get("label")))
    by = {a["axis"]: a for a in axes}
    for r in session_rows or []:
        d = r.get("delta")
        if r.get("status") in ("raised", "lowered") and d is not None and r.get("axis") in by and signed(d, 0) not in ("0", "−0"):
            by[r["axis"]]["moved"] = signed(d, 0)
    f = focus or {}
    fa = by.get(f.get("axis"))
    return {"axes": axes, "no_data": no_data,
            "focus": {"label": fa["full"], "score": fa["now"], "advice": f.get("advice")} if fa and f.get("advice") is not None else
                     ({"label": fa["full"], "score": fa["now"], "advice": None} if fa else None),
            "moved": [{"label": a["label"], "delta": a["moved"]} for a in axes if a["moved"]]}


def load_card(lb: dict, trend: list, mix: dict, race_name: Optional[str], ready: Optional[dict] = None) -> dict:
    ratio = (lb or {}).get("ratio")
    dbg = (lb or {}).get("debug") or {}
    lo, up, hi = dbg.get("lower_bound"), dbg.get("upper_bound"), dbg.get("high_bound")
    seg = None
    if lo is not None and up is not None:
        a, b = _pct(lo, LB_MIN, LB_MAX), _pct(up, LB_MIN, LB_MAX)
        seg = {"low": a, "safe_to": b}
    easy, quality = (mix or {}).get("easy", 0), (mix or {}).get("quality", 0)
    advice = None
    if quality and easy < 2 * quality:
        advice = "Aim about 2 easy per quality run" + (f" — add one easy before {race_name}." if race_name else ".")
    return {"ratio_label": f"{ratio:.2f}" if ratio is not None else None, "band": (lb or {}).get("band"),
            "marker_pct": _pct(ratio, LB_MIN, LB_MAX) if ratio is not None else None, "seg": seg,
            "scale": [f"{LB_MIN}", f"{lo} · safe · {up}" if lo is not None and up is not None else "", f"{LB_MAX}"],
            "trend": [t["ratio"] for t in trend or [] if t.get("ratio") is not None],
            "guidance": (lb or {}).get("guidance"),
            "runs_label": f"{easy} easy · {quality} quality" if (mix or {}).get("by_subtype") is not None else None,
            "advice": advice,
            # BB-6: inside a race's readiness window this replaces the 8-week line and the 14-day text.
            "ready": ready}


def _week_label(iso: str) -> str:
    d = _date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%b')}"


def _month_marks(starts: list) -> list:
    """Month name only under the first week of each month."""
    out, seen = [], set()
    for s in starts:
        m = s[:7]
        out.append(None if m in seen else _date.fromisoformat(s).strftime("%b"))
        seen.add(m)
    return out


def trend_card(weekly_load: dict, ladder: dict, week_totals: dict) -> dict:
    """Both charts share the same 8 week slots (same starts, same order)."""
    weeks = ((weekly_load or {}).get("weeks") or [])[-8:]
    avg = (weekly_load or {}).get("block_average") or {}
    l8 = (ladder or {}).get("last8") or {}
    lslots = {s["week_start"]: s for s in (l8.get("slots") or [])}
    starts = [w["week_start"] for w in weeks] or list((lslots or {}).keys())
    by_ws = {w["week_start"]: w for w in weeks}
    months = _month_marks(starts)
    mx = max([w.get("tss_total") or 0 for w in weeks] + [1])
    lmx = max([s.get("actual_seconds") or 0 for s in lslots.values()] + [1])
    bars, lad = [], []
    for i, ws in enumerate(starts):
        w = by_ws.get(ws)
        cur = bool(w and w.get("is_current_week"))
        common = {"week_start": ws, "day": str(int(ws[8:10])), "month": months[i], "cur": cur}
        if w is not None:
            v = w.get("tss_total") or 0
            km = w.get("distance_km")
            empty = not v and not cur
            t = f"week of {_week_label(ws)}, {round(v)} TSS" + (f", {km:.1f} km" if km is not None else "")
            bars.append({**common, "pct": round(100.0 * v / mx), "empty": empty, "title": t})
        else:
            bars.append({**common, "pct": 0, "empty": True, "title": f"week of {_week_label(ws)}, no data"})
        s = lslots.get(ws)
        secs = s.get("actual_seconds") if s else None
        if secs is not None:
            km = s.get("distance_km")
            t = f"week of {_week_label(ws)}, long run " + (f"{km:.1f} km" if km is not None else s.get("actual_label") or "")
            if s.get("run_date"):
                t += f" on {_week_label(s['run_date'])}"
        else:
            t = f"week of {_week_label(ws)}, no long run"
        lad.append({**common, "pct": round(100.0 * (secs or 0) / lmx), "race": bool(s and s.get("race_role")),
                    "empty": secs is None and not cur, "title": t})
    tot = week_totals or {}
    foot = None
    if tot.get("done_tss") is not None:
        foot = f"This week so far {round(tot['done_tss'])} TSS" + (f" · {tot['km']:.1f} km." if tot.get("km") is not None else ".")
    tss_avg = avg.get("tss_total")
    lavg = l8.get("avg_seconds")
    return {"bars": bars, "avg_label": f"avg {round(avg.get('tss_total') or 0)} · km avg {round(avg.get('distance_km') or 0)}" if weeks else None,
            "avg_tss": tss_avg if weeks and tss_avg else None,
            "avg_tss_pct": round(100.0 * tss_avg / mx) if weeks and tss_avg else None,
            "ladder": lad, "avg_ladder_label": f"avg {l8['avg_label']}" if l8.get("avg_label") else None,
            "avg_ladder_pct": round(100.0 * lavg / lmx) if lavg else None, "foot": foot}


def anchors_card(view: dict, today) -> dict:
    anchors = (view or {}).get("anchors") or []
    if not anchors:
        return {"first": None, "others": []}
    f = anchors[0]
    ch = (view or {}).get("change_kg")
    return {"first": {"label": f.get("label"), "value": f.get("best_e1rm_kg"),
                      "change": (("↑" if ch > 0 else "↓") + f"{abs(round(ch))}") if ch is not None and round(ch) != 0 else None,
                      "up": bool(ch and ch > 0),
                      "trend": [h["best_e1rm_kg"] for h in (view or {}).get("history") or [] if h.get("best_e1rm_kg") is not None]},
            "others": [{"label": a.get("label"), "value": a.get("best_e1rm_kg")} for a in anchors[1:4]]}


def results_card(rows: list, next_race: Optional[dict]) -> dict:
    out = []
    for r in (rows or [])[:3]:
        km = r.get("distance_label")
        out.append({"race_id": r.get("id") or r.get("race_id"), "workout_id": r.get("workout_id"), "name": r.get("name"), "meta": f"{r.get('race_date_label', '')}" + (f" · {km} km" if km else ""),
                    "time": format_race_time(r.get("chip_time_sec")) if r.get("chip_time_sec") else "–"})
    nxt = []
    for s in ((next_race or {}).get("season_line") or []):
        d = s.get("days_to_race")
        if d is None or d < 0 or len(nxt) >= 2:
            continue
        nxt.append(f"{s['name']} " + ("today" if d == 0 else "tomorrow" if d == 1 else str(s.get("date_label"))))
    return {"rows": out, "next": " · ".join(nxt) or None}
