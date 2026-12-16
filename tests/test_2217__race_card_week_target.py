"""#2217: Home race card week target equals the Week header target for the race's week."""
from __future__ import annotations

from datetime import date
from unittest.mock import patch

from backend.services import revamp_home as rh


def test_checklist_line_says_race_not_included():
    out = rh._v4_race_checklist("Bangsaen21", [], 114, date(2026, 12, 16))
    assert out[0]["text"] == "Bangsaen21 week target 114 TSS (race not included)"


def test_card_target_is_week_header_target_for_race_week():
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import User
    from backend.services.revamp_load_plan import revamp_week_load
    from backend.services.week_dates import normalize_week_start  # noqa: F401
    import pytest
    from sqlalchemy.exc import OperationalError

    day = date(2026, 12, 12)
    with Session(engine) as s:
        try:
            u = s.query(User).filter(User.is_active.is_(True)).first()
        except OperationalError:
            pytest.skip("requires_postgres")
        if u is None:
            pytest.skip("requires a user")
        card = rh.build_home_v4(s, u.id, day)["next_race"]
        if not card.get("available"):
            pytest.skip("no A/B race")
        ws = rh.normalize_week_start(date.fromisoformat(card["race_date"]))
        header = revamp_week_load(u.id, ws, session=s, today=day)
        assert card["race_week"]["target_tss"] == (header or {}).get("target_tss")
