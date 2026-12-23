"""#2330 PATCH /api/planned-sessions reclassifies on a sections-only save (needs a database)."""
import uuid
from datetime import date

from tests.test_2330__session_type_change import tempo_t1, with_main


def _mk_row(db, uid, v2):
    from backend.models import PlannedSession
    row = PlannedSession(user_id=uid, planned_date=date(2026, 12, 23), session_type="run",
                         name="20 min tempo", structure=v2, session_v2=v2, plan_source="mine", status="planned")
    db.add(row)
    db.commit()
    return str(row.id)


def test_patch_sections_only_reclassifies(as_user):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.main import app
    from backend.models import PlannedSession, User

    uid = uuid.uuid4()
    with Session(engine) as db:
        db.add(User(id=uid, name=f"t2330-{uid.hex[:8]}", is_active=True))
        db.commit()
        pid = _mk_row(db, uid, tempo_t1())
    try:
        as_user(uid)
        c = TestClient(app)
        r = c.patch(f"/api/planned-sessions/{pid}", json={"session_v2": with_main(tempo_t1(), 40, "easy")})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["changed_from"] == "Tempo T1"
        assert body["session_v2"]["slot"] == "easy" if "session_v2" in body else True
        assert body["structure"]["slot"] == "easy"
        assert body["structure"]["duration_minutes"] == 60
        assert body["duration_minutes"] == 60
        assert "Tempo" not in (body["detail_label"] or "")
    finally:
        with Session(engine) as db:
            db.query(PlannedSession).filter(PlannedSession.user_id == uid).delete()
            db.query(User).filter(User.id == uid).delete()
            db.commit()


