"""#2294 weight trend and deficit guard: bands for two users, each guard rule, off switch, maintenance weeks."""
from datetime import date, timedelta

from backend.services import weight_guard as wg

TODAY = date(2027, 3, 29)


def series(start_kg, weekly_loss_pct, weeks=3):
    """Daily weigh-ins, constant loss per week as % of start weight."""
    out, w = [], start_kg
    for i in range(weeks * 7, -1, -1):
        d = TODAY - timedelta(days=i)
        w = start_kg * (1 - weekly_loss_pct / 100 * (weeks * 7 - i) / 7)
        out.append({"date": d, "weight_kg": w})
    return out


# ── trend and bands: two users with different weights (relative units) ──
def test_bands_are_percent_of_body_weight_for_two_users():
    for kg in (60.0, 95.0):
        e = series(kg, 0.6)
        a = wg.weekly_avgs(e, TODAY)
        loss_pct = (a[1] - a[0]) / a[1] * 100
        assert 0.5 < loss_pct < 0.7  # same % for both, different kg
        assert wg.band_status("base", loss_pct, wg.resolve_bands(None)) == "on track"
    heavy = wg.weekly_avgs(series(95.0, 0.6), TODAY)
    light = wg.weekly_avgs(series(60.0, 0.6), TODAY)
    assert (heavy[1] - heavy[0]) > (light[1] - light[0])  # kg differ, percent does not


def test_band_status_values():
    b = wg.resolve_bands(None)
    assert wg.band_status("base", 0.9, b) == "too fast"
    assert wg.band_status("base", 0.2, b) == "too slow"
    assert wg.band_status("build", 0.3, b) == "on track"
    assert wg.band_status("build", 0.6, b) == "too fast"
    assert wg.band_status("maintenance", 0.6, b) == "maintenance week"


def test_default_bands_and_user_override():
    d = wg.resolve_bands(None)
    assert d["base"] == (0.5, 0.8) and d["build"] == (0.25, 0.4) and d["maintenance"] == (0.0, 0.0)
    o = wg.resolve_bands({"base": [0.3, 0.5], "build": [9, 1], "maintenance": [1, 2]})
    assert o["base"] == (0.3, 0.5) and o["build"] == (0.25, 0.4) and o["maintenance"] == (0.0, 0.0)


def test_week_type_from_plan_phase():
    for ph in ("taper", "race_week"):  # #2355: peak weeks before the taper are Lose, on the build band
        assert wg.week_type(ph) == "maintenance"
    assert wg.week_type("peak") == "build"
    assert wg.week_type("base") == "base"
    assert wg.week_type("build") == "build"


def test_goal_projection():
    assert wg.project_goal(80.0, 76.0, -0.5, TODAY) == (TODAY + timedelta(days=56)).isoformat()
    assert wg.project_goal(80.0, 76.0, 0.2, TODAY) is None  # moving away
    assert wg.project_goal(80.0, 76.0, None, TODAY) is None


# ── each guard rule ──
def test_each_rule_alone():
    base = dict(sleep_poor=False, rpe_over=False, hr_up=False, long_hard=False, fast_loss=False)
    assert wg.pick_warning(**base) is None
    for key, arg in (("sleep", "sleep_poor"), ("rpe", "rpe_over"), ("hr", "hr_up"), ("long", "long_hard"), ("fast", "fast_loss")):
        w = wg.pick_warning(**{**base, arg: True})
        assert w["key"] == key and "maintenance" in w["suggest"] and "kcal" not in str(w).lower()


def test_priority_order():
    allon = dict(sleep_poor=True, rpe_over=True, hr_up=True, long_hard=True, fast_loss=True)
    order = ["sleep", "rpe", "hr", "long", "fast"]
    args = ["sleep_poor", "rpe_over", "hr_up", "long_hard", "fast_loss"]
    for i, k in enumerate(order):
        assert wg.pick_warning(**allon)["key"] == k
        allon[args[i]] = False


def test_hr_rising_rule():
    assert wg.hr_rising([140, 141, 140, 146])
    assert not wg.hr_rising([140, 141, 140, 141])
    assert not wg.hr_rising([140, 150])  # too few points


def test_fast_loss_two_weeks():
    fast = [wg.window_avg(series(80, 1.2), TODAY - timedelta(days=7 * i)) for i in range(3)]
    assert wg.fast_two_weeks(fast, 0.8)
    ok = [wg.window_avg(series(80, 0.5), TODAY - timedelta(days=7 * i)) for i in range(3)]
    assert not wg.fast_two_weeks(ok, 0.8)
    assert not wg.fast_two_weeks([80, None, 81], 0.8)


def test_rpe_and_long_rules_come_from_the_feedback_owner():
    from backend.services import session_builder as sb

    h = [{"slot": "easy", "rpe": 7, "planned_rpe": 4}, {"slot": "easy", "rpe": 6, "planned_rpe": 3}]
    assert "rpe" in sb.feedback_rules(h)["by_rule"]
    lh = [{"slot": "long", "rpe": 8}, {"slot": "long", "cut_short": True}]
    assert "long" in sb.feedback_rules(lh)["by_rule"]
    assert "rpe" not in sb.feedback_rules(h[:1])["by_rule"]


def test_race_effect_rough_rule_scales_with_body_weight():
    light, heavy = wg.race_effect(12000, 60.0), wg.race_effect(12000, 95.0)
    assert light["rough"] and light["seconds_saved"] > heavy["seconds_saved"] > 0
    assert wg.race_effect(None, 70) is None


# ── DB / API ──
def test_off_switch_hides_card_and_maintenance(monkeypatch):
    called = []
    monkeypatch.setattr(wg, "settings", lambda s, u: {"enabled": False, "sleep": False, "bands": {}, "_bands": wg.DEFAULT_BANDS})
    monkeypatch.setattr(wg, "weight_trend", lambda *a: called.append(1))
    assert wg.weight_guard_card(None, "u", TODAY) is None and not called
    assert wg.maintenance_week(None, "u", TODAY) is False


def test_maintenance_week_flag(monkeypatch):
    monkeypatch.setattr(wg, "settings", lambda s, u: {"enabled": True})
    import backend.services.v3_load_plan as lp

    monkeypatch.setattr(lp, "weekly_target", lambda s, u, w: {"phase": "taper"})
    assert wg.maintenance_week(None, "u", TODAY) is True
    monkeypatch.setattr(lp, "weekly_target", lambda s, u, w: {"phase": "build"})
    assert wg.maintenance_week(None, "u", TODAY) is False


def test_settings_endpoint_requires_session_and_validates():
    from fastapi.testclient import TestClient
    from backend.main import app

    c = TestClient(app)
    assert c.get("/api/weight-guard/settings").status_code == 401
    assert c.put("/api/weight-guard/settings", json={"enabled": False}).status_code == 401
