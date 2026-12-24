"""#2375 AC: Admin link only when the server says the page opens; Back to Home on no-access."""
from pathlib import Path
REPO = Path(__file__).resolve().parents[1]


def test_nav_reads_can_open_admin():
    for f in ("v2-nav.js", "revamp-ui.js"):
        src = (REPO / "frontend/js" / f).read_text()
        assert "can_open_admin" in src and "u.is_admin" not in src


def test_forbidden_page_has_back_to_home():
    html = (REPO / "frontend/pages/v2-forbidden.html").read_text()
    assert "Back to Home" in html and 'href="/v2/home"' in html


def test_me_payload_has_can_open_admin():
    src = (REPO / "backend/main.py").read_text()
    assert '"can_open_admin": bool(user.is_admin) and _revamp_ui_enabled()' in src
