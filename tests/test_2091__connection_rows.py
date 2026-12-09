"""#2091 — Connections rows: chip without email, one summary line, Details holds the rest."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "frontend/js/settings-integrations.js").read_text()


def test_chip_has_no_email():
    assert "'Connected' + (email" not in JS
    assert "(athleteName ? ' — ' + athleteName" not in JS


def test_summary_line_format():
    assert "' activities (' +" in JS and "' new)'" in JS
    assert "'session renews'" in JS and "'token renews'" in JS


def test_stryd_email_and_password_inside_details():
    i = JS.index("function renderStrydConnected")
    body = JS[i:i + 5000]
    assert "stryd-account" in body
    assert "strydBody.insertBefore(acct" in body
    assert "strydBody.appendChild(chgLink)" in body
    assert "<summary>Update Stryd password</summary>" not in JS


def test_drive_disconnect_in_details():
    i = JS.index("function _driveSleepActions")
    assert "_wrapDetails(wrap, [disc]" in JS[i:i + 1500]


def test_status_chip_labels():
    for lbl in ("Sign in again", "Unreachable", "Connected"):
        assert "'%s'" % lbl in JS
