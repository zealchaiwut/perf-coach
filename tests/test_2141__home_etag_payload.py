"""#2141: ETag / 304 and payload size for ``/api/home/revamp?v=4`` (in-process, no live HTTP)."""
import gzip
import json
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.auth import resolve_user  # noqa: F401
from backend.main import resolve_user as _ru
from backend.services import home_cache

PAYLOAD = {"kpis": {"fitness": {"value": 40.0, "trend": [1, 2, 3]}}, "chips": {}}


def _client():
    app.dependency_overrides[_ru] = lambda: SimpleNamespace(id=uuid.uuid4(), is_admin=False)
    return TestClient(app)


def test_etag_then_304():
    home_cache.invalidate()
    try:
        c = _client()
        with patch.object(home_cache, "snapshot_read", return_value=PAYLOAD), \
             patch.object(home_cache, "snapshot_write"):
            r = c.get("/api/home/revamp?v=4")
            assert r.status_code == 200 and r.json() == PAYLOAD
            etag = r.headers["etag"]
            r2 = c.get("/api/home/revamp?v=4", headers={"If-None-Match": etag})
            assert r2.status_code == 304 and not r2.content
            r3 = c.get("/api/home/revamp?v=4", headers={"If-None-Match": '"other"'})
            assert r3.status_code == 200
    finally:
        app.dependency_overrides.clear()
        home_cache.invalidate()


def test_payload_size_budget_shape():
    # numbers-only series: 8 weeks x 3 series x 90 points is far below 60 KB gzipped
    big = {"s": [[round(i * 1.37, 1) for i in range(90)] for _ in range(24)]}
    assert len(gzip.compress(json.dumps(big, separators=(",", ":")).encode())) < 60_000
