"""#2293 V-3 AC: the weekly targets card shows correct done / target values for a base week; hidden outside
base weeks; settings round-trip through the base-blocks owner. In-process, no live HTTP, no DB (fake session)."""
from datetime import date

from backend.services import base_targets as bt
from backend.services import weekly_targets as wt

WS = date(2027, 3, 29)
TARGETS = {"run_count": 5, "z2_minutes": 240, "strides_sessions": 2, "strength_sessions": 2, "km": 50.0,
           "kind": "build", "week_no": 3, "weeks_total": 7, "label": "Off-season", "block_id": "b1", "edited": False,
           "suggested": {"run_count": 5, "z2_minutes": 240, "strides_sessions": 2, "strength_sessions": 2, "km": 50.0}}


class _Q:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *a, **k):
        return self

    def all(self):
        return self.rows


class _S:
    def __init__(self, rows):
        self.rows = rows
        self.queries = 0

    def query(self, *a, **k):
        self.queries += 1
        return _Q(self.rows)


# (type, zone2_minutes, km, drills_minutes, duration_seconds, run_subtype)
ROWS = [("run", 40, 8.0, 6, 2700, "easy"), ("run", 50, 10.0, None, 3300, "easy"), ("run", 30, 6.0, 5, 2100, "easy"),
        ("strength", None, None, None, 2700, None)]


def test_done_counts_from_log_rows():
    d = wt.done_counts(ROWS)["done"]
    assert d == {"run_count": 3, "z2_minutes": 120, "strides_sessions": 2, "strength_sessions": 1, "km": 24.0}


def test_status_done_over_target_and_single_query(monkeypatch):
    monkeypatch.setattr(bt, "base_targets", lambda s, u, w: dict(TARGETS))
    s = _S(ROWS)
    out = wt.weekly_targets_status(s, "u", date(2027, 3, 31))  # mid-week date normalises to Monday
    assert s.queries == 1
    assert out["week_start"] == "2027-03-29" and out["label"] == "Off-season" and out["week_no"] == 3
    by = {i["key"]: i for i in out["items"]}
    assert (by["run_count"]["done"], by["run_count"]["target"]) == (3, 5)
    assert (by["z2_minutes"]["done"], by["z2_minutes"]["target"], by["z2_minutes"]["pct"]) == (120, 240, 50)
    assert (by["strides_sessions"]["done"], by["strides_sessions"]["target"]) == (2, 2) and by["strides_sessions"]["met"]
    assert (by["strength_sessions"]["done"], by["strength_sessions"]["target"]) == (1, 2)
    assert by["km"]["done"] == 24.0 and by["km"]["target"] == 50.0
    assert out["intensity"]["target"] == {"z1": 92, "z2": 6, "z3": 2}


def test_km_line_only_when_set(monkeypatch):
    monkeypatch.setattr(bt, "base_targets", lambda s, u, w: {**TARGETS, "km": None})
    assert "km" not in [i["key"] for i in wt.weekly_targets_status(_S(ROWS), "u", WS)["items"]]


def test_hidden_outside_base_week(monkeypatch):
    monkeypatch.setattr(bt, "base_targets", lambda s, u, w: None)
    s = _S(ROWS)
    assert wt.weekly_targets_status(s, "u", WS) is None and s.queries == 0


def test_empty_week_reads_zero_not_error(monkeypatch):
    monkeypatch.setattr(bt, "base_targets", lambda s, u, w: dict(TARGETS))
    out = wt.weekly_targets_status(_S([]), "u", WS)
    assert all(i["done"] == 0 for i in out["items"]) and out["intensity"]["ok"] is None


def test_different_users_follow_own_targets(monkeypatch):
    monkeypatch.setattr(bt, "base_targets", lambda s, u, w: {**TARGETS, "run_count": 3 if u == "b" else 5})
    a = wt.weekly_targets_status(_S(ROWS), "a", WS)["items"][0]["target"]
    b = wt.weekly_targets_status(_S(ROWS), "b", WS)["items"][0]["target"]
    assert (a, b) == (5, 3)


def test_wired_into_week_and_home_and_overview():
    import pathlib
    root = pathlib.Path(__file__).parent.parent / "backend/services"
    assert "weekly_targets_status" in (root / "revamp_week.py").read_text()
    assert "weekly_targets_status" in (root / "revamp_home.py").read_text()
    assert "_base_targets_by_week" in (root / "season_overview.py").read_text()


def test_settings_round_trip_keys_match_owner():
    """The settings UI edits exactly the owner's target keys (router validates against bt.TARGET_KEYS)."""
    import pathlib
    js = (pathlib.Path(__file__).parent.parent / "frontend/js/plan-settings-base-blocks.js").read_text()
    for k in bt.TARGET_KEYS:
        assert 'key: "%s"' % k in js
