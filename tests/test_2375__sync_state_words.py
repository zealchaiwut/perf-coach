"""#2375 AC: each sync state gives the same words on every page."""
from pathlib import Path
import pytest
from backend.services.sync_provider_status import SYNC_WORDS, annotate_provider, sync_word_label, sync_word_state

REPO = Path(__file__).resolve().parents[1]
CASES = [
    ({"connected": True, "running": True}, "syncing", "Syncing"),
    ({"connected": True, "needs_reauth": True}, "sign_in_again", "Sign in again"),
    ({"connected": False}, "not_connected", "Not connected"),
    ({"connected": True, "last_success_at": "2026-12-24T00:00:00Z"}, "up_to_date", "Up to date"),
]


@pytest.mark.parametrize("prov,state,word", CASES)
@pytest.mark.parametrize("name", ["strava", "stryd"])
def test_same_words_for_every_provider_and_surface(prov, state, word, name):
    out = annotate_provider({**prov, "provider": name})  # Home, Training, phone all read this payload
    assert out["sync_word_state"] == state and out["sync_word"] == word == sync_word_label(state)


def test_exactly_four_fixed_words():
    assert set(SYNC_WORDS.values()) == {"Up to date", "Syncing", "Sign in again", "Not connected"}


def test_strava_reauth_is_not_reconnect():
    assert annotate_provider({"provider": "strava", "connected": True, "needs_reauth": True})["sync_word"] == "Sign in again"


def test_pages_use_shared_words_not_their_own():
    for f in ("settings-integrations.js", "home-v4.js", "lib/v2-sync-toolbar.js"):
        src = (REPO / "frontend/js" / f).read_text()
        assert "Disconnected'" not in src and "Needs attention" not in src, f
    assert "sync_words" in (REPO / "frontend/js/home-v4.js").read_text()
    assert "sync_word" in (REPO / "frontend/js/lib/v2-sync-toolbar.js").read_text()
