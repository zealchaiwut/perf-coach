"""#2054 — Stryd status: auth_failed_at clears itself while the cached token works."""
import urllib.error
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.services import stryd_sync
from backend.services.stryd import StrydAuthError, StrydUnavailable, cached_token_usable
from backend.services.sync_provider_status import annotate_provider, stryd_state

UID = uuid.uuid4()
client = TestClient(app)


def _cred(auth_failed=True, token_ok=True):
    c = MagicMock()
    c.athlete_id = 9
    c.stryd_email = "r@example.com"
    c.session_token = "tok" if token_ok else None
    c.session_token_expires_at = datetime.now(timezone.utc) + (timedelta(days=10) if token_ok else timedelta(days=-1))
    c.auth_failed_at = datetime.now(timezone.utc) if auth_failed else None
    return c


def _session(cred):
    s = MagicMock()
    s.__enter__ = MagicMock(return_value=s)
    s.__exit__ = MagicMock(return_value=False)
    s.query.return_value.filter.return_value.first.return_value = cred
    return s


def test_status_flag_set_valid_token_is_ok_and_clears(as_user):
    as_user(str(UID))
    cred = _cred()

    def _clear(_uid):
        cred.auth_failed_at = None

    with patch("backend.main.Session", return_value=_session(cred)), \
            patch("backend.services.stryd_sync.probe_cached_token", side_effect=_clear) as probe:
        body = client.get("/api/stryd/status").json()
    probe.assert_called_once()
    assert body["status"] == "ok"
    assert body["auth_failed_at"] is None


def test_status_bad_password_is_reauth_required(as_user):
    as_user(str(UID))
    cred = _cred(token_ok=False)
    with patch("backend.main.Session", return_value=_session(cred)), \
            patch("backend.services.stryd_sync.probe_cached_token", side_effect=StrydAuthError("x")), \
            patch("backend.main.refresh_stryd_session_if_needed", side_effect=StrydAuthError("bad pw")), \
            patch("backend.main.mark_stryd_auth_failed"):
        body = client.get("/api/stryd/status").json()
    assert body["status"] == "reauth_required"
    assert body["auth_failed_at"] is not None


def test_status_probe_network_down_is_unreachable_not_reauth(as_user):
    as_user(str(UID))
    with patch("backend.main.Session", return_value=_session(_cred())), \
            patch("backend.services.stryd_sync.probe_cached_token", side_effect=StrydUnavailable("down")):
        body = client.get("/api/stryd/status").json()
    assert body["status"] == "unreachable"


def test_successful_api_call_clears_flag():
    resp = MagicMock()
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)
    resp.read.return_value = b'{"activities": []}'
    with patch.object(stryd_sync, "refresh_stryd_session_if_needed", return_value="tok"), \
            patch("urllib.request.urlopen", return_value=resp), \
            patch.object(stryd_sync, "clear_stryd_auth_failed") as clear:
        stryd_sync._stryd_http_json(str(UID), "https://example.invalid/x")
    clear.assert_called_once_with(str(UID))


def test_probe_rejected_token_raises_auth_error():
    err = urllib.error.HTTPError("u", 401, "no", None, None)
    with patch.object(stryd_sync, "Session", return_value=_session(_cred())), \
            patch("urllib.request.urlopen", side_effect=err):
        try:
            stryd_sync.probe_cached_token(str(UID))
            raise AssertionError("expected StrydAuthError")
        except StrydAuthError:
            pass


def test_cached_token_usable():
    assert cached_token_usable(_cred(token_ok=True))
    assert not cached_token_usable(_cred(token_ok=False))


def test_state_helper_values():
    assert stryd_state(connected=True, auth_failed=True, token_usable=False) == "reauth"
    ts = datetime.now(timezone.utc).isoformat()
    assert stryd_state(connected=True, auth_failed=True, token_usable=True, last_success_at=ts) == "ok"
    assert stryd_state(connected=True, running=True) == "syncing"
    assert stryd_state(connected=True, last_success_at=None) == "stale"
    assert stryd_state(connected=True, unreachable=True, last_success_at=ts) == "unreachable"


def test_panel_label_for_reauth_is_sign_in_again():
    p = annotate_provider({"connected": True, "needs_reauth": True, "last_success_at": None})
    assert p["ui_label"] == "Sign in again"
    assert p["ui_action"] == "reauth"
