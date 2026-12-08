#!/usr/bin/env python3
"""Site-wide UI QA: open every revamp page with Playwright and fail on bad output.

Usage (server must already be running)::

    UI_QA_USER=uxmock UI_QA_PASSWORD=... python scripts/ui_qa.py
    make ui-qa

Env: UI_QA_BASE_URL (default http://127.0.0.1:9001), UI_QA_USER (default
``uxmock``, see scripts/seed_mock_user.py), UI_QA_PASSWORD.
Screenshots go to docs/revamp/qa/<date>/. Exit code 1 if any check fails.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PAGES = [
    "/v2/home", "/v2/training/log", "/v2/training/plan", "/v2/training/trends",
    "/v2/performance?tab=season", "/v2/performance?tab=status", "/v2/settings",
    "/m/today", "/m/gym", "/m/log", "/m/body",
]
VIEWPORTS = {"1440": (1440, 900), "390": (390, 844)}
MIN_FONT_PX = 11.0
MIN_CONTRAST = 4.5
LOADING_WAIT_MS = 3000

BAD_TOKEN_RE = re.compile(r"\b(undefined|NaN|null|None)\b")
ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
US_DATE_RE = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")
SNAKE_RE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")
LOADING_RE = re.compile(r"Loading[….]")

# Collects visible text nodes with computed size, colour and effective background.
COLLECT_JS = r"""
() => {
  const out = [];
  const parse = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(',').map(s => parseFloat(s)); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const bgOf = el => { for (let e = el; e; e = e.parentElement) {
      const c = parse(getComputedStyle(e).backgroundColor); if (c && c[3] > 0.95) return c.slice(0, 3); }
    // No opaque ancestor: the page paints a gradient on body/html; use its stops.
    for (const e of [document.body, document.documentElement]) {
      const g = getComputedStyle(e).backgroundImage;
      const cs = (g.match(/rgba?\([^)]+\)/g) || []).map(parse).filter(c => c && c[3] > 0.95).map(c => c.slice(0, 3));
      if (cs.length) return cs;
    }
    return [255, 255, 255]; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode());) {
    const t = n.nodeValue.trim(); if (!t) continue;
    const el = n.parentElement; if (!el || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(el.tagName)) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) continue;
    const r = el.getBoundingClientRect(); if (r.width === 0 || r.height === 0) continue;
    const fg = parse(cs.color); if (!fg) continue;
    out.push({text: t, size: parseFloat(cs.fontSize), fg: fg.slice(0, 3), bg: bgOf(el),
              tag: el.tagName.toLowerCase() + (el.id ? '#' + el.id : '')});
  }
  return out;
}
"""


def _lin(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb) -> float:
    r, g, b = (_lin(x) for x in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg, bg) -> float:
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def check_items(items: list[dict]) -> list[str]:
    """Pure check over collected text items; returns human-readable failures."""
    fails: list[str] = []
    for it in items:
        t = it["text"]
        snippet = t[:60]
        if LOADING_RE.search(t):
            fails.append(f"loading text still visible: {snippet!r}")
        if BAD_TOKEN_RE.search(t):
            fails.append(f"raw value in text: {snippet!r}")
        if ISO_DATE_RE.search(t):
            fails.append(f"ISO date in text: {snippet!r}")
        if US_DATE_RE.search(t):
            fails.append(f"US date in text: {snippet!r}")
        if SNAKE_RE.search(t):
            fails.append(f"snake_case in text: {snippet!r}")
        if it["size"] < MIN_FONT_PX:
            fails.append(f"text {it['size']:.1f}px < {MIN_FONT_PX:.0f}px: {snippet!r} ({it['tag']})")
        bgs = it["bg"] if isinstance(it["bg"][0], (list, tuple)) else [it["bg"]]
        cr = min(contrast_ratio(it["fg"], b) for b in bgs)
        if cr < MIN_CONTRAST:
            fails.append(f"contrast {cr:.2f}:1 < {MIN_CONTRAST}:1: {snippet!r} ({it['tag']})")
    return fails


def run(base: str, user: str, password: str, outdir: Path) -> int:
    from playwright.sync_api import sync_playwright

    outdir.mkdir(parents=True, exist_ok=True)
    total = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for label, (w, h) in VIEWPORTS.items():
            ctx = browser.new_context(viewport={"width": w, "height": h})
            login = ctx.request.post(f"{base}/api/auth/login", data={"username": user, "password": password})
            if not login.ok:
                print(f"FATAL login failed ({login.status}) for {user!r}")
                return 2
            for path in PAGES:
                page = ctx.new_page()
                errors: list[str] = []
                page.on("console", lambda m, e=errors: m.type == "error" and e.append(m.text))
                page.on("pageerror", lambda x, e=errors: e.append(str(x)))
                page.goto(base + path, wait_until="networkidle")
                page.wait_for_timeout(LOADING_WAIT_MS)
                slug = re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-")
                page.screenshot(path=str(outdir / f"{slug}-{label}.png"), full_page=True)
                fails = [f"console error: {e[:120]}" for e in errors]
                fails += check_items(page.evaluate(COLLECT_JS))
                for f in dict.fromkeys(fails):
                    print(f"FAIL [{label}px {path}] {f}")
                total += len(set(fails))
                page.close()
            ctx.close()
        browser.close()
    print(f"ui-qa: {total} failure(s); screenshots in {outdir}")
    return 1 if total else 0


def main() -> int:
    base = os.environ.get("UI_QA_BASE_URL", "http://127.0.0.1:9001").rstrip("/")
    user = os.environ.get("UI_QA_USER", "uxmock")
    password = os.environ.get("UI_QA_PASSWORD", "")
    outdir = ROOT / "docs" / "revamp" / "qa" / _dt.date.today().isoformat()
    return run(base, user, password, outdir)


if __name__ == "__main__":
    sys.exit(main())
