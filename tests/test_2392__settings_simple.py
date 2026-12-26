"""#2392 Settings: six sections, one Save bar per section, plain words, nothing lost from the old page.

Static contracts + in-process TestClient (a throwaway local Postgres for the DB tests; no live HTTP)."""
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.services import settings_overview as so
from backend.services.cp_staleness import suggestion_line
from backend.services.device_sessions import device_display_name
from tests.test_2354__dedupe_fixtures import test_user  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "frontend/pages/v2-settings.html").read_text()
OLD = (ROOT / "frontend/pages/settings.html").read_text()
SECT = (ROOT / "frontend/js/v2-settings-sections.js").read_text()
BAR = (ROOT / "frontend/js/settings-savebar.js").read_text()
NOW = datetime(2026, 12, 26, 3, 0, tzinfo=timezone.utc)  # 10:00 Bangkok


# ── Sections ────────────────────────────────────────────────────────────────
def test_six_sections_in_order():
    nav = HTML.split('aria-label="Settings sections"')[1].split("</nav>")[0]
    labels = re.findall(r'data-section="[a-z]+">([^<]+)<', nav)
    assert labels == ["Profile", "Training", "Connections", "Phone app", "Data", "About"]
    for sid in ("profile", "training", "integrations", "phone", "data", "about"):
        assert f'id="section-{sid}"' in HTML


def test_profile_has_name_email_password_devices():
    prof = HTML.split('id="section-profile"')[1].split('id="section-training"')[0]
    for needle in ('id="profile-display-name"', 'id="profile-email"', "Change password", "Signed-in devices", 'id="profile-devices"'):
        assert needle in prof


def test_training_has_thresholds_zones_tss_zone2_and_plan_link():
    tr = HTML.split('id="section-training"')[1].split('id="section-integrations"')[0]
    for needle in ('id="thresholds-ftp"', 'id="thresholds-hr"', 'id="thresholds-max-hr"', 'id="thresholds-pace"',
                   'id="thresholds-zone2-hr-min"', 'id="device-zones-content"', 'id="v2-settings-tss-method"',
                   'id="profile-zone2-target"', "Open Plan settings", "tab=season&amp;settings=1"):
        assert needle in tr, needle


def test_phone_app_and_data_content():
    ph = HTML.split('id="section-phone"')[1].split('id="section-data"')[0]
    assert "Install" in ph and 'id="phone-devices"' in ph and "Notifications" in ph
    da = HTML.split('id="section-data"')[1].split('id="section-about"')[0]
    assert 'id="data-recalc"' in da and "Recalculate" in da and 'id="dup-body"' in da
    assert da.index("Technical details") < da.index('id="queue-body"') < da.index('id="integration-log"')


def test_old_links_and_dark_bar_gone():
    assert "Classic settings" not in HTML and "legacy=1" not in HTML
    assert not (ROOT / "frontend/js/v2-settings-legacy.js").exists()
    assert "v2-settings-legacy" not in HTML


def test_every_old_setting_exists_or_removed_on_purpose():
    """Every form control on the old /settings page is on the new page, or listed here as removed."""
    removed_on_purpose = {
        "profile-user-id-copy": None,  # still present; guard below
    }
    old_body = OLD[: OLD.index('<script src="/js/user.js')]
    old_ids = set(re.findall(r'<(?:input|select|textarea|button)[^>]*\sid="([^"]+)"', old_body))
    # Personal records: moved to the Season tab long ago (#363); tabs of removed sections.
    removed = {i for i in old_ids if i.startswith("pr-") or i.startswith("tab-")}
    removed |= {"thresholds-save-btn"} - {"thresholds-save-btn"}
    missing = sorted(i for i in old_ids - removed if f'id="{i}"' not in HTML)
    assert missing == [], f"settings on the old page missing from the new one: {missing}"
    del removed_on_purpose


def test_old_page_route_redirects_to_v2():
    from backend.main import _REVAMP_ROUTE_REDIRECTS
    assert _REVAMP_ROUTE_REDIRECTS["/settings"] == "/v2/settings"


