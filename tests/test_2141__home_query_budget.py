"""#2141: cold Home v4 compute stays under a query-count ceiling (needs the dev DB; skips otherwise)."""
from datetime import date

import pytest
from sqlalchemy.orm import Session

from backend.services import revamp_home as rh

DAY = date(2026, 12, 12)
# Set from the measured value + 10% (see PR); update with a new measurement.
QUERY_CEILING = int(__import__("os").environ.get("HOME_V4_QUERY_CEILING", "400"))


def test_section_timing_log_has_query_count(caplog):
    import logging
    import uuid

    from backend.utils import query_log

    with caplog.at_level(logging.INFO, logger="perf_coach.home_v4"):
        tok = query_log._query_count.set(0)
        try:
            with rh._timed("x", uuid.uuid4()):
                query_log._query_count.set(3)
        finally:
            query_log._query_count.reset(tok)
    assert any("section=x" in r.message and "queries=3" in r.message for r in caplog.records)


def test_cold_compute_query_ceiling():
    from sqlalchemy.exc import OperationalError

    from backend.db import engine
    from backend.models import User
    from backend.utils import query_log

    with Session(engine) as s:
        try:
            u = s.query(User).filter(User.is_active.is_(True)).first()
        except OperationalError:
            pytest.skip("requires_postgres")
        if u is None:
            pytest.skip("requires a user")
        query_log.install(engine)
        tok = query_log._query_count.set(0)
        try:
            rh.build_home_v4(s, u.id, DAY)
            n = query_log._query_count.get()
        finally:
            query_log._query_count.reset(tok)
    assert n <= QUERY_CEILING, f"cold Home v4 ran {n} queries (ceiling {QUERY_CEILING})"
