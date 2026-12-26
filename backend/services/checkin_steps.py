"""Weekly check-in as three steps, one open at a time (#2391, board 26e).

The backend owns every word and number the page prints: the tiles, which ones need a look,
the one-sentence summary, the one-line result of a closed step, and the score explanations.
The page only renders this and remembers which step is open (`weekly_check_ins.open_step`).
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

from backend.services.score_format import display_tss

STEP_COUNT = 3
STEPS = (
    {"n": 1, "name": "Look back", "hint": "the week in numbers", "next": "Next: three scores"},
    {"n": 2, "name": "Three scores", "hint": "feet, sleep, motivation", "next": "Next: next week"},
    {"n": 3, "name": "Next week", "hint": "draft it, or discuss it", "next": None},
)

SCORES = (
    {"key": "feet", "title": "Feet", "hint": "0 fine · 3 pain or numbness",
     "options": [{"value": str(i), "label": str(i)} for i in range(4)]},
    {"key": "bed_bucket", "title": "Sleep", "hint": "How many nights were you in bed before 12:30?",
     "options": [{"value": "0-2", "label": "0–2"}, {"value": "3-4", "label": "3–4"}, {"value": "5-7", "label": "5–7"}]},
    {"key": "motivation", "title": "Motivation", "hint": "How training felt this week",
     "options": [{"value": "low", "label": "Low"}, {"value": "ok", "label": "OK"}, {"value": "high", "label": "High"}]},
)
_MOTIVATION_LABEL = {"low": "Low", "ok": "OK", "high": "High"}


def clean_open_step(value: Any) -> int:
    """1..3, or ValueError. Used when the page saves the step the athlete is on."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError("open_step must be 1, 2 or 3") from None
    if not 1 <= n <= STEP_COUNT:
        raise ValueError("open_step must be 1, 2 or 3")
    return n


def _ok(field: Any) -> bool:
    return isinstance(field, dict) and field.get("status") == "ok" and field.get("value") is not None


def _num(field: Any) -> Optional[float]:
    return float(field["value"]) if _ok(field) else None


def _tile(key: str, label: str, value: Optional[str], unit: str = "", sub: str = "", flag: bool = False) -> dict[str, Any]:
    return {"key": key, "label": label, "value": value, "unit": unit, "sub": sub, "flag": bool(flag)}


def build_tiles(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """Six tiles. `flag` marks only the ones that need a look; a missing number is never flagged."""
    done, planned = _num(snap.get("sessions_done")), _num(snap.get("sessions_planned"))
    tss = snap.get("week_tss")
    tss_text = display_tss(tss["value"]) if _ok(tss) else None
    foot, runs = _num(snap.get("foot_blocks_done")), _num(snap.get("runs_in_week"))
    fuel, fuel_due = _num(snap.get("fuel_rehearsals_done")), _num(snap.get("fuel_rehearsals_due"))
    target = snap.get("longest_run_target_seconds") or {}
    longest = snap.get("longest_run_seconds") or {}
    weight = snap.get("avg_7d_kg") or {}
    foot_target = int(runs) if runs else None
    return [
        _tile("sessions", "Sessions", f"{int(done)}" if done is not None else None, "done" if done is not None else "",
              f"{int(planned)} planned" if planned is not None else "",
              flag=done is not None and planned is not None and done < planned),
        _tile("load", "Load", tss_text.split(" ")[0] if tss_text else None, "TSS" if tss_text else ""),
        _tile("longest_run", "Longest run", longest.get("display") if _ok(longest) else None, "",
              f"plan {target['display']}" if _ok(target) and target.get("display") else ""),
        _tile("weight", "Weight", (weight.get("display") or "").replace(" kg", "") or None if _ok(weight) else None,
              "kg" if _ok(weight) else "", "7-day average" if _ok(weight) else ""),
        _tile("foot_work", "Foot work", f"{int(foot)}" if foot is not None else None,
              f"of {foot_target}" if foot is not None and foot_target else "",
              "none done" if foot == 0 and foot_target else "",
              flag=foot == 0 and bool(foot_target)),
        _tile("fuel", "Fuel practice", f"{int(fuel)}" if fuel is not None else None,
              f"of {int(fuel_due)}" if fuel is not None and fuel_due else "",
              "none done" if fuel == 0 and fuel_due else "",
              flag=fuel is not None and bool(fuel_due) and fuel < fuel_due),
    ]


def _list(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def build_summary(snap: dict[str, Any], tiles: list[dict[str, Any]]) -> str:
    """One sentence: the week in a line, then what needs a look. Never an invented number."""
    flagged = [t["label"].lower() for t in tiles if t["flag"]]
    tss = snap.get("week_tss")
    races = [r.get("name") for r in (snap.get("races") or []) if r.get("name")]
    if _ok(tss):
        head = f"A race week: {display_tss(tss['value'])}, with {_list(races)}." if races else f"{display_tss(tss['value'])} this week."
    else:
        head = "No load recorded for this week."
    if not flagged:
        return head + " Nothing needs a look."
    verb = "needs" if len(flagged) == 1 else "need"
    return f"{head} {_list(flagged).capitalize()} {verb} a look."


def week_label(snap: dict[str, Any]) -> str:
    """'Week 14 – 20 Dec · about 5 minutes'."""
    try:
        s, e = date.fromisoformat(snap["week_start"]), date.fromisoformat(snap["week_end"])
    except (KeyError, TypeError, ValueError):
        return "About 5 minutes"
    return f"Week {s.day} – {e.day} {e.strftime('%b')} · about 5 minutes"


def scores_line(self_report: dict[str, Any]) -> str:
    feet, bed, mot = self_report.get("feet"), self_report.get("bed_bucket"), self_report.get("motivation")
    bits = []
    if feet is not None:
        bits.append(f"feet {feet}")
    if bed:
        bits.append("sleep " + str(bed).replace("-", "–"))
    if mot:
        bits.append(f"motivation {_MOTIVATION_LABEL.get(mot, mot)}")
    return " · ".join(bits) if bits else "no scores yet"


def build_steps(snap: dict[str, Any], carried: list[dict[str, Any]], self_report: dict[str, Any],
                open_step: Optional[int], completed: bool, next_week: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    tiles = build_tiles(snap)
    flagged = sum(1 for t in tiles if t["flag"])
    tss = snap.get("week_tss")
    look = f"{display_tss(tss['value'])} · " if _ok(tss) else ""
    look += f"{flagged} thing{'s' if flagged != 1 else ''} to look at" if flagged else "nothing to look at"
    cur = open_step if open_step in (1, 2, 3) else 1
    nw = next_week or {}
    rng = range_label(nw.get("week_start"), nw.get("week_end"))
    third = f"Drafted {rng}" if nw.get("drafted") and rng else ""
    return {
        "week_label": week_label(snap),
        "open": cur,
        "completed": bool(completed),
        "tiles": tiles,
        "summary": build_summary(snap, tiles),
        "attention": flagged,
        "scores": [dict(s) for s in SCORES],
        "lines": {"1": look, "2": scores_line(self_report), "3": third},
        "steps": [dict(s) for s in STEPS],
    }


def range_label(start_iso: Optional[str], end_iso: Optional[str]) -> str:
    """'21–27 Dec' (same month) or '28 Dec – 3 Jan'."""
    try:
        s, e = date.fromisoformat(str(start_iso)), date.fromisoformat(str(end_iso))
    except ValueError:
        return ""
    if (s.year, s.month) == (e.year, e.month):
        return f"{s.day}–{e.day} {e.strftime('%b')}"
    return f"{s.day} {s.strftime('%b')} – {e.day} {e.strftime('%b')}"
