"""#2376 acceptance: token file + check script (no network, no DB)."""
import subprocess, sys, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts/check_design_tokens.py"


def run(*a):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), *a], capture_output=True, text=True, cwd=ROOT)


def test_passes_on_current_tree():
    r = run()
    assert r.returncode == 0, r.stdout


def test_fails_on_new_hex_and_names_file(tmp_path):
    f = tmp_path / "v2-new.css"
    f.write_text("a { color: #12ab34; }")
    r = run(str(f))
    assert r.returncode == 1 and "v2-new.css" in r.stdout and "#12ab34" in r.stdout


def test_fails_on_off_scale_font_size(tmp_path):
    f = tmp_path / "m-new.css"
    f.write_text("a { font-size: 11.5px; }")
    assert run(str(f)).returncode == 1


def test_token_hex_and_scale_sizes_pass(tmp_path):
    f = tmp_path / "v3-ok.css"
    f.write_text("a { color: #0b1530; font-size: 14px; }")
    assert run(str(f)).returncode == 0


def test_tokens_file_has_scale_and_corners():
    t = (ROOT / "frontend/css/tokens.css").read_text()
    for n in (12, 14, 16, 20, 26, 34):
        assert f"--fs-{n}: {n}px" in t
    for n in (4, 8, 12, 16, 24, 32):
        assert f"{n}px" in t
    assert "--r-card: 14px" in t and "--r-control: 10px" in t and "--r-small: 6px" in t
    assert "--c-bad-on-navy" in t and "--c-watch-on-navy" in t


def test_components_page_shows_every_token():
    page = (ROOT / "frontend/pages/v2-components.html").read_text()
    t = (ROOT / "frontend/css/tokens.css").read_text()
    for name in re.findall(r"--((?:fs|sp|r|c)-[a-z0-9-]+):", t):
        assert f"--{name}" in page, name
    assert "Good" in page and "Wrong" in page


def test_allowlist_only_shrinks():
    r = run("--write-allowlist")
    assert r.returncode == 0, r.stdout
    subprocess.run(["git", "checkout", "--", "scripts/design_tokens_allowlist.txt"], cwd=ROOT)
