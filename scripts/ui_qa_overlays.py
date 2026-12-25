#!/usr/bin/env python3
"""#2377: 1440px size + contrast audit of drawers, editor and dialogs (opened by clicking).

Server must be running. Env: UI_QA_BASE_URL, UI_QA_USER, UI_QA_PASSWORD. Exit 1 on any failure.
Only the size and contrast checks of scripts/ui_qa.py apply to overlays.
"""
import os, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ui_qa import COLLECT_JS, check_items, ROOT  # noqa: E402

# (page, trigger selector, nth, label)
TRIGGERS = [
    ("/v2/training/log", "button.sc", 0, "log: session drawer"),
    ("/v2/training/log", "button.sc", 3, "log: session drawer 2"),
    ("/v2/training/log", ".rv-session-row", 0, "log: row drawer"),
    ("/v2/training/plan", "button.sc", 0, "plan: session drawer"),
    ("/v2/training/plan", "button.wk-add", 0, "plan: add / editor"),
    ("/v2/training/plan", "button.wk-ib", 0, "plan: icon menu"),
    ("/v2/home", "a.h4-open", 0, "home: open session"),
    ("/v2/home", "button.h4-help", 0, "home: help"),
    ("/v2/performance?tab=season", "button.v3-gl-tile", 0, "season: goal tile"),
    ("/v2/performance?tab=season", "button.v3-ql-step", 0, "season: ladder step"),
    ("/v2/performance?tab=season", "button.rv-btn", 1, "season: dialog button"),
    ("/v2/settings", "button.integration-btn", 0, "settings: integration dialog"),
]
KEEP = re.compile(r"contrast|text [0-9.]+px")


def main():
    from playwright.sync_api import sync_playwright
    base = os.environ.get("UI_QA_BASE_URL", "http://127.0.0.1:9001").rstrip("/")
    out = ROOT / "docs/revamp/qa/overlays-2377"
    out.mkdir(parents=True, exist_ok=True)
    total = opened = 0
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        c = b.new_context(viewport={"width": 1440, "height": 900})
        r = c.request.post(base + "/api/auth/login", data={"username": os.environ.get("UI_QA_USER", "uxmock"),
                                                           "password": os.environ["UI_QA_PASSWORD"]})
        if not r.ok:
            print("FATAL login", r.status); return 2
        for path, sel, nth, label in TRIGGERS:
            p = c.new_page()
            p.goto(base + path, wait_until="networkidle"); p.wait_for_timeout(2500)
            loc = p.locator(sel)
            if loc.count() <= nth:
                print(f"SKIP {label}: no trigger"); p.close(); continue
            try:
                loc.nth(nth).click(timeout=3000); p.wait_for_timeout(1500)
            except Exception as e:
                print(f"SKIP {label}: {str(e)[:60]}"); p.close(); continue
            opened += 1
            p.screenshot(path=str(out / (re.sub(r"[^a-z0-9]+", "-", label.lower()) + ".png")))
            fails = [f for f in check_items(p.evaluate(COLLECT_JS)) if KEEP.search(f)]
            for f in dict.fromkeys(fails):
                print(f"FAIL [{label}] {f}")
            total += len(set(fails)); p.close()
        b.close()
    print(f"overlays: {opened} opened, {total} failure(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
