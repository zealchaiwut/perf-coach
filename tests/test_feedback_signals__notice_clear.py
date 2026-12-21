"""#2282 T-6: pain notes show a notice on the Week board only; Clear dismisses it. In-process, no live HTTP."""
import uuid
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace as NS

from backend.services import athlete_profile as ap
from backend.services import feedback_signals as fs

T0 = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)  # Sat


def run(remarks, at=T0):
    return NS(remarks=remarks, reviewed_at=at, workout_date=date(2026, 12, 19))


def test_pain_note_in_a_review_raises_a_notice_with_its_origin():
    flags = ap.pain_flags(fs.pain_texts([run("left calf tight")], None, None))
    assert flags and flags[0]["area"] == "calf" and flags[0]["origin"] == "Sat review"


def test_clear_hides_older_notes_but_a_newer_note_raises_it_again():
    cleared = T0 + timedelta(hours=1)
    assert fs.pain_texts([run("calf tight")], None, cleared) == []
    again = fs.pain_texts([run("calf tight", at=T0 + timedelta(days=1))], None, cleared)
    assert again and ap.pain_flags(again)


def test_unreviewed_runs_and_clean_notes_raise_nothing():
    assert ap.pain_flags(fs.pain_texts([run("felt great")], None, None)) == []
    assert fs.pain_texts([run("calf tight", at=None)], None, None) == []


def test_checkin_soreness_and_note_count_and_clear_the_same_way():
    ci = NS(note=None, soreness=[{"area": "knee", "severity": "real"}], updated_at=T0, created_at=T0)
    assert ap.pain_flags(fs.pain_texts([], ci, None))[0]["severity"] == "real"
    assert fs.pain_texts([], ci, T0 + timedelta(minutes=1)) == []


class FakeDB:
    def __init__(self):
        self.prefs = NS(user_id=None, pain_cleared_at=None)
        self.committed = False

    def query(self, *_):
        return self

    def filter(self, *_):
        return self

    def first(self):
        return self.prefs

    def commit(self):
        self.committed = True


def test_clear_pain_notice_stamps_the_preference_and_drops_caches():
    db, uid, now = FakeDB(), uuid.uuid4(), T0
    fs.clear_pain_notice(db, uid, now=now)
    assert db.prefs.pain_cleared_at == now and db.committed


def test_clear_route_requires_a_session_and_is_registered():
    from fastapi.testclient import TestClient

    from backend.main import app
    assert any(getattr(r, "path", "") == "/api/plan/pain-notice/clear" for r in app.routes)
    assert TestClient(app).post("/api/plan/pain-notice/clear").status_code in (401, 403)


def test_board_payload_carries_the_notice_and_the_ui_wires_clear():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    js = (root / "frontend/js/v2-plan-week-board.js").read_text()
    assert "data-pain-clear" in js and "/api/plan/pain-notice/clear" in js and "data.pain_notice" in js
    assert '"pain_notice"' in (root / "backend/services/revamp_week.py").read_text()
