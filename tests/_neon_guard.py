"""Neon guard (#2207): never let the test session touch a neon.tech host
unless ALLOW_NEON_TESTS=1. Pure functions, no connections are ever opened."""
import os
import re
from urllib.parse import urlsplit

DB_URL_VARS = ("DATABASE_URL", "DATABASE_URL_UAT", "DATABASE_URL_PRD", "TEST_DATABASE_URL")

# Markers meaning a test file reaches a real database (not just a live HTTP server).
DB_MARKERS = (
    "DATABASE_URL_UAT", "DATABASE_URL_PRD", "_uat_engine",
    "from backend.db import", "Session(engine)", "backend.db.engine",
)
DESTRUCTIVE_RE = re.compile(r"DROP\s+SCHEMA|DROP\s+TABLE|drop_all|create_all", re.I)


def neon_hosts(env=None) -> list[str]:
    env = os.environ if env is None else env
    found = []
    for var in DB_URL_VARS:
        val = env.get(var)
        if not val:
            continue
        try:
            host = (urlsplit(val).hostname or "").lower()
        except ValueError:
            continue
        if host.endswith("neon.tech"):
            found.append(host)
    return found


def guard_active(env=None) -> bool:
    env = os.environ if env is None else env
    return env.get("ALLOW_NEON_TESTS") != "1" and bool(neon_hosts(env))


def needs_db(source: str) -> bool:
    return any(m in source for m in DB_MARKERS)


def is_destructive(source: str) -> bool:
    return bool(DESTRUCTIVE_RE.search(source))


def skip_reason(source: str, env=None) -> str:
    kind = "destructive (create_all/drop_all/DROP) " if is_destructive(source) else ""
    hosts = ", ".join(sorted(set(neon_hosts(env))))
    return (f"{kind}live-Postgres test skipped: a neon.tech host ({hosts}) is configured "
            "and ALLOW_NEON_TESTS is not 1. Use TEST_DATABASE_URL against a local "
            "Postgres — see docs/testing-without-neon.md")
