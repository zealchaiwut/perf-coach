"""#2081 — a skipped planned session is hidden by default everywhere; Show skipped / N skipped bring it back."""
from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import backend.services.revamp_week_board as rwb

ROOT = Path(__file__).resolve().parents[1]
LOG = (ROOT / "frontend/js/v2-training-log.js").read_text(encoding="utf-8")
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text(encoding="utf-8")
PLAN = (ROOT / "frontend/js/v2-training-plan.js").read_text(encoding="utf-8")
MAIN = (ROOT / "backend/main.py").read_text(encoding="utf-8")

WS = date(2026, 12, 7)


def _row(status, name):
    return SimpleNamespace(
        id=uuid.uuid4(), planned_date=date(2026, 12, 9), session_type="run", name=name,
        structure=None, notes=None, plan_source="user", status=status, matched_workout_id=None,
        skip_reason="other" if status == "skipped" else None, match_swapped=False,
        user_id=uuid.uuid4(), created_at=None,
    )


class _Q:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *a, **k): return self
    def order_by(self, *a, **k): return self
    def all(self): return self.rows


class _S:
    def __init__(self, planned):
        self.planned = planned

    def query(self, model):
        return _Q(self.planned if model is rwb.PlannedSession else [])

    def commit(self): pass
    def delete(self, r): pass


def _board(monkeypatch, include_skipped):
    from backend.services import training_load, training_prefs, week_view as wv

    rows = [_row("planned", "Easy run"), _row("skipped", "Long run 20 km")]
    monkeypatch.setattr(training_prefs, "active_dict", lambda *a, **k: {"payload": {}})
    monkeypatch.setattr(training_load, "estimate_historical_pace_and_tss", lambda *a, **k: None)
    monkeypatch.setattr(rwb, "draft_rows_for_week", lambda *a, **k: [])
    monkeypatch.setattr(wv, "week_view", lambda s, u, ws, today=None: wv.build_week_view(rows, [], ws, today))
    return wv.week_payload(uuid.uuid4(), WS, session=_S(rows), today=date(2026, 12, 9), include_skipped=include_skipped)


def _names(b):
    return [it["name"] for d in b["days"] for it in d["items"]]


def test_skipped_hidden_from_week_board_by_default(monkeypatch):
    b = _board(monkeypatch, False)
    assert _names(b) == ["Easy run"]
    assert b["skipped_count"] == 1


def test_show_skipped_returns_card_once(monkeypatch):
    b = _board(monkeypatch, True)
    assert sorted(_names(b)) == ["Easy run", "Long run 20 km"]
    assert b["skipped_count"] == 1


def test_endpoints_accept_include_skipped_flag():
    for sig in ("/api/training-log", "/api/training/month", "/api/planned-sessions", "/api/plan/revamp-week"):
        assert sig in MAIN
    assert MAIN.count("include_skipped: bool = Query(default=False)") >= 4


def test_skipped_row_never_carries_matched_plan():
    # #2235: the Log query moved from main.py into services/training_log.py.
    svc = (ROOT / "backend/services/training_log.py").read_text(encoding="utf-8")
    assert '"plan_match": None if _is_skipped' in svc
    assert "if (entry.row_kind === 'skipped_plan') return '';" in LOG


def test_log_list_header_link_and_unskip():
    # #2132 made the header link read "N skipped · show/hide".
    assert "' skipped \\u00b7 '" in LOG
    assert "data-plan-unskip" in LOG
    assert "/unskip" in LOG
    assert "unskipPlanned(pid, ws)" in LOG  # toast Undo shares the path


def test_calendar_and_board_toggle_off_by_default():
    assert "showSkipped: false" in LOG
    assert "data-show-skipped-toggle" in LOG
    assert "include_skipped=1" in LOG
    assert "v2-show-skipped" in BOARD and "include_skipped=1" in PLAN
    assert "showSkipped" in PLAN


def test_skip_updates_calendar_without_reload():
    # Skip must refresh the calendar whether or not "Show skipped" is on,
    # so the card disappears (or greys) without a reload.
    skip = LOG[LOG.find("data-plan-skip") :]
    skip = skip[: skip.find("[data-plan-unskip]")]
    assert "loadMonth();" in skip
    assert "csrfFetch(" in skip
    assert "if (state.showSkipped) loadMonth();" not in skip
    # Month-calendar Skip posts without the CSRF header were rejected, so the card stayed.
    act = LOG[LOG.find("act: function (name, el)") :]
    act = act[: act.find("document.addEventListener('plan:changed'")]
    assert "csrfFetch(u," in act
    assert "name === 'skip'" in act


def test_toast_undo_is_8_seconds():
    assert "}, 8000);" in LOG


def test_training_log_hides_skipped_rows_by_default():
    # #2235: the Log query moved from main.py into services/training_log.py.
    svc = (ROOT / "backend/services/training_log.py").read_text(encoding="utf-8")
    assert 'weeks_map[mon_key]["skipped"].append(entry)' in svc
    assert "if not include_skipped:" in svc
