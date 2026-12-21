"""Shared test helper: create tables the SQLite seed skipped (Postgres-only JSONB defaults)."""


def ensure_tables(eng, *names):
    from backend.models import Base

    for n in names:
        t = Base.metadata.tables[n]
        saved = {}
        for c in t.columns:
            if c.server_default is not None and "jsonb" in str(getattr(c.server_default, "arg", "")).lower():
                saved[c] = c.server_default
                c.server_default = None
        try:
            t.create(eng, checkfirst=True)
        finally:
            for c, d in saved.items():
                c.server_default = d
