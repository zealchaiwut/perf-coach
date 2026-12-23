"""Stamp every local /js and /css reference in frontend/pages/*.html with ?v=<content hash> (#2338).

One helper owns the version string: the first 8 hex chars of the file's sha1.
Run after changing any JS/CSS (after scripts/build_home_bundle.py). `--check` exits 1 on drift.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
REF = re.compile(r'((?:src|href)=")(/(?:js|css)/[^"?]+)(?:\?v=[^"]*)?(")')


def content_version(rel: str) -> str | None:
    f = FRONTEND / rel.lstrip("/")
    return hashlib.sha1(f.read_bytes()).hexdigest()[:8] if f.is_file() else None


def stamp(text: str) -> str:
    def sub(m):
        v = content_version(m.group(2))
        return m.group(0) if v is None else f"{m.group(1)}{m.group(2)}?v={v}{m.group(3)}"

    return REF.sub(sub, text)


def pages() -> list[Path]:
    return sorted((FRONTEND / "pages").glob("*.html"))


def main() -> int:
    drift = 0
    for p in pages():
        old = p.read_text(encoding="utf-8")
        new = stamp(old)
        if new != old:
            drift += 1
            if "--check" not in sys.argv:
                p.write_text(new, encoding="utf-8")
    print(f"{drift} page(s) {'drifted' if '--check' in sys.argv else 'updated'}")
    return 1 if drift and "--check" in sys.argv else 0


if __name__ == "__main__":
    raise SystemExit(main())
