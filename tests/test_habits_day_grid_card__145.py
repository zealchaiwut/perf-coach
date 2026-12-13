"""
UAT tests for issue #145: Habits Day-Grid card on the home dashboard.
Server under test: http://127.0.0.1:9001
"""
import datetime
import pathlib

import httpx
import pytest
from tests._admin_helpers import admin_cookies as _admin_cookies

BASE = "http://127.0.0.1:9001"
TODAY = datetime.date.today()
TODAY_STR = TODAY.isoformat()

# Monday of the current ISO week
_weekday = TODAY.weekday()  # 0=Monday
MONDAY = TODAY - datetime.timedelta(days=_weekday)
SUNDAY = MONDAY + datetime.timedelta(days=6)
MONDAY_STR = MONDAY.isoformat()
SUNDAY_STR = SUNDAY.isoformat()


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def client():
    with httpx.Client(base_url=BASE, timeout=10) as c:
        yield c


@pytest.fixture(scope="module")
def user_id(client):
    res = client.get("/api/users", cookies=_admin_cookies())
    assert res.status_code == 200
    users = res.json()
    assert len(users) > 0, "No users found; seed the DB first"
    return users[0]["id"]


@pytest.fixture(scope="module")
def habit_id(client, user_id):
    """Create a test habit and tear it down after the module."""
    res = client.post("/api/habits", json={"user_id": user_id, "name": "Test Habit #145"})
    assert res.status_code == 201, f"POST /api/habits failed: {res.status_code} {res.text}"
    hid = res.json()["id"]
    yield hid
    client.delete(f"/api/habits/{hid}")


# ── Static HTML: structure ────────────────────────────────────────────────────

def test_home_html_has_row4():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert 'id="row-4"' in html, "home.html must have id='row-4'"


def test_home_html_row4_desktop_grid():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert "#row-4" in html and "2fr" in html, \
        "#row-4 must use a 2fr grid for the ~2/3 width desktop layout"


def test_home_html_has_habits_css():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert ".habits" in html, "home.html must contain .habits CSS"


def test_home_html_habits_day_cell_css():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert ".habits .day-cell" in html, "home.html must style .habits .day-cell"


def test_home_html_habits_day_cell_done_css():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert ".habits .day-cell.done" in html, \
        "home.html must style .habits .day-cell.done (completed state)"


def test_home_html_habits_today_ring_css():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert ".habits .day-cell.today" in html, \
        "home.html must style .habits .day-cell.today with a visible ring"
    assert "#2b4ca8" in html or "border-color" in html, \
        "today cell must use a blue border-color"


def test_home_html_habits_future_cell_css():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert ".habits .day-cell.future" in html, \
        "home.html must style .habits .day-cell.future"
    assert "opacity" in html, "future cells must use opacity for visual de-emphasis"
    assert "pointer-events" in html, "future cells must set pointer-events: none"


def test_home_html_habits_streak_hdr_desktop_hidden_mobile():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert "streak-hdr" in html, "home.html must define .week-header.streak-hdr"
    assert "display: none" in html or "display:none" in html, \
        "streak header must be hidden on mobile via display:none"


def test_home_html_habits_streak_col_hidden_mobile():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert ".habits .streak-col" in html, "home.html must define .streak-col"


def test_home_html_habits_streak_footer_mobile():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert "habits-streak-footer" in html, \
        "home.html must define .habits-streak-footer for mobile streak badges"


def test_home_html_habits_empty_css():
    html = (pathlib.Path(__file__).parent.parent / "frontend" / "pages" / "home.html").read_text()
    assert "habits-empty" in html, "home.html must define .habits-empty"


# ── Static JS: logic ──────────────────────────────────────────────────────────

def test_home_js_loads_habits_card():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "loadHabitsCard" in js, "home.js must define/call loadHabitsCard"


def test_home_js_fetches_habits_endpoint():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "/api/habits?" in js or "'/api/habits'" in js or '"/api/habits"' in js, \
        "home.js must fetch GET /api/habits"


def test_home_js_fetches_habit_logs_endpoint():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "/api/habits/logs" in js, "home.js must fetch GET /api/habits/logs"


