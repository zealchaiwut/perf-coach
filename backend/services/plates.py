"""#2367: plate line for barbell lifts. One owner of the numbers; the phone only shows the strings.

"22.5 kg" on a 20 kg bar is 1.25 kg each side. The bundle ships a kg -> line table so the
phone never works out plates (and works offline).
"""
from __future__ import annotations

import re
from typing import Any, Iterable

BAR_KG = 20.0
PLATE_STEP_KG = 2.5  # smallest jump: 1.25 kg on each side
MAX_KG = 200.0
STEPS = {"kg": PLATE_STEP_KG, "reps": 1, "time_s": 5}

_BARBELL = re.compile(r"\b(barbell|back squat|front squat|deadlift|bench press|overhead press|military press|"
                      r"barbell row|bent[- ]over row|hip thrust)\b", re.I)
_NOT_BARBELL = re.compile(r"\b(dumbbell|dumbbells|kettlebell|machine|cable|single[- ]leg|one[- ]arm|goblet|db)\b", re.I)


def is_barbell(name: str | None) -> bool:
    n = name or ""
    return bool(_BARBELL.search(n)) and not _NOT_BARBELL.search(n)


def _fmt(x: float) -> str:
    return ("%g" % round(x, 3))


def plate_line(kg: float, bar: float = BAR_KG) -> str | None:
    """"20 bar + 1.25 kg each side"; "bar only" at the bar's weight; None below the bar."""
    if kg is None or kg < bar:
        return None
    side = (kg - bar) / 2.0
    if side <= 0:
        return f"{_fmt(bar)} kg bar only"
    return f"{_fmt(bar)} bar + {_fmt(side)} kg each side"


def plate_lines(bar: float = BAR_KG, top: float = MAX_KG, step: float = PLATE_STEP_KG) -> dict[str, str]:
    out: dict[str, str] = {}
    kg = bar
    while kg <= top + 1e-9:
        line = plate_line(kg, bar)
        if line:
            out[_fmt(kg)] = line
        kg += step
    return out


def barbell_names(names: Iterable[str]) -> list[str]:
    return sorted({n for n in names if n and is_barbell(n)})


def gym_extras(names: Iterable[str]) -> dict[str, Any]:
    return {"barbell": barbell_names(names), "plate_lines": plate_lines(), "steps": dict(STEPS), "bar_kg": BAR_KG}
