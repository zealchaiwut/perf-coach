"""Build per-page JS bundles for Week (v2-training-plan) and Log (v2-training-log) (#2380).

Same approach as build_home_bundle.py: concatenate, in page order, every script
listed between ``<name>-bundle:js:start/end`` markers. Sources are untouched.
Writes frontend/js/<name>-bundle.js (+ .map). Run: python scripts/build_page_bundles.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_home_bundle import FRONTEND, _mappings  # noqa: E402

PAGES = {"week": "v2-training-plan.html", "log": "v2-training-log.html", "season": "v2-performance.html"}


def sources(name: str) -> list[str]:
    html = (FRONTEND / "pages" / PAGES[name]).read_text(encoding="utf-8")
    m = re.search(rf"<!-- {name}-bundle:js:start -->(.*?)<!-- {name}-bundle:js:end -->", html, re.S)
    if not m:
        raise SystemExit(f"markers for {name} missing in {PAGES[name]}")
    return re.findall(r'<script src="(/js/[^"?]+)', m.group(1))


def build(name: str) -> None:
    srcs = sources(name)
    out = []
    for rel in srcs:
        text = (FRONTEND / rel.lstrip("/")).read_text(encoding="utf-8")
        if not text.endswith("\n"):
            text += "\n"
        out.append(f";/* --- {rel} --- */\n" + text)
    smap = {
        "version": 3, "file": f"{name}-bundle.js", "sources": [s.lstrip("/") for s in srcs],
        "sourcesContent": [(FRONTEND / s.lstrip("/")).read_text(encoding="utf-8") for s in srcs],
        "names": [], "mappings": _mappings(srcs),
    }
    (FRONTEND / "js" / f"{name}-bundle.js.map").write_text(json.dumps(smap), encoding="utf-8")
    (FRONTEND / "js" / f"{name}-bundle.js").write_text(
        "".join(out) + f"//# sourceMappingURL={name}-bundle.js.map\n", encoding="utf-8")


def main() -> None:
    for name in PAGES:
        build(name)
    print("built", ", ".join(f"{n}-bundle.js" for n in PAGES))


if __name__ == "__main__":
    main()