def test_home_js_fetches_habit_stats_endpoint():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "/api/habits/stats" in js, "home.js must fetch GET /api/habits/stats"
    assert "streak" in js, "home.js must read the streak field from stats response"


def test_home_js_post_habit_log():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "POST" in js, "home.js must use POST for creating habit logs"
    assert "/api/habits/logs" in js


def test_home_js_delete_habit_log():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "DELETE" in js, "home.js must use DELETE for removing habit logs"
    assert "/api/habits/logs/" in js, "DELETE must target /api/habits/logs/{log_id}"


def test_home_js_week_header_days():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    for day in ["'M'", '"M"', ">M<", "'T'", '"T"', ">T<", "'W'", '"W"', ">W<",
                "'F'", '"F"', ">F<", "'S'", '"S"', ">S<"]:
        pass
    assert ">M<" in js or "'M'" in js or '"M"' in js, "Week header must include M column"
    assert ">W<" in js or "'W'" in js or '"W"' in js, "Week header must include W column"
    assert ">S<" in js or "'S'" in js or '"S"' in js, "Week header must include S column"
    assert "Streak" in js, "Week header must include Streak column"


def test_home_js_empty_state_message():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "Add a habit to start tracking your week" in js, \
        "home.js must render the zero-habits empty state message"


def test_home_js_empty_state_link_to_habits():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "/habits.html" in js, \
        "Empty state must link to /habits.html"


def test_home_js_future_class_applied():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "future" in js, \
        "home.js must assign the 'future' class to cells beyond today"






def test_home_js_partial_rerender_per_habit():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "refreshHabitRow" in js or "data-habit-row" in js, \
        "home.js must support per-habit row re-render (refreshHabitRow or data-habit-row)"


def test_home_js_streak_days_param():
    js = (pathlib.Path(__file__).parent.parent / "frontend" / "js" / "home.js").read_text()
    assert "days=30" in js, "Streak must be fetched with days=30"




# ── API: GET /api/habits ───────────────────────────────────────────────────────





def test_api_get_habits_excludes_archived(client, user_id):
    """Archived habits must not appear in the active list."""
    res = client.post("/api/habits", json={"user_id": user_id, "name": "Archived Habit #145"})
    assert res.status_code == 201
    hid = res.json()["id"]
    del_res = client.delete(f"/api/habits/{hid}")
    assert del_res.status_code == 204
    habits = client.get(f"/api/habits?user_id={user_id}").json()
    ids = [h["id"] for h in habits]
    assert hid not in ids, "Archived habit must not appear in GET /api/habits"


def test_api_get_habits_invalid_user_id(client):
    res = client.get("/api/habits?user_id=not-a-uuid")
    assert res.status_code == 400


# ── API: GET /api/habits/logs ─────────────────────────────────────────────────

def test_api_get_habit_logs_empty_week(client, user_id):
    res = client.get(
        f"/api/habits/logs?user_id={user_id}&from={MONDAY_STR}&to={SUNDAY_STR}"
    )
    assert res.status_code == 200
    assert isinstance(res.json(), list)






# ── API: POST /api/habits/logs ────────────────────────────────────────────────





# ── API: DELETE /api/habits/logs/{log_id} ─────────────────────────────────────



def test_api_delete_habit_log_missing_returns_404(client):
    import uuid
    fake_id = str(uuid.uuid4())
    res = client.delete(f"/api/habits/logs/{fake_id}")
    assert res.status_code == 404


# ── API: GET /api/habits/stats ─────────────────────────────────────────────────





def test_api_get_habit_stats_zero_streak_no_logs(client, user_id):
    """A brand-new habit with no logs must have streak 0."""
    new_habit = client.post("/api/habits", json={
        "user_id": user_id, "name": "Zero-streak habit #145"
    })
    assert new_habit.status_code == 201
    hid = new_habit.json()["id"]

    stats = client.get(
        f"/api/habits/stats?user_id={user_id}&habit_id={hid}&days=30"
    ).json()
    assert stats["streak"] == 0, "New habit with no logs must have streak 0"

    client.delete(f"/api/habits/{hid}")


# ── Toggle cycle: log → unlog ─────────────────────────────────────────────────