# ── Forms: Save bar ───────────────────────────────────────────────────────────
def test_each_editable_section_has_one_save_bar():
    for sid, nxt in (("profile", "training"), ("training", "integrations")):
        block = HTML.split(f'id="section-{sid}"')[1].split(f'id="section-{nxt}"')[0]
        assert block.count("data-savebar ") == 1, sid
        assert "data-savebar hidden" in block  # shown only after a change


def test_save_bar_logic_shows_only_after_change_and_says_saved():
    assert "b.hidden = n === 0" in BAR
    assert '"Saved"' in BAR and "Undo" in HTML
    assert "not saved" in BAR


def test_leaving_with_unsaved_changes_asks_first():
    assert "beforeunload" in BAR and "window.confirm" in BAR
    assert "confirmLeave" in SECT


def test_fields_are_not_full_width():
    css = (ROOT / "frontend/css/v2-settings.css").read_text()
    assert ".settings-section .thresholds-input { flex: 0 0 auto" in css
    assert ".set-w-name { max-width" in css


def test_suggestion_shows_current_value_date_and_why():
    js = (ROOT / "frontend/js/settings-thresholds.js").read_text()
    assert "suggestion_line" in js and "' W suggested. '" in js
    line = suggestion_line({
        "suggested_cp_w": 279, "current_cp_w": 297,
        "suggestion_basis": {"date": "2026-12-20", "avg_power_w": 261, "duration_seconds": 1500}})
    assert line == "From your 25 minute run on 20 Dec at 261 W. Now 297 W."
    assert suggestion_line({"suggested_cp_w": None}) is None


# ── Plain words ───────────────────────────────────────────────────────────────
def test_no_snake_case_outside_technical_details():
    visible = re.sub(r"<script.*?</script>|<!--.*?-->|<style.*?</style>", "", HTML, flags=re.S)
    tech = re.search(r'<details class="set-tech".*?</details>\s*</div>', visible, flags=re.S).group(0)
    visible = visible.replace(tech, "")
    text = re.sub(r"<[^>]+>", " ", visible)
    assert not re.findall(r"\b[a-z]+_[a-z_]+\b", text)


def test_job_words_have_no_underscores_and_group():
    assert all("_" not in w for w in so.JOB_WORDS.values())
    assert so.job_word("some_new_job") == "some new job"
    t0 = NOW
    rows = [
        {"job_type": "daily_coach", "status": "done", "created_at": t0},
        {"job_type": "precompute", "status": "done", "created_at": t0 - timedelta(minutes=2)},
        {"job_type": "strava_sync", "status": "done", "created_at": t0 - timedelta(minutes=5)},
        {"job_type": "strava_sync", "status": "failed", "created_at": t0 - timedelta(hours=6)},
    ]
    g = so.group_jobs(rows, NOW)
    assert len(g) == 2
    assert g[0]["names"] == "Strava, load, coach" and g[0]["status_word"] == "Done" and g[0]["when"] == "today 10:00"
    assert g[1]["status"] == "failed"


def test_data_summary_plain_words():
    ok = so.data_summary(NOW - timedelta(minutes=10), NOW, NOW)
    assert ok["title"] == "Your numbers are up to date" and ok["line"] == "Synced and recalculated today 10:00"
    stale = so.data_summary(NOW, NOW - timedelta(days=2), NOW)
    assert "need a recalculation" in stale["title"] and "recalculated" in stale["line"]
    assert so.data_summary(None, None, NOW)["title"] == "Nothing synced yet"


def test_devices_named_and_generic_labels_say_so():
    assert device_display_name("Phone") == "Phone, name not known"
    assert device_display_name(None) == "Phone, name not known"
    assert device_display_name("Chrome on Mac") == "Chrome on Mac"


def test_connection_states_use_the_four_fixed_words():
    js = (ROOT / "frontend/js/settings-integrations.js").read_text()
    assert "'Up to date'" in js and "'Sign in again'" in js and "'Not connected'" in js
    assert "el.textContent = 'Connected'" not in js


