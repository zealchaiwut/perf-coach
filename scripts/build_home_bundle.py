"""Build the Home (v2-home.html) JS + CSS bundles.

Concatenates, in page order, every script/stylesheet listed between the
``home-bundle:*:start/end`` markers in frontend/pages/v2-home.html. Source
files are untouched. Writes frontend/js/home-bundle.js (+ .map) and
frontend/css/home-bundle.css. Run: python scripts/build_home_bundle.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "frontend" / "pages" / "v2-home.html"
FRONTEND = ROOT / "frontend"


def block(html: str, kind: str) -> str:
    m = re.search(rf"<!-- home-bundle:{kind}:start -->(.*?)<!-- home-bundle:{kind}:end -->", html, re.S)
    if not m:
        raise SystemExit(f"markers for {kind} missing in {PAGE}")
    return m.group(1)


def sources(kind: str) -> list[str]:
    html = PAGE.read_text(encoding="utf-8")
    pat = r'<script src="(/js/[^"?]+)' if kind == "js" else r'<link rel="stylesheet" href="(/css/[^"?]+)'
    return re.findall(pat, block(html, kind))


def build_js() -> str:
    srcs = sources("js")
    out = []
    for rel in srcs:
        text = (FRONTEND / rel.lstrip("/")).read_text(encoding="utf-8")
        if not text.endswith("\n"):
            text += "\n"
        out.append(f";/* --- {rel} --- */\n" + text)
    smap = {
        "version": 3, "file": "home-bundle.js", "sources": [s.lstrip("/") for s in srcs],
        "sourcesContent": [(FRONTEND / s.lstrip("/")).read_text(encoding="utf-8") for s in srcs],
        "names": [], "mappings": _mappings(srcs),
    }
    (FRONTEND / "js" / "home-bundle.js.map").write_text(json.dumps(smap), encoding="utf-8")
    return "".join(out) + "//# sourceMappingURL=home-bundle.js.map\n"


_B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def _vlq(n: int) -> str:
    n = (-n << 1) | 1 if n < 0 else n << 1
    s = ""
    while True:
        d = n & 31
        n >>= 5
        if n:
            d |= 32
        s += _B64[d]
        if not n:
            return s


def _mappings(srcs: list[str]) -> str:
    """One segment per generated line: [0, srcDelta, lineDelta, 0]."""
    segs = []
    prev_src, prev_line = 0, 0
    for i, rel in enumerate(srcs):
        text = (FRONTEND / rel.lstrip("/")).read_text(encoding="utf-8")
        if not text.endswith("\n"):
            text += "\n"
        n = text.count("\n")
        # header line maps to source line 0, then source line k -> generated k+1
        for k in range(n + 1):
            line = max(k - 1, 0)
            segs.append(_vlq(0) + _vlq(i - prev_src) + _vlq(line - prev_line) + _vlq(0))
            prev_src, prev_line = i, line
    return ";".join(segs)


def build_css() -> str:
    parts = []
    for rel in sources("css"):
        parts.append(f"/* --- {rel} --- */\n" + (FRONTEND / rel.lstrip("/")).read_text(encoding="utf-8").rstrip() + "\n")
    return "".join(parts)


def main() -> None:
    (FRONTEND / "js" / "home-bundle.js").write_text(build_js(), encoding="utf-8")
    (FRONTEND / "css" / "home-bundle.css").write_text(build_css(), encoding="utf-8")
    print("built home-bundle.js, home-bundle.js.map, home-bundle.css")


if __name__ == "__main__":
    main()
