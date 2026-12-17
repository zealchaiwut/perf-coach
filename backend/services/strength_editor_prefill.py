"""#2117 Strength editor prefill for a logged workout.

Pure function (no DB): decides what the editor opens with.
  - logged session with sets   -> its own JSON            (source "logged")
  - logged, no sets, matched   -> the plan's sections     (source "plan"), done fields
                                  empty, planned values double as hints
  - nothing usable             -> empty skeleton          (source "empty")
The numbers on the session line come from the session's real values (duration,
effort, TSS), never from the LLM.
"""
from __future__ import annotations

import copy
from typing import Any, Optional

_DONE_KEYS = ("done_reps", "done_kg", "done_time_s", "done_rpe")


def has_sets(v2: Any) -> bool:
    if not isinstance(v2, dict):
        return False
    for sec in v2.get("sections") or []:
        for ex in (sec or {}).get("exercises") or []:
            if (ex or {}).get("sets"):
                return True
    return False


def _strip_done(v2: dict) -> dict:
    out = copy.deepcopy(v2)
    for sec in out.get("sections") or []:
        for ex in sec.get("exercises") or []:
            for st in ex.get("sets") or []:
                for k in _DONE_KEYS:
                    st.pop(k, None)
    return out


def build_editor_prefill(
    logged_v2: Optional[dict],
    plan_v2: Optional[dict],
    *,
    duration_seconds: Optional[int],
    session_effort: Optional[int],
    tss: Optional[float],
) -> dict[str, Any]:
    if has_sets(logged_v2):
        v2, source = copy.deepcopy(logged_v2), "logged"
    elif isinstance(plan_v2, dict) and plan_v2.get("sections"):
        v2, source = _strip_done(plan_v2), "plan"
    else:
        v2, source = {"schema_version": 2, "kind": "strength", "sections": []}, "empty"
    rpe = session_effort if session_effort is not None else v2.get("target_rpe")
    if rpe is not None:
        v2["target_rpe"] = rpe
    minutes = round(duration_seconds / 60) if duration_seconds else None
    return {
        "source": source,
        "session_v2": v2,
        "rpe": rpe,
        "minutes": minutes,
        "tss": round(float(tss)) if tss is not None else None,
    }
