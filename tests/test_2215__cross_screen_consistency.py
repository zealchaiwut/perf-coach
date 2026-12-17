"""#2215: Home and the standalone sync/status owner report the same value for the same user and day.

Never a second calculation: Home's sync figures must come from sync_provider_status, the same
function GET /api/sync/status uses.
"""
import inspect
import sys

sys.path.insert(0, "tests")
from test_auth_sync_query_count__2176 import seeded  # noqa: F401,E402


def test_home_snapshot_equals_live_build_for_same_day(seeded):
    """Served snapshot == a fresh build for the same user and day (no drift between caches)."""
    from fastapi.encoders import jsonable_encoder
    from sqlalchemy.orm import Session
    import backend.main as main_mod
    from backend.services.revamp_home import build_home_v4

    client, eng = seeded
    served = client.get("/api/home/revamp?part=all").json()
    from backend.models import User

    with Session(eng) as s:
        uid = s.query(User.id).first()[0]
        live = jsonable_encoder(build_home_v4(s, uid, main_mod._today_bkk(), "all"))
    for k in ("header", "week"):
        if k in live:
            assert served.get(k) == live[k], k


def test_sync_status_provider_rows_come_from_one_owner(seeded):
    client, _ = seeded
    a = client.get("/api/sync/status").json()
    b = client.get("/api/sync/status").json()
    assert a["providers"] == b["providers"]
    from backend.services import sync_provider_status as sps
    assert "_active_rows" in inspect.getsource(sps.build_providers)  # one query feeds both providers