# ── Backend, with a test user on the throwaway database ──────────────────────────
@pytest.fixture
def client(test_user):
    from backend.main import app
    return TestClient(app)


def test_data_endpoint_returns_plain_words_for_test_user(client, test_user):
    r = client.get("/api/settings/data")
    assert r.status_code == 200
    d = r.json()
    assert d["title"] and d["line"] and "pairs" not in d  # no snake_case keys in the words
    assert d["duplicates"]["line"] == "None found"
    assert isinstance(d["jobs"], list)


def test_change_password_needs_the_current_one(client, test_user):
    from backend.auth import hash_password, verify_password
    from backend.db import engine
    from backend.models import User

    with Session(engine) as s:
        s.get(User, test_user).password_hash = hash_password("old-password-1")
        s.commit()
    bad = client.post("/api/auth/change-password", json={"current_password": "nope", "new_password": "new-password-1"})
    assert bad.status_code == 403
    short = client.post("/api/auth/change-password", json={"current_password": "old-password-1", "new_password": "x"})
    assert short.status_code == 422
    ok = client.post("/api/auth/change-password", json={"current_password": "old-password-1", "new_password": "new-password-1"})
    assert ok.status_code == 200
    with Session(engine) as s:
        assert verify_password("new-password-1", s.get(User, test_user).password_hash)


def test_saving_one_value_per_section_persists(client, test_user):
    """Change and save one value in each editable section, then read it back."""
    r = client.patch("/api/user-preferences", json={"display_name": "Test Runner"})
    assert r.status_code == 200
    r = client.patch("/api/user-preferences", json={"ftp_w": 281})
    assert r.status_code == 200
    r = client.patch("/api/user-preferences", json={"tss_method_default": "stryd"})
    assert r.status_code == 200
    row = client.get("/api/user-preferences").json()["row"]
    assert row["display_name"] == "Test Runner" and row["ftp_w"] == 281 and row["tss_method_default"] == "stryd"


def test_devices_90_days_current_flag_rename_signout(client, test_user):
    from backend.db import engine
    from backend.models import DeviceSession
    from backend.services.device_sessions import issue_device_session

    with Session(engine) as s:
        fresh, raw, _ = issue_device_session(s, test_user, label="Chrome on Mac")
        old, _, _ = issue_device_session(s, test_user, label="Phone")
        old.last_seen_at = datetime.now(timezone.utc) - timedelta(days=91)
        s.commit()
        fresh_id = str(fresh.id)
    client.cookies.set("device_session", raw)
    client.cookies.set("csrf-token", "tok")
    client.headers["X-CSRF-Token"] = "tok"
    rows = client.get("/api/mobile/devices").json()["devices"]
    assert [d["id"] for d in rows] == [fresh_id]  # the 91-day-old device is gone, as the page says
    assert rows[0]["is_current"] is True and rows[0]["name"] == "Chrome on Mac"
    assert client.patch(f"/api/mobile/devices/{fresh_id}", json={"label": "Laptop"}).status_code == 200
    assert client.get("/api/mobile/devices").json()["devices"][0]["name"] == "Laptop"
    assert client.delete(f"/api/mobile/devices/{fresh_id}").status_code == 200
    assert client.get("/api/mobile/devices").json()["devices"] == []
    with Session(engine) as s:
        s.query(DeviceSession).filter(DeviceSession.user_id == test_user).delete()
        s.commit()


def test_phone_users_never_see_other_users_devices(client, test_user):
    from backend.db import engine
    from backend.models import User
    from backend.services.device_sessions import issue_device_session

    with Session(engine) as s:
        other = User(name=f"t2392_{uuid.uuid4().hex[:8]}")
        s.add(other); s.commit()
        issue_device_session(s, other.id, label="Other phone"); s.commit()
        oid = other.id
    try:
        assert client.get("/api/mobile/devices").json()["devices"] == []
    finally:
        with Session(engine) as s:
            s.execute(__import__("sqlalchemy").text("DELETE FROM users WHERE id=:u"), {"u": oid}); s.commit()
