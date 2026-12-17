"""#2083 — Stryd password prompt only in reauth state; Sign in again dialog in sync panel."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "frontend/js"


def _read(p):
    return (ROOT / p).read_text()


def test_state_helper_node_test():
    r = subprocess.run(["node", "tests/frontend/stryd-reauth-2083.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_settings_connected_has_change_link_not_bold_summary():
    s = _read("frontend/js/settings-integrations.js")
    assert "<summary>Update Stryd password</summary>" not in s
    assert "stryd-change-password-link" in s and "Change password" in s


def test_settings_reauth_uses_shared_helper():
    s = _read("frontend/js/settings-integrations.js")
    assert "StrydState.isReauth(st)" in s


def test_sync_panel_has_in_place_dialog():
    s = _read("frontend/js/lib/v2-sync-toolbar.js")
    assert "Sign in again" in s
    assert 'id="v2-reauth-email" type="email" readonly' in s
    assert "/api/stryd/connect" in s
    # success closes then syncs straight away
    assert re.search(r"close\(\);\s*startSync\('/api/stryd/sync'", s)
    # wrong password error stays in dialog
    assert "v2-reauth-error" in s and "Wrong password" in s
    # no navigation to settings from the row any more
    assert "rv-sync-reauth-link" not in s


def test_helper_loaded_on_pages():
    for page in ("v2-training-log", "v2-training-plan", "v2-settings", "v2-home"):
        assert "stryd-state.js" in _read(f"frontend/pages/{page}.html"), page


def test_contract_node_2054_still_passes():
    r = subprocess.run(["node", "tests/frontend/stryd-sync-panel-2054.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
