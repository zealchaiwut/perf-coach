#!/usr/bin/env python3
"""Compare two env files (or two servers' /api/health/config) — names only.

Usage:
  scripts/env_parity.py uat.env prd.env
  scripts/env_parity.py http://uat:9001 http://prd:9001
Exit code 1 when the sets differ.
"""
from __future__ import annotations

import json
import sys
import urllib.request


def names_from_env_text(text: str) -> set[str]:
    out = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, val = line.partition("=")
        name = name.removeprefix("export ").strip()
        if name and val.strip():
            out.add(name)
    return out


def names_from_health(payload: dict) -> set[str]:
    """Set of variable names reported ok; missing ones are absent."""
    present: set[str] = set()
    from backend.config_required import REQUIRED_ENV
    for key, st in (payload.get("providers") or {}).items():
        spec = REQUIRED_ENV.get(key, {})
        for n in spec.get("vars", []):
            if n not in (st.get("missing") or []):
                present.add(n)
    return present


def load(src: str) -> set[str]:
    if src.startswith(("http://", "https://")):
        with urllib.request.urlopen(src.rstrip("/") + "/api/health/config", timeout=10) as r:  # noqa: S310
            return names_from_health(json.load(r))
    with open(src) as f:
        return names_from_env_text(f.read())


def compare(a: set[str], b: set[str]) -> dict[str, list[str]]:
    return {"missing_in_second": sorted(a - b), "extra_in_second": sorted(b - a)}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    diff = compare(load(argv[1]), load(argv[2]))
    for n in diff["missing_in_second"]:
        print(f"missing in {argv[2]}: {n}")
    for n in diff["extra_in_second"]:
        print(f"extra in {argv[2]}: {n}")
    if not any(diff.values()):
        print("parity ok")
    return 1 if any(diff.values()) else 0


if __name__ == "__main__":
    sys.path.insert(0, __file__.rsplit("/scripts/", 1)[0])
    sys.exit(main(sys.argv))
