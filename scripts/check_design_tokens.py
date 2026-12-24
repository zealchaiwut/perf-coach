"""Design-token check (#2376). Fails when a v2/v3/m file has a hex colour or font size
outside frontend/css/tokens.css, beyond the shrink-only allowlist
(scripts/design_tokens_allowlist.txt: `file<TAB>value<TAB>count`).

Usage: check_design_tokens.py [files...]   (default: every in-scope file)
       check_design_tokens.py --write-allowlist   (regenerate; only allowed to shrink)
"""
from __future__ import annotations
import re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKENS = ROOT / "frontend/css/tokens.css"
ALLOW = ROOT / "scripts/design_tokens_allowlist.txt"
SCOPE = re.compile(r"^frontend/(css/(revamp|v2-[^/]*|v3[^/]*|m|m-[^/]*|home-[^/]*)\.css|pages/(v2-|m-)[^/]*\.html|js/(v2-|v3-|m-)[^/]*\.js)$")
HEX = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
FS = re.compile(r"font-size\s*:\s*([^;}\"']+)")
SIZES_OK = {"12px", "14px", "16px", "20px", "26px", "34px"}


def allowed_hex() -> set[str]:
    return {h.lower() for h in HEX.findall(TOKENS.read_text())}


def in_scope_files() -> list[str]:
    return sorted(str(p.relative_to(ROOT)) for p in (ROOT / "frontend").rglob("*")
                  if p.is_file() and SCOPE.match(str(p.relative_to(ROOT))))


def violations(rel: str, ok_hex: set[str]) -> Counter:
    path = Path(rel) if Path(rel).is_absolute() else ROOT / rel
    text = path.read_text(errors="ignore")
    c: Counter = Counter()
    if not rel.endswith("tokens.css"):
        for h in HEX.findall(text):
            if h.lower() not in ok_hex:
                c[h.lower()] += 1
    for v in FS.findall(text):
        v = v.strip().lower()
        if v.startswith(("var(", "inherit", "calc(")) or v in SIZES_OK:
            continue
        c["fs:" + v] += 1
    return c


def load_allow() -> Counter:
    c: Counter = Counter()
    if ALLOW.exists():
        for line in ALLOW.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                f, v, n = line.split("\t")
                c[(f, v)] = int(n)
    return c


def main(argv: list[str]) -> int:
    ok_hex = allowed_hex()
    if "--write-allowlist" in argv:
        old = load_allow()
        new: Counter = Counter()
        for rel in in_scope_files():
            for v, n in violations(rel, ok_hex).items():
                new[(rel, v)] = n
        grew = [k for k, n in new.items() if n > old.get(k, 0)] if old else []
        if grew:
            print("allowlist may only shrink; would grow:", grew)
            return 1
        lines = ["# file\tvalue\tcount  - may only get shorter (#2376)"]
        lines += [f"{f}\t{v}\t{n}" for (f, v), n in sorted(new.items())]
        ALLOW.write_text("\n".join(lines) + "\n")
        return 0
    allow = load_allow()
    files = [a for a in argv if not a.startswith("-")] or in_scope_files()
    bad = []
    for rel in files:
        explicit = bool(argv) and Path(rel).is_absolute()
        rel = str(Path(rel).as_posix())
        if explicit:
            if not Path(rel).is_file():
                continue
        elif not (ROOT / rel).is_file() or not SCOPE.match(rel):
            continue
        for v, n in violations(rel, ok_hex).items():
            if n > allow.get((rel, v), 0):
                bad.append(f"{rel}: {v} x{n} (allowed {allow.get((rel, v), 0)}) is outside the tokens")
    for b in bad:
        print(b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
