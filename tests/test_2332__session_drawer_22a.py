"""#2332 session drawer as board 22a: read-only values, one footer, clear AI messages."""
import re
import pytest

from backend.services import refine_session as rs

V = open("frontend/js/lib/session-drawer-view.js").read()
D = open("frontend/js/v2-session-drawer.js").read()
R = open("frontend/js/session-refine.js").read()


# AC: the four AI states come from the backend, with tone and link label
@pytest.mark.parametrize("reason,text,tone,label", [
    ("server_off", "Off on this server", "red", "Settings"),
    ("kill_switch", "Switched off by the admin", "red", None),
    ("user_off", "Off in your plan settings", "amber", "Turn on"),
    ("limit", "No refinements left this week. Resets on Monday.", "amber", None),
])
def test_reason_texts_and_tone(reason, text, tone, label):
    d = rs.availability_dict(reason, 4)
    assert d["message"].startswith(text)
    assert d["tone"] == tone and d["link_label"] == label


def test_available_has_no_tone():
    assert rs.availability_dict(None, 0)["tone"] is None


# AC: read-only drawer
def test_no_inputs_or_save_edits():
    assert "saveEdits" not in D and "S.edits" not in D
    assert 'data-sd-field="duration"' not in V and 'data-sd-field="day"' not in V
    assert "<select" not in V.split("function dayTile")[1].split("function sectionCard")[0] if "function dayTile" in V else True


def test_consult_camera_disabled_unless_done():
    assert "Available after the session is done" in V
    assert re.search(r"function header\(pager, done\)", V)
    assert " disabled" in V.split("function header")[1].split("function tile")[0]


def test_footer_buttons():
    f = V.split("function footer")[1].split("#2168")[0]
    assert "rv-btn--danger" in f and "Skip" in f and "Discard" in f and "Keep" in f and "Done" in f
    assert 'data-sd-act="delete"' not in f
    assert "<a " not in f.split("return '<div class=\"sd-foot\"><span class=\"sd-more\">")[0]


def test_skip_discard_undo_wired():
    assert "/unskip" in D and "restore-drafts" in D and "actionLabel: 'Undo'" in D


def test_sections_sum_and_dedupe_and_changed_note():
    assert "sd-sum" in V and "changed_from" in D and "sd-changed" in V
    assert "function sectionName" in V


def test_ai_alert_roles():
    assert "ds-alert" in R and "role=\"alert\"" in R and "role=\"status\"" in R
    assert "data-sr-retry" in R and "a.tone" in R
    css = open("frontend/css/session-drawer.css").read()
    assert ".ds-alert--red" in css and ".ds-alert--amber" in css


def test_tpl_notice_amber_with_library_link():
    assert "alertBox('amber'" in V.split("function tplNotice")[1].split("function strengthPlanned")[0]


def test_versions_bumped_everywhere():
    for p in ("v2-home", "v2-performance", "v2-training-plan", "v2-training-log"):
        h = open(f"frontend/pages/{p}.html").read()
        assert "v2-session-drawer.js?v=20261223" in h and "session-refine.js?v=20261223" in h


def test_changed_note_and_sum_label():
    from backend.services import session_type as st, plan_vs_done as pvd
    assert st.changed_note("Tempo T1") == "Your threshold ladder stays at T1."
    assert st.changed_note("Easy run") is None and st.changed_note(None) is None
    assert pvd.sections_sum_label([{"minutes": 10}, {"minutes": 40}, {"minutes": 10}]) == "10 + 40 + 10 = 60 min"
    assert pvd.sections_sum_label([{"minutes": 60}]) == ""


def test_section_name_dedupe_is_in_view():
    assert "sectionName(s.name, s.badge" in V


def test_discard_one_draft_roundtrip():
    """Discard one draft and Undo it (restore-drafts), in-process on a test user; other drafts are untouched."""
    import uuid
    from datetime import date
    from sqlalchemy.orm import Session
    from backend.db import engine
    from backend.models import PlannedSession, User
    from backend.services import week_draft as wd
    with Session(engine) as db:
        u = User(name=f"t2332-{uuid.uuid4().hex[:8]}")
        db.add(u); db.flush()
        try:
            d1 = PlannedSession(user_id=u.id, planned_date=date(2026, 12, 22), session_type="strength", name="A", plan_source="draft", status="draft")
            d2 = PlannedSession(user_id=u.id, planned_date=date(2026, 12, 24), session_type="run", name="B", plan_source="draft", status="draft")
            kept = PlannedSession(user_id=u.id, planned_date=date(2026, 12, 23), session_type="run", name="K", plan_source="user", status="planned")
            db.add_all([d1, d2, kept]); db.flush()
            assert wd.discard_one_draft(db, u.id, kept.id) is None          # kept sessions are not discardable here
            assert wd.discard_one_draft(db, uuid.uuid4(), d1.id) is None    # nor another user's
            snap = wd.discard_one_draft(db, u.id, d1.id)
            assert snap["name"] == "A" and db.get(PlannedSession, d1.id) is None and db.get(PlannedSession, d2.id) is not None
            assert wd.restore_week_drafts(db, u.id, date(2026, 12, 21), [snap]) == 1
            assert db.get(PlannedSession, d1.id).name == "A"
        finally:
            db.rollback()
