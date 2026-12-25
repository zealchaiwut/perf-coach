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
SVG_FS = re.compile(r"""font-size\s*=\s*\\?["']?\s*([0-9.]+)(px)?""")
SIZES_OK = {"12px", "14px", "16px", "20px", "26px", "34px"}


def allowed_hex() -> set[str]:
    return {h.lower() for h in HEX.findall(TOKENS.read_text())}


def in_scope_files() -> list[str]:
    return sorted(str(p.relative_to(ROOT)) for p in (ROOT / "frontend").rglob("*")
                  if p.is_file() and SCOPE.match(str(p.relative_to(ROOT))))


def violations(rel: str, ok_hex: set[str], text: str | None = None) -> Counter:
    if text is None:
        path = Path(rel) if Path(rel).is_absolute() else ROOT / rel
        text = path.read_text(errors="ignore")
    c: Counter = Counter()
    for num, _px in SVG_FS.findall(text):  # SVG attribute font-size="9" (#2420)
        if num + "px" not in SIZES_OK:
            c["fs:" + num + "px"] += 1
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


def added_lines(base: str) -> dict[str, str]:
    """Lines added vs `base` per file (git diff -U0), keyed by repo-relative path."""
    import subprocess
    out = ""
    for args in (["diff", "-U0", "--no-color", base + "...HEAD"], ["diff", "-U0", "--no-color", "HEAD"]):
        out += subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout
    res: dict[str, list[str]] = {}
    cur = None
    for line in out.splitlines():
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else None
        elif cur and line.startswith("+"):
            res.setdefault(cur, []).append(line[1:])
    return {f: "\n".join(v) for f, v in res.items()}


def main(argv: list[str]) -> int:
    ok_hex = allowed_hex()
    if "--diff" in argv:  # added lines may not introduce ANY violation; allowlist ignored
        i = argv.index("--diff")
        base = argv[i + 1] if i + 1 < len(argv) else "origin/sprint/sprint-197"
        bad = []
        for rel, text in added_lines(base).items():
            if SCOPE.match(rel):
                for v, n in violations(rel, ok_hex, text).items():
                    bad.append(f"{rel}: added line introduces {v} x{n} outside the tokens")
        for b in bad:
            print(b)
        return 1 if bad else 0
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
