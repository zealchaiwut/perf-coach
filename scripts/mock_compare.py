#!/usr/bin/env python3
"""Compare v3 mocks with live pages at 1440 and 390 px.

Usage:
  .venv/bin/python scripts/mock_compare.py [--base http://127.0.0.1:9001]

Saves side-by-side PNGs to docs/revamp/qa/<date>/<screen>.png.
Fails if the page console errors or visible text matches Loading…, undefined,
NaN, null, None, an ISO date, or a snake_case key.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCREENS = [
    ("home", "docs/revamp/mocks/v3/Home.dc.html", "/v2/home"),
    ("season", "docs/revamp/mocks/v3/Season.dc.html", "/v2/performance?tab=season"),
    ("status", "docs/revamp/mocks/v3/Status.dc.html", "/v2/performance?tab=status"),
    ("week", "docs/revamp/mocks/v3/TrainingWeek.dc.html", "/v2/training/plan"),
    ("editor", "docs/revamp/mocks/v3/SessionEditor.dc.html", "/v2/training/plan"),
    ("log", "docs/revamp/mocks/v3/TrainingLog.dc.html", "/v2/training/log"),
    ("run-drawer", "docs/revamp/mocks/v3/RunDetail.dc.html", "/v2/training/log"),
    ("trends", "docs/revamp/mocks/v3/Trends.dc.html", "/v2/training/trends"),
    ("settings", "docs/revamp/mocks/v3/Settings.dc.html", "/v2/settings"),
    ("phone-week", "docs/revamp/mocks/v3/Android.dc.html", "/m/week"),
    ("phone-gym", "docs/revamp/mocks/v3/Android.dc.html", "/m/gym"),
    ("phone-log", "docs/revamp/mocks/v3/Android.dc.html", "/m/log"),
    ("phone-body", "docs/revamp/mocks/v3/Android.dc.html", "/m/body"),
]
WIDTHS = (1440, 390)
BAD = re.compile(
    r"Loading…|Loading\.\.\.|undefined|\bNaN\b|\bnull\b|\bNone\b|"
    r"\b\d{4}-\d{2}-\d{2}\b|\b[a-z]+_[a-z0-9_]+\b"
)


def _out_dir() -> Path:
    return ROOT / "docs" / "revamp" / "qa" / dt.date.today().isoformat()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:9001")
    args = parser.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed. pip install playwright && playwright install chromium", file=sys.stderr)
        return 1

    out = _out_dir()
    out.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, mock_rel, route in SCREENS:
            mock_path = ROOT / mock_rel
            shots = []
            for width in WIDTHS:
                height = 844 if width == 390 else 1100
                ctx = browser.new_context(viewport={"width": width, "height": height})
                page = ctx.new_page()
                console_errors: list[str] = []
                page.on(
                    "console",
                    lambda msg, bucket=console_errors: bucket.append(msg.text)
                    if msg.type == "error"
                    else None,
                )
                if mock_path.exists():
                    page.goto(mock_path.as_uri(), wait_until="domcontentloaded", timeout=20000)
                    page.wait_for_timeout(400)
                    mock_png = out / f"{name}-mock-{width}.png"
                    page.screenshot(path=str(mock_png), full_page=True)
                    shots.append(mock_png)
                page.goto(args.base + route, wait_until="domcontentloaded", timeout=20000)
                page.wait_for_timeout(1200)
                live_png = out / f"{name}-page-{width}.png"
                page.screenshot(path=str(live_png), full_page=True)
                shots.append(live_png)
                body = page.inner_text("body") if page.query_selector("body") else ""
                if console_errors:
                    failures.append(f"{name}@{width} console: {console_errors[:3]}")
                hit = BAD.search(body or "")
                if hit:
                    failures.append(f"{name}@{width} text: {hit.group(0)!r}")
                ctx.close()
            # Side-by-side is the pair of files; stitch if Pillow is present.
            try:
                from PIL import Image

                imgs = [Image.open(p) for p in shots if p.exists()]
                if imgs:
                    h = max(im.height for im in imgs)
                    w = sum(im.width for im in imgs)
                    canvas = Image.new("RGB", (w, h), (255, 255, 255))
                    x = 0
                    for im in imgs:
                        canvas.paste(im, (x, 0))
                        x += im.width
                    canvas.save(out / f"{name}.png")
            except Exception:
                pass
        browser.close()

    (out / "index.txt").write_text("\n".join(failures) + ("\n" if failures else "ok\n"), encoding="utf-8")
    print("Wrote", out)
    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
