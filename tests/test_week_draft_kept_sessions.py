"""#2331: draft_week works around kept / coach / done sessions (AC 1)."""
from datetime import date

from backend.services.week_draft import draft_week, fixed_item, hard_days_check, _kept_note

WS = date(2026, 12, 21)  # Monday
WED, THU = date(2026, 12, 23), date(2026, 12, 24)


def _draft(fixed=None, **kw):
    notes: list = []
    specs = draft_week(WS, phase="build", training_tss=320, fixed=fixed, notes_out=notes, **kw)
    return specs, notes


def _quality(specs):
    return [s for s in specs if s["session_type"] == "run" and s["structure"].get("run_subtype") in ("tempo", "threshold", "interval")]


def _kept(day, sub, minutes, name):
    return fixed_item(day, "run", name, sub, minutes, source="kept")


def test_kept_tempo_wed_no_quality_thu():
    base, _ = _draft()
    assert _quality(base)  # sanity: a build week drafts quality
    specs, notes = _draft([_kept(WED, "tempo", 60, "Tempo T1")])
    assert all(s["planned_date"] not in (THU, date(2026, 12, 22)) for s in _quality(specs))
    allitems = specs + [_kept(WED, "tempo", 60, "Tempo T1")]
    assert hard_days_check(allitems)["ok"]
    assert not any(s["planned_date"] == WED for s in specs)  # the kept day is not redrafted
    assert any("Built around your Wed run" in n for n in notes)


def test_kept_easy_wed_leaves_quality_elsewhere():
    base, _ = _draft()
    specs, _ = _draft([_kept(WED, "easy", 60, "Easy 60 min")])
    assert len(_quality(specs)) == len(_quality(base))  # easy kept run uses no quality place
    assert hard_days_check(specs + [_kept(WED, "easy", 60, "x")])["ok"]


def test_kept_long_run_not_doubled():
    sat = date(2026, 12, 26)
    specs, _ = _draft([_kept(sat, "longrun", 100, "Long run")])
    longs = [s for s in specs if s["structure"].get("run_subtype") == "longrun"]
    assert longs == []
    assert not any(s["planned_date"] == sat for s in specs)
    # nothing hard the day before the kept long run
    assert not any(s["planned_date"] == date(2026, 12, 25) for s in _quality(specs))


def test_kept_quality_counts_towards_week_quality():
    notes: list = []
    base = draft_week(WS, phase="build", training_tss=400, notes_out=notes)
    nq = len(_quality(base))
    fx = [_kept(WED, "tempo", 60, "Tempo T1")]
    specs = draft_week(WS, phase="build", training_tss=400, fixed=fx, notes_out=[])
    assert len(_quality(specs)) + 1 <= max(nq, 1)


def test_totals_include_kept_sessions():
    base, _ = _draft()
    fx = [_kept(WED, "easy", 60, "Easy 60 min")]
    specs, _ = _draft(fx)
    run_tss = lambda xs: sum(x["estimated_tss"] for x in xs if x["session_type"] in ("run", "strength", "plyo"))
    assert run_tss(specs) < run_tss(base)  # the draft fills only what is left
    assert abs((run_tss(specs) + fx[0]["estimated_tss"]) - run_tss(base)) < 0.35 * run_tss(base)


def test_no_fixed_is_unchanged():
    assert _draft(None)[0] == _draft([])[0]


def test_kept_note_text():
    assert _kept_note([_kept(WED, "easy", 40, "x")]) == "Built around your Wed run."
