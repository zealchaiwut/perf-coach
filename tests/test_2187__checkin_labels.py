"""#2187: Home check-in labels, help text from field definitions, visible saving. In-process only."""
import re
from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.services.body_log import BODY_LOG_FIELDS

JS = Path("frontend/js/home-v4-checkin.js").read_text()
DAYS = Path("frontend/js/home-v4-days.js").read_text()
CSS = Path("frontend/css/home-v4-checkin.css").read_text()


def test_field_definitions_own_label_and_help():
    for k in ("weight_kg", "feet", "steps"):
        assert BODY_LOG_FIELDS[k]["label"] and BODY_LOG_FIELDS[k]["help"]
    assert "0 none" in BODY_LOG_FIELDS["feet"]["help"] and "3 strong" in BODY_LOG_FIELDS["feet"]["help"]
    assert BODY_LOG_FIELDS["weight_kg"]["label"] == "Weight (kg)"


def test_validator_uses_definitions():
    from backend.main import _validate_body_log_fields
    _validate_body_log_fields(weight_kg=89.5)
    for bad in (8.95, 250):
        with pytest.raises(HTTPException) as e:
            _validate_body_log_fields(weight_kg=bad)
        assert e.value.status_code == 422


def test_inline_row_and_card_share_labels_and_state():
    # #2198 removed the inline form from Your days: the row now shows a jump line
    # (Log check-in / Check-in done) driven by HomeV4Checkin state; labels live in the card only.
    assert "CK.lab(" not in DAYS and "CK.weightCtl()" not in DAYS
    assert "data-ck-jump" in DAYS and "Log check-in" in DAYS and "Check-in done" in DAYS
    assert "lab(\"weight_kg\"" in JS and "lab(\"feet\"" in JS
    assert "lunch" not in JS.lower() and "lunch" not in DAYS.lower()
    # labels/help are not typed into the Home code
    assert "none · 3 strong" not in JS and "none · 3 strong" not in DAYS
    assert "/api/body-log" not in DAYS


def test_saving_feedback_wiring():
    for token in ("Saved ✓", "Couldn't save", "Retry", "data-ck-save", "e.key === \"Enter\"", "h4-spin", "validWeight"):
        assert token in JS
    assert "2000" in JS
    assert not re.search(r"\b(alert|confirm|prompt)\(", JS)


def test_invalid_value_sends_nothing():
    # validation precedes save() in flushWeight
    body = JS[JS.index("function flushWeight"):JS.index("function init")]
    assert body.index("validWeight") < body.index("save(")
    assert "return;" in body[body.index("r.error"):body.index("save(")]


def test_css_motion_safe():
    assert "prefers-reduced-motion" in CSS
    assert not re.search(r"font-size:(?:[0-9]|10)px", CSS)
