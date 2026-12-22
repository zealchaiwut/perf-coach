"""X-1 The week's targets: km first, run TSS a soft band, strength tracked separately.

One owner for the week payload's ``targets`` block. Nothing here shortens, drops or adds a session:
the band only produces a check-line warning. Strength TSS is gym load and never sizes run sessions.
"""
from __future__ import annotations

from typing import Any, Optional

from backend.services.strength_tss import from_effort_time

DEFAULT_BAND_PCT = 0.20


def band_pct(settings: Optional[dict[str, Any]]) -> float:
    try:
        v = float((settings or {}).get("run_tss_band_pct"))
    except (TypeError, ValueError):
        return DEFAULT_BAND_PCT
    return v if 0 < v <= 1 else DEFAULT_BAND_PCT


def run_tss_band(planned: Optional[float], pct: float = DEFAULT_BAND_PCT) -> Optional[dict[str, float]]:
    if not planned or planned <= 0:
        return None
    return {"pct": pct, "lo": round(planned * (1 - pct), 1), "hi": round(planned * (1 + pct), 1)}


def run_tss_check(total: float, planned: Optional[float], pct: float = DEFAULT_BAND_PCT) -> dict[str, Any]:
    """Soft check: ``ok`` is False outside the band; the text is the warning. Never changes sessions."""
    band = run_tss_band(planned, pct)
    if band is None:
        return {"key": "run_tss", "ok": True, "text": f"Run TSS {int(round(total))}", "band": None}
    ok = band["lo"] <= total <= band["hi"]
    side = "" if ok else (" · under the band" if total < band["lo"] else " · over the band")
    return {"key": "run_tss", "ok": ok, "band": band,
            "text": f"Run TSS {int(round(total))} (band {int(round(band['lo']))}–{int(round(band['hi']))}){side}"}


def _is_run(it: dict) -> bool:
    return str(it.get("kind") or "").lower() in ("run", "race")


def _live(it: dict) -> bool:
    return str(it.get("status") or "").lower() not in ("skipped", "missed")


def strength_tss_of(it: dict) -> tuple[float, bool]:
    """(TSS, estimated). A logged session without TSS gets effort × time (strength_tss.from_effort_time)."""
    t = it.get("tss") if it.get("tss") is not None else it.get("estimated_tss")
    if t is not None and float(t) > 0:
        return float(t), False
    eff, mins = it.get("session_effort"), it.get("duration_min")
    if eff and mins:
        est = from_effort_time(duration_min=float(mins), effort=int(eff)).get("tss")
        if est is not None:
            return float(est), True
    return 0.0, False


def week_targets(*, items: list[dict], drafts: list[dict], planned_km: Optional[float],
                 planned_run_tss: Optional[float], strength_target: int,
                 settings: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    pct = band_pct(settings)

    def tss(it):
        return float(it.get("tss") if it.get("tss") is not None else it.get("estimated_tss") or 0)

    def km(its):
        return round(sum(float(i.get("distance_km") or 0) for i in its), 1)

    done_runs = [i for i in items if _is_run(i) and i.get("workout_id")]
    open_runs = [i for i in items if _is_run(i) and not i.get("workout_id") and i.get("status") == "planned"
                 and i.get("kind") != "race"]
    draft_runs = [d for d in drafts if str(d.get("kind") or "").lower() == "run"]
    run_done, run_plan, run_draft = (sum(tss(i) for i in x) for x in (done_runs, open_runs, draft_runs))
    run_total = run_done + run_plan + run_draft
    s_done = [i for i in items if str(i.get("kind")) == "strength" and i.get("workout_id") and _live(i)]
    gym, estimated = 0.0, False
    for i in s_done:
        t, est = strength_tss_of(i)
        gym += t
        estimated = estimated or est
    return {
        "run_km": {"target": planned_km, "done": km(done_runs), "planned": km(open_runs), "draft": km(draft_runs)},
        "run_tss": {"band": run_tss_band(planned_run_tss, pct), "target": planned_run_tss,
                    "done": round(run_done), "planned": round(run_plan), "draft": round(run_draft),
                    "check": run_tss_check(run_total, planned_run_tss, pct)},
        "strength": {"target_count": strength_target, "done_count": len(s_done),
                     "gym_load": round(gym), "gym_load_estimated": estimated},
    }
