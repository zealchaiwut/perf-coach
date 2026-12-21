"""DraftEdits JSON schema for the layer 3 refinement call (#2285 U-1).

The LLM's only output is a list of typed edits, each with a short reason. It never
writes numbers (pace, power, TSS): ``pick`` names an option id layer 2 offered.
"""
from __future__ import annotations

EDIT_KINDS = ("flag", "constraint", "pick", "day_swap", "exercise_swap")
FLAG_AREAS = ("calf", "achilles", "shin", "knee", "hip", "back")
FLAG_SEVERITIES = ("light", "real")
FLAG_SOURCES = ("notes", "checkin", "review")
CONSTRAINT_TYPES = ("day_off", "max_minutes", "time_of_day", "environment")
REASON_MAX = 60

# One flat object per edit keeps the schema valid for strict json_schema mode.
_STR_NULL = {"type": ["string", "null"]}
DRAFT_EDITS_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "required": ["edits"],
    "properties": {
        "edits": {
            "type": "array",
            "maxItems": 12,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["kind", "reason", "area", "severity", "source", "type", "day", "value",
                             "slot_ref", "option_id", "a", "b", "session_ref", "from", "to"],
                "properties": {
                    "kind": {"type": "string", "enum": list(EDIT_KINDS)},
                    "reason": {"type": "string", "maxLength": REASON_MAX},
                    "area": _STR_NULL, "severity": _STR_NULL, "source": _STR_NULL,
                    "type": _STR_NULL, "day": _STR_NULL, "value": _STR_NULL,
                    "slot_ref": _STR_NULL, "option_id": _STR_NULL,
                    "a": _STR_NULL, "b": _STR_NULL,
                    "session_ref": _STR_NULL, "from": _STR_NULL, "to": _STR_NULL,
                },
            },
        }
    },
}

# Fields each kind must carry (others are ignored).
KIND_FIELDS = {
    "flag": ("area", "severity", "source"),
    "constraint": ("type", "day", "value"),
    "pick": ("slot_ref", "option_id"),
    "day_swap": ("a", "b"),
    "exercise_swap": ("session_ref", "from", "to"),
}
