"""#2169: a write by one user must not clear another user's Home cache."""
import uuid
from unittest.mock import patch

from backend.services import home_cache
from backend.auth import create_session_cookie
import time


def test_invalidate_is_scoped_to_user():
    a, b = uuid.uuid4(), uuid.uuid4()
    home_cache.invalidate()
    home_cache.get_or_compute(a, "d", lambda: {"v": 1})
    home_cache.get_or_compute(b, "d", lambda: {"v": 1})
    home_cache.invalidate(a)
    assert home_cache.get_or_compute(b, "d", lambda: {"v": 2}) == {"v": 1}
    assert home_cache.get_or_compute(a, "d", lambda: {"v": 2}) == {"v": 2}


def test_cookie_user_resolution():
    u = uuid.uuid4()
    assert home_cache.user_id_from_cookie(create_session_cookie(str(u), time.time())) == u
    assert home_cache.user_id_from_cookie("garbage") is None
    assert home_cache.user_id_from_cookie(None) is None


def test_middleware_scopes_to_writer():
    from fastapi.testclient import TestClient
    from backend.main import app

    u = uuid.uuid4()
    cookie = create_session_cookie(str(u), time.time())
    with patch.object(home_cache, "invalidate") as inv, patch.object(home_cache, "snapshot_drop") as drop:
        c = TestClient(app)
        c.post("/api/sync/nonexistent", cookies={"session": cookie})
    inv.assert_called_once_with(u)
    drop.assert_called_once_with(u)
