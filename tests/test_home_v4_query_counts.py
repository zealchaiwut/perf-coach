"""#2177: per-section query-count ceilings for Home v4 on seeded SQLite (fail if a count goes up)."""
import logging
import re
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from backend.services import revamp_home as rh
from backend.utils import query_log
from tests import _sqlite_seed__2128 as seedmod

SUN = date(2026, 12, 13)
# Measured after #2177 (before: checkin 22, kpis 16, next_race 1, trends 39, signal 19, next_week 9, total 150).
CEILING = {"checkin": 21, "kpis": 14, "next_race": 1, "trends": 30, "signal": 16, "next_week": 5, "total:all": 123}


@pytest.fixture()
def counts(monkeypatch, caplog):
    import sys

    import backend.db as db

    uid = uuid.uuid4()
    eng = seedmod.make_engine()
    seedmod.seed(eng, uid, SUN - timedelta(days=6), n_exercises=5)
    query_log.install(eng)
    eng.raw_connection().driver_connection.create_function("now", 0, lambda: "2026-12-13 00:00:00")
    from sqlalchemy.engine import Engine

    for name, m in list(sys.modules.items()):  # services that open their own Session(engine)
        if name.startswith("backend") and isinstance(getattr(m, "engine", None), Engine):
            monkeypatch.setattr(m, "engine", eng)
    monkeypatch.setattr(db, "engine", eng)
    with caplog.at_level(logging.INFO, logger="perf_coach.home_v4"), Session(eng) as s:
        tok = query_log._query_count.set(0)
        try:
            out = rh.build_home_v4(s, uid, SUN, "all", parallel=False)
        finally:
            query_log._query_count.reset(tok)
    got = {}
    for r in caplog.records:
        m = re.search(r"section=(\S+) .*queries=(-?\d+)", r.getMessage())
        if m:
            got[m.group(1)] = int(m.group(2))
    return out, got


def test_no_section_failed(counts):
    assert counts[0]["errors"] == []


@pytest.mark.parametrize("section", sorted(CEILING))
def test_section_query_ceiling(counts, section):
    assert counts[1][section] <= CEILING[section], f"{section}: {counts[1][section]} > {CEILING[section]}"


def test_tss_window_serves_ranges_with_one_query():
    from backend.services import training_load as tl

    calls = []
    orig = tl._tss_rows
    tl._tss_rows = lambda u, a, b: calls.append((a, b)) or {SUN: 50}
    try:
        with tl.tss_window_scope("u1", SUN - timedelta(days=100), SUN):
            a = tl.daily_tss_series("u1", SUN - timedelta(days=3), SUN)
            b = tl.daily_tss_series("u1", SUN - timedelta(days=27), SUN)
            c = tl.daily_tss_series("u2", SUN - timedelta(days=3), SUN)  # other user: own query
    finally:
        tl._tss_rows = orig
    assert len(calls) == 2 and a[-1] == (SUN, 50) and b[-1] == (SUN, 50) and len(c) == 4
