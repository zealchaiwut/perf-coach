"""#2375 AC: for one user the three weight numbers are equal on Home, weekly check-in, phone bundle.
Needs a real (throwaway) Postgres; skipped when DATABASE_URL is not a local test DB."""
import os, uuid
from datetime import date, timedelta
import pytest

from backend.services.weight_numbers import LABEL_AVG_7D, LABEL_TODAY, LABEL_TREND, one_decimal


def test_one_decimal_and_names():
    assert one_decimal(90.07) == "90.1" and one_decimal(90.0) == "90.0" and one_decimal(None) is None
    assert (LABEL_TODAY, LABEL_AVG_7D, LABEL_TREND) == ("Today", "7-day average", "Trend")


def test_home_card_uses_named_one_decimal_avg():
    from backend.services.home_kpi_lines import kpi_lines
    k = {"weight": {"seven_day_avg_kg": 90.07, "weekly_rate_kg": -0.2, "sparkline_6w": []}}
    out = kpi_lines(k) if callable(kpi_lines) else {}
    assert out["weight"]["value"] == "90.1" and out["weight"]["label"] == "7-day average"


@pytest.mark.skipif("127.0.0.1:55463" not in os.environ.get("DATABASE_URL", ""), reason="needs throwaway test DB")
def test_three_numbers_equal_on_every_surface():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from backend.models import Base, User, WeightEntry
    from backend.services.weight_numbers import weight_numbers
    from backend.services.weekly_checkin import _weight_block
    from backend.services.mobile_bundle import _body, _checkin
    eng = create_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(eng)
    today = date(2026, 12, 24)
    with Session(eng) as s:
        u = User(name=f"t{uuid.uuid4().hex[:8]}", is_admin=False, is_active=True)
        s.add(u); s.flush()
        for i, kg in enumerate([90.4, 90.3, 90.07, 90.0]):
            s.add(WeightEntry(user_id=u.id, entry_date=today - timedelta(days=i), weight_kg=kg))
        s.commit()
        n = weight_numbers(s, u.id, today)
        wc = _weight_block(s, u.id, today)["numbers"]
        ck = _checkin(s, u.id, today)
        ph = _body(s, u.id, today, ck)["numbers"]
        assert n == wc == ph
        assert n["today"]["label"] == "Today" and n["today"]["display"] == "90.4"
        s.query(WeightEntry).filter(WeightEntry.user_id == u.id).delete(); s.delete(u); s.commit()
