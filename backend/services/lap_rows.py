"""Phone session-detail laps (#2365): pace per lap and a bar height, so the phone does no maths."""
from __future__ import annotations

from typing import Any

from backend.services.workout_merge import clean_hr


def lap_rows(splits) -> list[dict[str, Any]]:
    """Each lap with its pace (s/km), believable HR (else None) and a bar height: % of the fastest lap's speed."""
    rows = []
    for s in splits:
        km = float(s.distance_km or 0)
        pace = round(s.duration_seconds / km) if km > 0 and s.duration_seconds else None
        rows.append({"index": s.split_index, "distance_km": km, "duration_seconds": s.duration_seconds,
                     "avg_hr": clean_hr(s.avg_hr), "pace_seconds_per_km": pace})
    fastest = min((r["pace_seconds_per_km"] for r in rows if r["pace_seconds_per_km"]), default=None)
    for r in rows:
        p = r["pace_seconds_per_km"]
        r["bar_pct"] = max(8, round(100 * fastest / p)) if fastest and p else 8
    return rows
