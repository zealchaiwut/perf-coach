"""#2279 Session card lines from one stored session (session_v2): slot, ladder step, why, pace / power / RPE
lines, the structure line and strength rows. The one owner: the Week board and the phone bundle both read
``card_lines`` so both show the same text. No pace or power maths here, only the ranges the builder stored."""
from __future__ import annotations

from typing import Any, Optional

# Perceived effort by catalog zone (a label for the card, never an input to load maths).
ZONE_RPE = {"easy": "3–4", "steady": "5", "tempo": "6–7", "threshold": "7", "hard": "8", "vo2": "8–9"}
_BOOKENDS = ("warmup", "cooldown")


def _zone_of(sec: dict) -> str:
    return sec.get("zone") or (sec.get("target") or {}).get("zone") or "easy"


def _main_section(sections: list[dict]) -> Optional[dict]:
    mains = [s for s in sections if s.get("type") not in _BOOKENDS and (s.get("zone") or isinstance(s.get("target"), dict))]
    hard = [s for s in mains if _zone_of(s) != "easy"]
    return (hard or mains or [None])[0]


def _min(sec: Optional[dict]) -> Optional[int]:
    m = ((sec or {}).get("params") or {}).get("minutes")
    return int(round(m)) if isinstance(m, (int, float)) and m > 0 else None


def _structure_line(sections: list[dict]) -> Optional[str]:
    bits = []
    for sec in sections:
        p = sec.get("params") or {}
        if sec.get("type") == "warmup" and _min(sec):
            bits.append(f"warm-up {_min(sec)} min")
        if p.get("rest_s"):
            bits.append(f"jog {int(round(p['rest_s'] / 60.0)) if p['rest_s'] >= 60 else int(p['rest_s'])}"
                        f"{' min' if p['rest_s'] >= 60 else ' s'} between")
        if sec.get("type") == "cooldown" and _min(sec):
            bits.append(f"cool-down {_min(sec)} min")
    return " · ".join(bits) or None


def _set_text(sets: list[dict]) -> str:
    first = sets[0]
    n = len(sets)
    if first.get("time_s"):
        return f"{n} × {int(first['time_s'])} s"
    text = f"{n} × {first.get('reps')}" if first.get("reps") is not None else f"{n} sets"
    if first.get("rpe") is not None:
        text += f" @ RPE {first['rpe']:g}"
    return text


def strength_rows(sections: list[dict]) -> list[dict[str, Any]]:
    rows = []
    for sec in sections:
        for ex in sec.get("exercises") or []:
            sets = ex.get("sets") or []
            if sets:
                rows.append({"name": ex.get("name"), "text": _set_text(sets), "last": ex.get("hint")})
    return rows


_KIND_PILL = {"run": "Run", "quality_run": "Run", "strength": "Strength", "support": "Strength", "mobility": "Strength",
              "plyo": "Plyo", "race": "Race", "rest": "Rest"}
_RUN_SLOT = {"intervals": "Intervals", "race_pace": "Race pace", "long": "Long", "easy": "Easy", "threshold": "Threshold"}
_VARIANT = {"tempo": "Tempo", "threshold_reps": "Threshold", "easy_strides": "Easy + strides", "recovery": "Recovery",
            "A_lower": "Lower (A)", "B_upper_core": "Upper / core (B)", "light": "Light"}


def kind_pill(kind: Optional[str]) -> str:
    """The one kind pill: Run, Strength, Plyo, Race or Rest (#2314)."""
    return _KIND_PILL.get((kind or "").lower(), "Run")


def detail_pill(v2: Any, kind: Optional[str], fallback: Optional[str] = None) -> Optional[str]:
    """The one detail pill: slot/variant plus ladder step. Never repeats the kind word (#2314)."""
    kp = kind_pill(kind)
    v2 = v2 if isinstance(v2, dict) else {}
    slot, variant, step = v2.get("slot"), v2.get("variant"), v2.get("ladder_step")
    if kp == "Plyo":
        text = step or variant
    elif kp == "Strength":
        text = _VARIANT.get(variant or "") or (None if (slot or "") == "strength" else fallback)
    elif kp == "Run":
        base = _VARIANT.get(variant or "") if variant in ("tempo", "threshold_reps", "easy_strides", "recovery") else None
        base = base or _RUN_SLOT.get(slot or "") or fallback
        text = " ".join(x for x in (base, step if slot in ("threshold", "intervals", "race_pace") else None) if x)
    else:
        text = None
    text = (text or "").strip()
    return None if not text or text.lower() == kp.lower() else text


def card_lines(v2: Any, kind: Optional[str] = None, ctx: Optional[dict] = None) -> dict[str, Any]:
    """Empty-valued keys (never missing) so the card and the phone can render without guards.

    #2322: ``ctx`` (``run_derive.load_ctx``) derives the pace / power of a lean run section on read; a
    legacy section that still stores a ``target`` block keeps reading it until it is migrated."""
    out: dict[str, Any] = {"slot": None, "ladder_step": None, "why": None, "pace_line": None, "power_line": None,
                           "rpe_line": None, "structure_line": None, "strength_rows": []}
    if not isinstance(v2, dict):
        return out
    out.update({"slot": v2.get("slot"), "ladder_step": v2.get("ladder_step"), "why": v2.get("why")})
    sections = [s for s in (v2.get("sections") or []) if isinstance(s, dict)]
    if (kind or v2.get("kind")) in ("strength", "plyo"):
        out["strength_rows"] = strength_rows(sections)
        rpes = [s.get("rpe") for sec in sections for ex in sec.get("exercises") or [] for s in ex.get("sets") or []
                if s.get("rpe") is not None]
        if rpes:
            out["rpe_line"] = f"RPE {max(rpes):g}"
        return out
    main = _main_section(sections)
    tgt = (main or {}).get("target") or {}
    if main is not None and main.get("zone") and ctx is not None:
        from backend.services import run_derive
        tgt = {**run_derive.derive_section(main, ctx, v2.get("slot")), "zone": _zone_of(main)}
    if tgt.get("pace_text"):
        out["pace_line"] = f"Pace {tgt['pace_text']}"
    if tgt.get("power_text"):
        out["power_line"] = f"Power {tgt['power_text']}"
    rpe = v2.get("target_rpe")
    out["rpe_line"] = f"RPE {rpe:g}" if isinstance(rpe, (int, float)) else (
        f"RPE {ZONE_RPE[tgt['zone']]}" if tgt.get("zone") in ZONE_RPE else None)
    out["structure_line"] = _structure_line(sections)
    return out
