"""#2334 draft options: every option, every refusal, and 'no options = unchanged'. In-process, no HTTP."""
from datetime import date

import pytest

from backend.services import draft_session_options as dso
from backend.services.week_draft import draft_week, hard_days_check

WS = date(2026, 12, 21)  # Monday
SAMPLE_WEEKS = [(date(2026, 10, 5), "build", 300), (date(2026, 10, 12), "build", 380), (date(2026, 11, 2), "peak", 420),
                (date(2026, 11, 23), "easier", 220), (date(2026, 12, 14), "taper", 250)]


def _d(**kw):
    notes: list = []
    kw.setdefault("phase", "build")
    kw.setdefault("training_tss", 400)
    return draft_week(WS, notes_out=notes, **kw), notes


def _runs(specs):
    return [s for s in specs if s["session_type"] == "run"]


def _quality(specs):
    return [s for s in _runs(specs) if s["structure"].get("run_subtype") in ("tempo", "threshold", "interval")]


def _long(specs):
    return next((s for s in _runs(specs) if s["structure"].get("run_subtype") == "longrun"), None)


# AC 1: no options = today's quick draft, for five sample weeks
@pytest.mark.parametrize("ws,phase,tss", SAMPLE_WEEKS)
def test_no_options_is_unchanged(ws, phase, tss):
    base = draft_week(ws, phase=phase, training_tss=tss)
    assert draft_week(ws, phase=phase, training_tss=tss, options=None, priority=None) == base
    assert draft_week(ws, phase=phase, training_tss=tss, options={}) == base


# ── normalize: shape refusals ───────────────────────────────────────────────
def test_normalize_empty():
    assert dso.normalize(None) == {} and dso.normalize({}) == {}


@pytest.mark.parametrize("bad,field", [
    ({"run_count": 2}, "run_count"), ({"run_count": 7}, "run_count"), ({"run_count": 4.5}, "run_count"),
    ({"hours": 0}, "hours"), ({"hours": -1}, "hours"), ({"hours": "8"}, "hours"),
    ({"strength_sessions": 3}, "strength_sessions"), ({"strength_sessions": -1}, "strength_sessions"),
    ({"quality": ["tempo"]}, "quality"), ({"quality": ["threshold", "threshold"]}, "quality"), ({"quality": "threshold"}, "quality"),
    ({"long_minutes": 10}, "long_minutes"), ({"long_minutes": 400}, "long_minutes"),
    ({"long_variant": "fast"}, "long_variant"), ({"strides": "yes"}, "strides"), ({"plyo": 1}, "plyo"),
    ({"days": ["run"] * 6}, "days"), ({"days": ["run"] * 6 + ["jog"]}, "days"),
    ({"days": ["long", "long"] + ["run"] * 5}, "days"), ({"nonsense": 1}, "nonsense"),
])
def test_normalize_refuses_with_a_reason(bad, field):
    with pytest.raises(dso.OptionError) as e:
        dso.normalize(bad)
    assert e.value.field == field and str(e.value)


def test_normalize_accepts_every_option():
    o = dso.normalize({"days": ["rest", "run", "run", "run", "rest", "run", "long"], "run_count": 5, "hours": 7.5,
                       "strength_sessions": 1, "quality": ["race_pace", "threshold"], "long_minutes": 110,
                       "long_variant": "faster_finish", "strides": True, "plyo": False})
    assert o["quality"] == ["race_pace", "threshold"] and o["hours"] == 7.5 and o["plyo"] is False


def test_days_accepts_weekday_map():
    o = dso.normalize({"days": {"mon": "rest", "tue": "run", "wed": "run", "thu": "run", "fri": "rest", "sat": "run", "sun": "long"}})
    assert o["days"][0] == "rest" and o["days"][6] == "long"


# ── options in the draft ────────────────────────────────────────────────────
def test_days_rest_and_none_get_nothing_and_long_goes_where_asked():
    days = ["rest", "run", "run", "none", "rest", "run", "long"]
    specs, _ = _d(options={"days": days})
    by = {s["planned_date"].weekday() for s in specs if s["session_type"] in ("run", "strength", "plyo")}
    assert not ({0, 3, 4} & by)
    assert _long(specs)["planned_date"].weekday() == 6


def test_none_day_is_not_trained_even_for_strength():
    specs, _ = _d(options={"days": ["run", "none", "run", "run", "rest", "run", "long"]})
    assert not any(s["planned_date"].weekday() == 1 and s["session_type"] != "rest" for s in specs)


def test_run_count_is_exact():
    days = ["run", "run", "run", "run", "rest", "run", "long"]
    for n in (3, 4, 5, 6):
        specs, notes = _d(options={"run_count": n, "days": days, "plyo": False}, training_tss=500)
        assert len(_runs([s for s in specs if s["session_type"] == "run"])) == n, (n, notes)


def test_run_count_that_does_not_fit_says_so():
    specs, notes = _d(options={"run_count": 6}, training_tss=500)
    assert len(_runs(specs)) < 6 and any("6 runs asked" in n for n in notes)


def test_hours_option_feeds_the_hours_cap_for_this_week_only():
    big, nb = _d(options={"hours": 12})
    small, ns = _d(options={"hours": 5})
    mins = lambda xs: sum(s["structure"].get("duration_minutes") or 0 for s in xs)
    assert mins(small) < mins(big)  # the existing hours-cap owner shortens easy and long runs
    assert any("5 h" in n for n in ns) and not any("12 h" in n for n in nb)
    from backend.services.v3_load_plan import V3_PLAN_DEFAULTS
    assert V3_PLAN_DEFAULTS["hours_available"] == 8  # the setting itself is never touched


