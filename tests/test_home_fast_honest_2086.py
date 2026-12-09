"""#2086: Home cache (60 s, invalidated) and an honest This week strip."""
import uuid
from pathlib import Path

from backend.services import home_cache

ROOT = Path(__file__).resolve().parent.parent
UID = uuid.uuid4()


def test_cache_serves_within_60s_and_recomputes_after():
    home_cache.invalidate()
    calls = []
    t = [100.0]
    def compute():
        calls.append(1)
        return {"n": len(calls)}
    a = home_cache.get_or_compute(UID, "d", compute, now=lambda: t[0])
    t[0] += 59
    b = home_cache.get_or_compute(UID, "d", compute, now=lambda: t[0])
    assert a == b and len(calls) == 1
    t[0] += 2
    c = home_cache.get_or_compute(UID, "d", compute, now=lambda: t[0])
    assert c["n"] == 2


def test_cache_is_per_user_and_invalidates():
    home_cache.invalidate()
    other = uuid.uuid4()
    n = []
    home_cache.get_or_compute(UID, "d", lambda: n.append(1) or {})
    home_cache.get_or_compute(other, "d", lambda: n.append(1) or {})
    assert len(n) == 2
    home_cache.invalidate(UID)
    home_cache.get_or_compute(UID, "d", lambda: n.append(1) or {})
    home_cache.get_or_compute(other, "d", lambda: n.append(1) or {})
    assert len(n) == 3


def test_cached_payload_is_isolated_from_caller_mutation():
    home_cache.invalidate()
    p = home_cache.get_or_compute(UID, "d", lambda: {"a": [1]})
    p["a"].append(2)
    assert home_cache.get_or_compute(UID, "d", lambda: {"a": []}) == {"a": [1]}


def test_invalidation_rules():
    assert home_cache.should_invalidate("POST", "/api/strava/sync")
    assert home_cache.should_invalidate("PATCH", "/api/plan/sessions/1")
    assert not home_cache.should_invalidate("GET", "/api/plan/revamp-week")
    assert not home_cache.should_invalidate("POST", "/api/auth/login")


def test_undrafted_days_show_dash_not_rest():
    from backend.services.revamp_home import _tomorrow_line
    from datetime import date
    today = date(2026, 12, 9)
    board = {"days": [{"date": "2026-12-10", "items": []}]}
    assert _tomorrow_line(None, board, today) == "–"
    board = {"days": [{"date": "2026-12-10", "items": [], "rest_placeholder": True}]}
    assert _tomorrow_line(None, board, today) == "Rest"


def test_frontend_copy_and_font():
    js = (ROOT / "frontend/js/v3-home.js").read_text()
    assert "Nothing planned yet · " in js and "Open the week" in js
    assert '|| "Rest"' not in js
    css = (ROOT / "frontend/css/v3.css").read_text()
    line = [l for l in css.splitlines() if ".v3-steps" in l][0]
    assert "font-family: inherit" in line
