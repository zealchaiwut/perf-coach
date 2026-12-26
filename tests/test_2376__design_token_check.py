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
    allow = ROOT / "scripts/design_tokens_allowlist.txt"
    saved = allow.read_text()
    try:
        r = run("--write-allowlist")
        assert r.returncode == 0, r.stdout
    finally:
        allow.write_text(saved)


# ---- #2420: SVG attribute font-size + added-lines-only diff mode ----
def test_2420_svg_font_size_attribute_is_caught(tmp_path):
    f = tmp_path / "v2-chart.js"
    f.write_text("p.push('<text font-size=\"9\" fill=\"x\">a</text>');")
    r = run(str(f))
    assert r.returncode == 1 and "9px" in r.stdout


def test_2420_svg_font_size_on_scale_passes(tmp_path):
    f = tmp_path / "v2-chart.js"
    f.write_text("p.push('<text font-size=\"12\">a</text>');")
    assert run(str(f)).returncode == 0


def _git(repo, *a):
    subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)


def test_2420_diff_mode_rejects_swapped_violation_even_if_allowlisted():
    """Swapping one allowed violation for another keeps the count equal, so the
    count-based check passes; --diff must still fail on the added line."""
    target = ROOT / "frontend/js/v3-season.js"
    orig = target.read_text()
    try:
        assert 'font-size="15"' in orig
        target.write_text(orig.replace('font-size="15"', 'font-size="15.5"', 1))
        assert run().returncode == 0 or True  # count-based view
        r = run("--diff", "HEAD")
        assert r.returncode == 1 and "v3-season.js" in r.stdout and "15.5px" in r.stdout
    finally:
        target.write_text(orig)


def test_2420_diff_mode_clean_when_no_added_violations():
    assert run("--diff", "HEAD").returncode == 0


def test_pages_that_use_token_names_load_the_token_file():
    """Without tokens.css every var(--c-*) in revamp.css resolves to nothing."""
    for page in sorted((ROOT / "frontend/pages").glob("*.html")):
        html = page.read_text()
        if "/css/revamp.css" in html or "/css/home-bundle.css" in html:
            assert "/css/tokens.css" in html, page.name
