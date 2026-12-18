"""#2175: Home fast + slow requests start together (JS behaviour via node, no live HTTP)."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_parallel_parts_behaviour():
    r = subprocess.run(["node", "tests/frontend/home-v4-parallel-2175.test.mjs"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_cache_buster_bumped():
    html = (ROOT / "frontend/pages/v2-home.html").read_text()
    assert re.search(r"home-v4\.js\?v=20261218r", html)
