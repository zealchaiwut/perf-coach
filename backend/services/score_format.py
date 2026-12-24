"""Integer display for 0–100 scores.

Half rounds up (52.5 → 53). Python's ``round`` uses banker's rounding
(52.5 → 52), which made the radar, focus header and why list disagree
when JS used ``Math.round``.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Union

Number = Union[int, float, str, Decimal]


def display_score(x: Optional[Number]) -> Optional[int]:
    if x is None:
        return None
    return int(Decimal(str(x)).quantize(Decimal("0"), rounding=ROUND_HALF_UP))


def display_tss(x: Optional[Number]) -> Optional[str]:
    """Whole-number TSS with its unit: 29.0 -> '29 TSS' (#2222)."""
    n = display_score(x)
    return None if n is None else f"{n} TSS"


def format_duration_min(seconds: Optional[Number]) -> Optional[str]:
    """Whole minutes with unit: 2100 -> '35 min'; 5400 -> '90 min' (#2222)."""
    if seconds is None or float(seconds) <= 0:
        return None
    return f"{display_score(float(seconds) / 60)} min"


def format_duration_hms(seconds: Optional[Number]) -> Optional[str]:
    """h:mm:ss, or m:ss under an hour: 8416 -> '2:20:16' (#2371). None for missing or non-positive."""
    if seconds is None or float(seconds) <= 0:
        return None
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_load_kg(x: Optional[Number]) -> Optional[str]:
    """One decimal for loads: 13.33 -> '13.3 kg' (#2222)."""
    if x is None:
        return None
    d = Decimal(str(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{d} kg"


def short_race_name(name: Optional[str]) -> str:
    """First word plus a trailing year if present: 'Adda Half Marathon 2026' -> 'Adda 2026' (#2222)."""
    import re
    words = (name or "").split()
    if not words:
        return ""
    year = next((w for w in reversed(words) if re.fullmatch(r"(19|20)\d{2}", w)), None)
    return words[0] if year is None or year == words[0] else f"{words[0]} {year}"
