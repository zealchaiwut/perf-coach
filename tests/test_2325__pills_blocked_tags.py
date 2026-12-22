"""#2325: one label owner for kind/detail pills; blocked-day tags are buttons that open the blocked-dates popover."""
import re
from datetime import date
from pathlib import Path

from backend.services.session_cards import detail_pill, kind_pill

ROOT = Path(__file__).resolve().parent.parent
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
LIB = (ROOT / "frontend/js/lib/blocked-dates.js").read_text()
DRAWER = (ROOT / "frontend/js/v2-session-drawer.js").read_text()


def test_one_label_owner_in_backend():
    owners = [p for p in (ROOT / "backend").rglob("*.py") if re.search(r"^def (kind_pill|detail_pill)\b", p.read_text(), re.M)]
    assert [p.name for p in owners] == ["session_cards.py"]


def test_no_card_shows_the_same_word_twice():
    for kind, v2, fb in [("run", {"slot": "easy"}, "Easy"), ("run", {"slot": "long"}, "Long"),
                         ("strength", {"slot": "strength"}, "Strength"), ("race", {}, "Race"), ("plyo", {"slot": "plyo"}, "Plyo")]:
        d = detail_pill(v2, kind, fb)
        assert d is None or d.lower() != kind_pill(kind).lower()


def test_drawer_has_no_capitalised_type_path():
    assert "toUpperCase()" not in DRAWER.split("function paintRun", 1)[1].split("function ", 1)[0]
    assert "'RUN'" not in DRAWER and "'RACE'" not in DRAWER


def test_blocked_tag_is_a_button_with_range():
    assert re.search(r"<button type=\"button\" class=\"wk-rec-tag wk-rec-tag--btn\" data-blocked-tag data-bd-open", BOARD)
    assert "data-bd-start" in BOARD and "data-bd-end" in BOARD
    assert "<div class=\"wk-rec-tag\" data-blocked-tag" not in BOARD


def test_popover_opens_for_range_and_redrafts():
    assert "BlockedDates.openFor" in BOARD
    seg = BOARD.split("function bindBlocked", 1)[1].split("function bindRecovery", 1)[0]
    assert "/api/plan-settings" in seg and "/api/week-draft" in seg and "OptimisticUI.act" in seg
    assert "openFor" in LIB and "data-bd-remove" in LIB


def test_next_week_preview_shows_tags():
    seg = BOARD.split("function nextWeekHtml", 1)[1].split("function mount", 1)[0]
    assert "day.blocked" in seg and "day.recovery" in seg


def test_week_payload_blocked_tag_carries_range():
    src = (ROOT / "backend/services/week_view.py").read_text()
    assert '"start": lo.isoformat(), "end": hi.isoformat()' in src
