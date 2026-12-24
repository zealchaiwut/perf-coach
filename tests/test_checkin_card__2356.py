"""#2356 Daily check-in card (board 24a). Backend owner of the card view + static contracts. In-process only."""
import re
from datetime import date, timedelta
from pathlib import Path

from backend.services import weight_plan as wp
from backend.services.body_log import seven_day_avg

TODAY = date(2027, 1, 4)
JS = Path("frontend/js/home-v4-checkin.js").read_text()
WEEK = Path("frontend/js/home-v4-week.js").read_text()
HTML = Path("frontend/pages/v2-home.html").read_text()


def rows(n, base=90.4):
    return [(TODAY - timedelta(days=i), base + (i % 3) * 0.2) for i in range(n)]


def plan(kind="Hold"):
    ph = [{"kind": "Hold", "start": "2027-01-01", "end": "2027-01-13", "start_kg": 90.0, "target_kg": 90.0, "reason": None},
          {"kind": "Lose", "start": "2027-01-14", "end": "2027-02-07", "start_kg": 90.0, "target_kg": 88.5, "reason": None}]
    if kind == "Lose":
        ph = [{"kind": "Lose", "start": "2027-01-01", "end": "2027-02-07", "start_kg": 90.0, "target_kg": 88.5, "reason": None},
              {"kind": "Hold", "start": "2027-02-08", "end": "2027-02-28", "start_kg": 88.5, "target_kg": 88.5, "reason": None}]
    return {"long_goal_kg": 80.0, "phases": ph, "next_step": {"target_kg": 88.5, "end": "2027-02-07", "kg_done": 0.8, "kg_to_go": 1.1}}


# AC: plan title for Hold and Lose; phase bar with marker for today
def test_hold_title_and_marker():
    v = wp.card_view(plan("Hold"), rows(10), TODAY, seven_day_avg)
    assert v["title"] == "Hold at about 90 kg"
    assert v["subtitle"].startswith("Until 13 Jan")
    assert [p["kind"] for p in v["phases"]] == ["Hold", "Lose"] and v["phases"][0]["now"]
    assert 0 <= v["marker_pct"] <= 100


def test_lose_title_next_step():
    v = wp.card_view(plan("Lose"), rows(10), TODAY, seven_day_avg)
    assert v["title"] == "Next step: 88.5 kg by 7 Feb"
    assert v["subtitle"] == "0.8 of 1.9 kg done · 1.1 kg to go"


# AC: 14-day chart: dots for days, line = 7-day average, band = target
def test_chart_dots_line_band():
    v = wp.card_view(plan(), rows(12), TODAY, seven_day_avg)
    c = v["chart"]
    assert not v["few_weights"] and len(c["dots"]) == 12 and c["line"] and c["band"]
    assert all(0 <= d["x"] <= wp.CHART_W for d in c["dots"])


# AC: fewer than 3 weights in 14 days -> dots + ask for more, no chart
def test_few_weights_has_no_chart():
    v = wp.card_view(plan(), rows(2), TODAY, seven_day_avg)
    assert v["few_weights"] and v["weights_in_14"] == 2
    assert len(v["chart"]["dots"]) == 2 and v["chart"]["line"] == [] and v["chart"]["band"] == []
    v0 = wp.card_view(plan(), [(TODAY - timedelta(days=30), 90.0)], TODAY, seven_day_avg)
    assert v0["few_weights"] and v0["weights_in_14"] == 0 and v0["chart"] is None


# AC: no plan -> no title, chart still works
def test_no_plan():
    v = wp.card_view(None, rows(8), TODAY, seven_day_avg)
    assert v["title"] is None and v["phases"] == [] and v["chart"]["dots"]


# AC: edit plan shows the date the goal will be reached
def test_goal_reach_date():
    p = {"long_goal_kg": 88.5, "phases": plan("Lose")["phases"]}
    assert wp.goal_reach_date(p) == "2027-02-07"
    assert wp.goal_reach_date({"long_goal_kg": 70.0, "phases": plan("Lose")["phases"]}) is None


# AC: static contracts on the card JS
def test_js_contract():
    assert "data-ck-tile" in JS and "data-ck-plan-edit" in JS and "card_view" in JS
    assert "/api/body-log" in JS and "/api/weight-targets/" in JS
    assert not re.search(r"Math\.(round|floor|ceil)|\b(alert|confirm|prompt)\(", JS)
    assert "reach_labels" in JS and "few_weights" in JS and "weekly_due" in JS


# AC: 0.1 kg step buttons, save on Enter / blur / 1 s after last tap
def test_weight_stepper_and_timers():
    assert "data-ck-step" in JS and "1000" in JS and "0.1" in JS and "Saved" in JS


# AC: steps hidden without watch data
def test_steps_hidden_without_data():
    assert "steps_label" in JS and "no watch data" not in JS


# AC: This week card drops the weight lines; no red text about weight on Home
def test_week_card_no_weight_lines():
    assert "Weight 7-day avg" not in WEEK and "data-weight-guard" not in WEEK and "data-wg-status" not in WEEK
    assert "Too slow" not in WEEK
    css = Path("frontend/css/home-v4-checkin.css").read_text()
    assert not re.search(r"font-size:\s*(\d|10)(\.\d+)?px", css)


def test_page_still_wires_card():
    assert "home-v4-checkin.js" in HTML and 'id="checkin"' in HTML


# AC: phone Home tiles, offline via the outbox, server accepts ticks in the check-in op
def test_phone_tiles_and_sync_op():
    m = Path("frontend/js/m/today.js").read_text()
    assert "data-m-tile" in m and "MSync.enqueue" in m and "ticks" in m
    assert "m-tiles" in Path("frontend/css/m.css").read_text()
    assert '"ticks"' in Path("backend/services/mobile_sync.py").read_text()


# AC: DB test (test user only): tick all four and save a weight with no reload; values are still there after one
import uuid  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402


@pytest.fixture
def test_uid():
    from backend.db import engine

    with engine.begin() as c:
        i = c.execute(text("INSERT INTO users (name, height_cm) VALUES (:n, 180) RETURNING id"),
                      {"n": f"t2356_{uuid.uuid4().hex[:8]}"}).scalar()
    yield i
    with engine.begin() as c:
        c.execute(text("DELETE FROM users WHERE id=:i"), {"i": i})


def test_tick_four_and_save_weight_persist(test_uid, as_user):
    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.utils.time import today_bangkok

    as_user(test_uid)
    c = TestClient(app)
    day = today_bangkok().isoformat()
    url = f"/api/body-log?date={day}"
    first = c.get(url).json()
    keys = [i["key"] for i in first["checklist"]["items"]]
    assert len(keys) == 4
    r = c.patch(url, json={"ticks": {k: True for k in keys}, "weight_kg": 90.4})
    assert r.status_code == 200, r.text
    again = c.get(url).json()  # a reload
    assert all(i["done"] for i in again["checklist"]["items"])
    assert again["weight_kg"] == 90.4
    assert again["card_view"]["done_count"] == 4 and again["card_view"]["item_count"] == 4
    c.patch(url, json={"ticks": {keys[2]: False}})  # second tap clears
    assert not {i["key"]: i for i in c.get(url).json()["checklist"]["items"]}[keys[2]]["done"]
