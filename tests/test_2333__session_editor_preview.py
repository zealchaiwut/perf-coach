"""#2333 Preview text from the one owner: sets × reps @ RPE, kg only when entered, totals."""
from backend.services import session_cards as sc


def strength(sets_n=3):
    return {"schema_version": 2, "kind": "strength", "duration_minutes": 45, "sections": [
        {"type": "straight", "name": "Main", "params": {"minutes": 45}, "exercises": [
            {"name": "Back squat", "hint": "last 70 kg × 6", "sets": [{"reps": 5, "rpe": 7.5}] * sets_n},
            {"name": "Plank", "sets": [{"time_s": 40}] * 3},
            {"name": "Bench", "sets": [{"reps": 8, "kg": 60}] * 2}]}]}


def test_rows_show_sets_reps_rpe_seconds_kg_and_last():
    rows = sc.preview(strength())["sections"][0]["rows"]
    assert rows[0] == {"name": "Back squat", "text": "3 × 5 @ RPE 7.5", "last": "last 70 kg × 6"}
    assert rows[1]["text"] == "3 × 40 s"
    assert rows[2]["text"] == "2 × 8 × 60 kg"


def test_sets_3_to_4_changes_row_and_total():
    """AC: editing sets from 3 to 4 changes the preview row and the total before Save."""
    a, b = sc.preview(strength(3), tss=30), sc.preview(strength(4), tss=30)
    assert a["sections"][0]["rows"][0]["text"] == "3 × 5 @ RPE 7.5"
    assert b["sections"][0]["rows"][0]["text"] == "4 × 5 @ RPE 7.5"
    assert a["total"] == "8 sets · 45 min · 30 TSS" and b["total"] == "9 sets · 45 min · 30 TSS"


def test_run_preview_chip_minutes_pace_power_and_total():
    v2 = {"kind": "run", "slot": "easy", "variant": "easy", "sections": [
        {"type": "run_main", "params": {"minutes": 40}}]}
    d = {"sections": [{"chip": "Main · Easy", "minutes": 40.0, "pace_text": "6:30–7:10/km", "power_text": "150–190 W"}], "km": 6.0}
    p = sc.preview(v2, d, 40, 33)
    s = p["sections"][0]
    assert (s["chip"], s["minutes"], s["pace"], s["power"]) == ("Main · Easy", "40 min", "6:30–7:10/km", "150–190 W")
    assert p["total"] == "40 min · 6 km · 33 TSS"


def test_validate_endpoint_returns_preview(as_user):
    import uuid
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.models import User
    from backend.db import engine
    from sqlalchemy.orm import Session
    uid = uuid.uuid4()
    with Session(engine) as db:
        db.add(User(id=uid, name=f"t2333-{uid.hex[:8]}", is_active=True)); db.commit()
    try:
        as_user(uid)
        r = TestClient(app).post("/api/sessions/validate", json={"session": strength(4)})
        assert r.status_code == 200, r.text
        assert r.json()["preview"]["sections"][0]["rows"][0]["text"] == "4 × 5 @ RPE 7.5"
        r = TestClient(app).get("/api/sessions/types")
        assert r.status_code == 200 and r.json()["groups"][0]["group"] == "Run"
    finally:
        with Session(engine) as db:
            db.query(User).filter(User.id == uid).delete(); db.commit()
