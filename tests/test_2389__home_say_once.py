"""#2389 Home: say each thing once. In-process only."""
from datetime import date
from pathlib import Path

from backend.services import revamp_home as rh
from backend.services.home_kpi_lines import kpi_lines, week_strip_payload

ROOT = Path(__file__).resolve().parents[1]


def _splits(goal_sec, km, pace):
    return [{**x, "label": rh.format_race_time(x["split_sec"])} for x in rh.race_goal_splits(goal_sec, km, pace)]


def test_even_pace_gives_one_line():  # AC goal splits
    sp = _splits(1920 * 2, 10.0, 384)
    assert rh._v4_splits_line(sp, "6:24") == "6:24 /km · 32:00 every 5 km"


def test_table_only_when_splits_differ():  # AC goal splits
    assert rh._v4_splits_line(_splits(16200, 42.195, 384), "6:24") is None  # short last part
    uneven = [{"km": 5.0, "split_sec": 1900, "label": "31:40"}, {"km": 5.0, "split_sec": 1940, "label": "32:20"}]
    assert rh._v4_splits_line(uneven, "6:24") is None  # pacing plan / start cap


def test_race_tile_does_not_repeat_goal_and_estimate():  # AC race
    k = {"race": {"priority": "A", "goal_label": "4:30:00", "estimate": {"est_sec": 16595}, "days_to_race": 66}}
    sub = kpi_lines(k)["race"]["sub"]
    assert "4:30:00" not in sub and "est" not in sub


def test_weight_only_in_checkin_card():  # AC weight
    shell = (ROOT / "frontend/js/home-v4.js").read_text()
    assert "Weight" not in shell.split("function kpiCards")[1].split("function chip")[0]
    days = (ROOT / "frontend/js/home-v4-days.js").read_text()
    assert '" kg"' not in days.split("function sumText")[1].split("\n")[0]


def test_race_card_has_no_repeated_race_name_or_season_strip():
    js = (ROOT / "frontend/js/home-v4-race.js").read_text()
    assert "checklist(r) + season(r)" not in js and "Next step:" not in js


def test_order_today_first_then_week_then_race():  # AC order
    html = (ROOT / "frontend/pages/v2-home.html").read_text()
    ids = ["your-days", "checkin", 'id="week"', "next-race", 'id="signal"', 'id="trend"']
    pos = [html.index(i if i.startswith("id=") else f'id="{i}"') for i in ids]
    assert pos == sorted(pos)


def _days(drafts=True):
    days = [{"date": f"2026-12-{21 + i}", "items": []} for i in range(7)]
    days[3]["items"] = [{"id": "w1", "kind": "strength", "name": "Strength A", "status": "planned", "date": "2026-12-24"}]
    days[5]["items"] = [{"id": "p2", "kind": "run", "name": "Easy", "status": "planned", "date": "2026-12-26"}]
    dr = [{"id": "d1", "date": "2026-12-24", "kind": "run", "name": "Threshold", "status": "draft"},
          {"id": "d2", "date": "2026-12-25", "kind": "run", "name": "Long", "status": "draft"}] if drafts else []
    return {"week_start": "2026-12-21", "days": days, "drafts": dr, "totals": {}, "view": {}}


def test_your_days_and_this_week_list_the_same_sessions(monkeypatch):  # AC same list, draft included
    board = _days()
    monkeypatch.setattr(rh, "build_today_hero", lambda *a, **k: {"state": "planned"})
    monkeypatch.setattr(rh, "build_today_view", lambda *a, **k: {"state": "planned"})
    monkeypatch.setattr(rh, "_v4_race_of", lambda *a, **k: None)
    today = date(2026, 12, 24)
    yd = rh._v4_your_days(None, None, board, [], today, {"days": [], "drafts": []})
    mine = set()
    for g in yd["groups"]:
        for it in g.get("items") or []:
            mine.add((it["date"], it["name"], it["status"] == "draft" or it.get("state") == "draft"))
        for d in g.get("days") or []:
            for it in d["items"]:
                mine.add((it["date"], it["name"], it["status"] == "draft" or it.get("state") == "draft"))
    strip = week_strip_payload(board, today)
    theirs = {(s["date"], s["name"], bool(s["draft"])) for d in strip["days"] for s in d["sessions"]}
    assert ("2026-12-24", "Threshold", True) in mine  # today's draft shows beside the planned session
    assert theirs <= mine
    assert len(theirs) == 4


def test_checkin_live_sync_does_not_repeat_weight_in_days_line():
    """The live sync in home-v4-checkin.js must not write the weight into the Your days line (check-in card owns it)."""
    from pathlib import Path
    src = Path("frontend/js/home-v4-checkin.js").read_text()
    line = [l for l in src.splitlines() if "sm.textContent" in l][0]
    assert "weight_kg" not in line
    assert "weight_kg" not in Path("frontend/js/home-v4-days.js").read_text().split("function sumText")[1].split("\n")[0]
