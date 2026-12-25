"""#2279 The Week board check line, one list of {key, ok, text} built from the existing owners:
hard days apart and long run share (week_draft), strength count, intensity (intensity_mix payload, S-4)
and hours available vs planned (v3_load_plan settings). The board and the phone render the text as given."""
from __future__ import annotations

from typing import Any, Optional


from backend.utils.duration import format_duration, format_hours  # noqa: E402


def _hours_check(items: list[dict], hours_available: Optional[float]) -> Optional[dict[str, Any]]:
    if not hours_available:
        return None
    mins = sum(float(i.get("duration_min") or 0) for i in items if i.get("status") not in ("skipped", "missed"))
    planned_h = round(mins / 60.0, 1)
    return {"key": "hours", "ok": planned_h <= float(hours_available),
            "text": f"{format_duration(mins)} of {format_hours(hours_available)} planned", "planned": planned_h,
            "available": float(hours_available)}


from backend.services.week_targets import strength_text  # noqa: E402


def check_line(*, hard_days: dict, long_run_share: dict, strength_kept: Optional[int], strength_drafted: int,
               strength_target: int, intensity: Optional[dict], items: list[dict],
               hours_available: Optional[float], run_tss: Optional[dict] = None,
               strength: Optional[dict] = None) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    hd = hard_days or {"ok": True, "hours_apart": 48}
    checks.append({"key": "hard_days", "ok": bool(hd.get("ok", True)),
                   "text": f"Hard days {hd.get('hours_apart', 48)} h apart"
                           + ("" if hd.get("ok", True) else f" · {len(hd.get('violations') or [])} too close")})
    ls = long_run_share or {"ok": True}
    share = f" {round(ls['share'] * 100)}% (max {round((ls.get('max') or 0.3) * 100)}%)" if ls.get("share") is not None else ""
    checks.append({"key": "long_run_share", "ok": bool(ls.get("ok", True)), "text": f"Long run share{share}"})
    n = strength_kept if strength_kept is not None else 0
    checks.append({"key": "strength", "ok": strength_kept is None or n >= strength_target,
                   "text": (strength_text(strength) if strength else f"{n} of {strength_target} strength")
                           + (f" · {strength_drafted} drafted" if strength_drafted else "")})
    if intensity and intensity.get("target"):
        t = intensity["target"]
        checks.append({"key": "intensity", "ok": intensity.get("ok") is not False,
                       "text": f"Intensity z1 {intensity['z1']} / z2 {intensity['z2']} / z3 {intensity['z3']}"
                               f" vs {t['z1']} / {t['z2']} / {t['z3']}"})
    if run_tss:  # X-1: soft band, a warning only
        checks.append(run_tss)
    h = _hours_check(items, hours_available)
    if h:
        checks.append(h)
    return checks
