"""Sprint 138 Home wiring — Today session, checklist share, layout order."""
from __future__ import annotations

import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_HOME_HTML = ""  # #2155: legacy Home file removed
_HOME_JS = ""  # #2155: legacy Home file removed
_TODAY_SESSION = ""  # #2155: legacy Home file removed
_TODAY_CHECKLIST = ""  # #2155: legacy Home file removed
_WEEK_PLAN = ""  # #2155: legacy Home file removed
_RTS = ""  # #2155: legacy Home file removed
























def test_sprint138_mock_doc_exists():
    path = _ROOT / "docs/mocks/home-sprint138-checklist.html"
    assert path.is_file(), "docs/mocks/home-sprint138-checklist.html must exist"
