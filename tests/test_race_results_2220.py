"""#2220: same-distance trend skips C races run as training; Riegel fallback; else hidden."""
from datetime import date
from types import SimpleNamespace as NS

from backend.services import race_results as rr
from backend.services.riegel import riegel_project

TODAY = date(2026, 12, 16)


class _Q:
    def __init__(self, rows): self.rows = rows
    def filter(self, *a, **k): return self
    def order_by(self, *a, **k): return self
    def all(self): return sorted(self.rows, key=lambda r: r.race_date, reverse=True)


class _S:
    def __init__(self, rows): self.rows = rows
    def query(self, *_): return _Q(self.rows)


def race(name, d, prio, role, km, sec):
    return NS(id=name, name=name, race_date=d, priority=prio, role=role, distance_km=km, actual_time_seconds=sec)


ADDA = race("Adda Half", date(2026, 12, 13), "C", "long_run", 21.1, 8734)
NAN = race("Nan Half", date(2026, 11, 1), "B", "pb", 21.1, 7601)


def test_skips_c_long_run_and_uses_nan():
    b = rr.trend_baseline(_S([ADDA, NAN]), None, TODAY, 21.0975, 21.1)
    assert b["race"].name == "Nan Half" and not b["converted"] and b["seconds"] == 7601


def test_c_race_marked_raced_qualifies():
    c = race("C pb", date(2026, 12, 1), "C", "pb", 21.1, 7700)
    assert rr.is_race_effort(c) and not rr.is_race_effort(ADDA)


def test_falls_back_to_riegel_other_distance():
    ten = race("10k", date(2026, 11, 1), "A", "a_race", 10.0, 2400)
    b = rr.trend_baseline(_S([ADDA, ten]), None, TODAY, 21.0975, 21.1)
    assert b["converted"] and b["seconds"] == riegel_project(2400, 10.0, 21.1)


def test_hidden_when_nothing_qualifies():
    assert rr.trend_baseline(_S([ADDA]), None, TODAY, 21.0975, 21.1) is None
