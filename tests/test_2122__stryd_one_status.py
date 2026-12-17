"""#2122 — one Stryd status everywhere (sync_state) + auth failure persisted."""
from datetime import datetime, timezone
from pathlib import Path

from backend.services.sync_provider_status import (
    annotate_provider, decorate_sync_status, provider_sync_state,
)

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 11, 4, 0, tzinfo=timezone.utc)


def _p(**kw):
    base = {"provider": "stryd", "connected": True, "last_success_at": NOW.isoformat(),
            "last_error": None, "running": False, "needs_reauth": False}
    base.update(kw)
    return base


def test_states_ok_syncing_failed_needs_signin():
    assert provider_sync_state(_p()) == "ok"
    assert provider_sync_state(_p(running=True)) == "syncing"
    assert provider_sync_state(_p(last_error="HTTP 500")) == "failed"
    assert provider_sync_state(_p(needs_reauth=True)) == "needs_signin"


def test_failed_carries_reason_and_signin_label_is_uniform():
    f = annotate_provider(_p(last_error="boom\nmore"), now=NOW)
    assert f["sync_state"] == "failed" and f["status_reason"] == "boom"
    r = annotate_provider(_p(needs_reauth=True), now=NOW)
    assert r["sync_state"] == "needs_signin"
    assert r["status_reason"] == r["ui_label"] == "Sign in again"


def test_gear_label_matches_pill_wording():
    out = decorate_sync_status({"providers": {"strava": _p(provider="strava"),
                                              "stryd": _p(needs_reauth=True)}}, now=NOW)
    assert "Sign in again" in out["overall_label"]
    assert "password" not in out["overall_label"]


def test_frontend_reads_sync_state():
    assert "needs_signin" in (ROOT / "frontend/js/lib/stryd-state.js").read_text()
    assert "needs_signin" in (ROOT / "frontend/js/lib/v2-sync-toolbar.js").read_text()
    assert "needs your password" not in (ROOT / "frontend/js/training-log.js").read_text()


def test_sync_auth_error_marks_auth_failed():
    src = (ROOT / "backend/services/stryd_sync.py").read_text()
    i = src.index("except StrydAuthError as exc:")
    assert "mark_stryd_auth_failed(str(uid))" in src[i:i + 800]


def test_no_old_password_wording_anywhere():
    for rel in ("frontend/js/settings-integrations.js", "frontend/pages/settings.html"):
        text = (ROOT / rel).read_text().lower()
        assert "needs your password" not in text
        assert "needs your password again" not in text


def test_scheduled_health_carries_stryd_sync_state():
    src = (ROOT / "backend/main.py").read_text()
    i = src.index("def sync_scheduled_health")
    body = src[i:i + 900]
    assert "sync_state" in body and "status_reason" in body


def test_drawer_source_section_reads_shared_sync_state():
    rd = (ROOT / "frontend/js/lib/run-detail-view.js").read_text()
    assert "syncMeta.strydSyncState" in rd and "needs_signin" in rd
    assert "Sign in again" in rd and "syncMeta.strydStatusReason" in rd
    sd = (ROOT / "frontend/js/v2-session-drawer.js").read_text()
    assert "prov.stryd.sync_state" in sd and "prov.stryd.status_reason" in sd
