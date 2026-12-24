"""One backend owner for the three named weight numbers (#2375).

Today = the weigh-in logged for the day; 7-day average = mean of the last 7 days;
Trend = the smoothed (EWMA) value. Every page prints ``label`` next to ``display``
(one decimal) and never formats or averages in the browser.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Optional

LABEL_TODAY = "Today"
LABEL_AVG_7D = "7-day average"
LABEL_TREND = "Trend"


def one_decimal(kg: Any) -> Optional[str]:
    """90.07 -> '90.1'; None -> None (the page shows a dash)."""
    if kg is None:
        return None
    return str(Decimal(str(kg)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _num(label: str, kg: Any) -> dict[str, Any]:
    d = one_decimal(kg)
    return {"label": label, "value": None if kg is None else float(kg), "display": d,
            "text": f"{d} kg" if d is not None else None}


def avg_7d_number(kg: Any) -> dict[str, Any]:
    return _num(LABEL_AVG_7D, kg)


def weight_numbers(session, user_id, as_of: date) -> dict[str, dict[str, Any]]:
    from backend.services.axis_strength import fetch_trend_mass
    from backend.services.body_log import seven_day_avg
    from backend.services.body_log_store import _weight_for_date, _weight_rows

    rows = _weight_rows(session, user_id, as_of - timedelta(days=21), as_of)
    trend, _ = fetch_trend_mass(session, user_id, as_of)
    return {"today": _num(LABEL_TODAY, _weight_for_date(session, user_id, as_of)),
            "avg_7d": _num(LABEL_AVG_7D, seven_day_avg(rows, as_of)),
            "trend": _num(LABEL_TREND, trend)}