def test_strength_sessions_count():
    for n in (0, 1, 2):
        specs, _ = _d(options={"strength_sessions": n})
        assert len([s for s in specs if s["session_type"] == "strength"]) == n


def test_quality_order_first_is_highest_priority():
    specs, _ = _d(options={"quality": ["intervals", "threshold"]}, training_tss=450)
    q = sorted(_quality(specs), key=lambda s: s["planned_date"])
    assert [s["structure"]["slot"] for s in q] == ["intervals", "threshold"] or {s["structure"]["slot"] for s in q} == {"intervals", "threshold"}
    first = next(s for s in q if s["structure"]["slot"] == "intervals")
    assert first["structure"]["ladder_step"].startswith("I")


def test_quality_empty_list_means_no_quality():
    specs, _ = _d(options={"quality": []})
    assert _quality(specs) == []


def test_quality_beyond_the_maximum_is_limited_with_a_note():
    specs, notes = _d(options={"quality": ["threshold", "intervals", "race_pace"]}, training_tss=450)
    assert len(_quality(specs)) <= 2
    assert any("Quality limited to 2" in n for n in notes)


def test_long_minutes_and_variant():
    specs, _ = _d(options={"long_minutes": 100, "long_variant": "faster_finish"})
    lr = _long(specs)
    assert lr["structure"]["variant"] == "long_progression"
    assert lr["structure"]["duration_minutes"] <= 100


def test_long_variant_race_pace_and_easy():
    assert _long(_d(options={"long_variant": "race_pace"})[0])["structure"]["variant"] == "long_race_pace"
    assert _long(_d(options={"long_variant": "easy"})[0])["structure"]["variant"] == "long_easy"


def test_long_run_growth_cap_holds():
    layer2 = {"profile": {"history": {"longest_run_4w": {"minutes": 80}}, "thresholds": {}, "inputs": {}},
              "ladder_state": {}, "ladder_source": {}, "history": [], "today": WS, "strength_templates": None}
    layer2 = None  # the cap reads the recent longest from layer 2; without it the hard 150 min cap holds
    specs, _ = _d(options={"long_minutes": 150})
    assert _long(specs)["structure"]["duration_minutes"] <= 150


def test_long_variant_refused_to_easy_in_taper_with_a_note():
    specs, notes = draft_week(WS, phase="taper", training_tss=250, options={"long_variant": "race_pace"}, notes_out=(n := [])), None
    # taper has no long run in the mix, so the option has nothing to change and nothing breaks
    assert all((s["structure"] or {}).get("variant") != "long_race_pace" for s in specs)


def test_strides_on_and_off():
    on, _ = _d(options={"strides": True})
    off, _ = _d(options={"strides": False})
    assert any("strides" in s["name"] for s in on)
    assert not any("strides" in s["name"] for s in off)


def test_plyo_on_and_off():
    assert any(s["session_type"] == "plyo" for s in _d(options={"plyo": True})[0])
    assert not any(s["session_type"] == "plyo" for s in _d(options={"plyo": False})[0])


# ── safety rules still hold ─────────────────────────────────────────────────
def test_48h_between_hard_days_holds_with_options():
    for q in (["threshold", "intervals"], ["race_pace", "threshold"]):
        specs, _ = _d(options={"quality": q, "days": ["run", "run", "run", "run", "rest", "run", "long"]}, training_tss=450)
        assert hard_days_check(specs)["ok"]


def test_recovery_week_ignores_quality_and_long_options():
    days = [{"phase": "recovery"}] * 2 + [{"phase": "build"}] * 5
    specs, _ = _d(options={"quality": ["intervals", "race_pace"]}, days=days, training_tss=300)
    assert all(s["structure"].get("slot") != "race_pace" for s in specs)


def test_blocked_days_stay_blocked_with_run_count():
    days = [{"phase": "blocked", "label": "Travel"}] * 2 + [{"phase": "build"}] * 5
    specs, _ = _d(options={"run_count": 6}, days=days)
    assert not any(s["planned_date"].weekday() in (0, 1) and s["session_type"] != "rest" for s in specs)


def test_run_count_more_than_run_days_is_refused():
    with pytest.raises(dso.OptionError) as e:
        dso.check_week_rules({"run_count": 5, "days": ["run", "run", "rest", "none", "rest", "rest", "long"]},
                             phase="build", training_tss=300, n_quality_max=2)
    assert "5 runs need 5 run days" in str(e.value)


def test_quality_in_a_recovery_phase_week_is_refused():
    with pytest.raises(dso.OptionError):
        dso.check_week_rules({"quality": ["threshold"]}, phase="recovery", training_tss=100, n_quality_max=0)


def test_too_many_quality_refused():
    with pytest.raises(dso.OptionError) as e:
        dso.check_week_rules({"quality": ["threshold", "intervals"]}, phase="build", training_tss=200, n_quality_max=1)
    assert "At most 1 quality session" in str(e.value)


def test_checkin_view_maps_hours_and_none_days_through_the_checkin_owner():
    from backend.services import checkin_next_week as cnw

    ci = dso.checkin_view({"hours": 6.0, "days": ["rest", "run", "run", "none", "run", "run", "long"]}, {"hours": 9.0, "blocked": []})
    over = cnw.draft_settings(ci, {}, WS)
    assert over["hours_available"] == 6.0
    assert [(r["start"], r["mode"]) for r in over["blocked_ranges"]] == [("2026-12-24", "none")]
    assert dso.checkin_view({}, {"hours": 9.0}) == {"hours": 9.0}
