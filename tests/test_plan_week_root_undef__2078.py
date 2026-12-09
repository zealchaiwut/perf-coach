"""Issue #2078 — week board `root` ReferenceError, no-undef lint, plain section errors."""
import pathlib
import re
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
BOARD = (ROOT / "frontend/js/v2-plan-week-board.js").read_text()
PLAN = (ROOT / "frontend/js/v2-training-plan.js").read_text()


def test_board_has_no_free_root_reference():
    assert not re.search(r"(?<![\w.$])root\.querySelector", BOARD.split("var root = document;")[0])


def test_section_error_plain_message_and_console():
    body = PLAN.split("function sectionError(")[1].split("function readOkJson")[0]
    assert "console.error" in body
    assert "This section could not load" in body


def test_eslint_config_enables_no_undef():
    cfg = (ROOT / "eslint.config.js").read_text()
    assert '"no-undef": "error"' in cfg


def test_playwright_smoke_exists():
    spec = (ROOT / "tests/e2e/training-plan-smoke.spec.js").read_text()
    assert "/v2/training/plan" in spec and "could not load" in spec


@pytest.mark.skipif(shutil.which("npx") is None, reason="npx unavailable")
def test_eslint_passes():
    r = subprocess.run(["npx", "--yes", "eslint@9", "frontend/js"], cwd=ROOT,
                       capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout[-2000:]
