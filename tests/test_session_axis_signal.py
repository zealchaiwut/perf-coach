"""Session drawer fitness signal: 7 axes, one source per row."""
from __future__ import annotations

import json
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from backend.services.radar_payload import AXIS_LABELS, build_axes
from backend.services.running_performance import compute_endurance_score, compute_speed_score
from backend.services.score_format import display_score
from backend.services.session_axis_signal import (
    DELTA_STATUSES,
    NO_DELTA_STATUSES,
    axis_signal_summary,
    session_axis_signal,
)
from backend.services.zone_constants import make_zone_constants

REPO = Path(__file__).resolve().parents[1]
TODAY = date(2026, 11, 24)
SCORES = {
    "endurance": 47,
    "speed": 52,
    "economy": 42,
    "strength": 25,
    "mobility": None,
    "power_to_weight": 91,
    "durability": None,
}
ZC = make_zone_constants()
PREFS = {
    "ftp_w": 200,
    "threshold_hr": 165,
    "threshold_pace_seconds_per_km": 300,
}


def _workout(**kw):
    base = dict(
        id="sess-1",
        user_id="user-1",
        workout_type="run",
        workout_date=TODAY,
        duration_seconds=3763,
        zone2_minutes=10,
        name="Tempo 6 mins x 3",
        exercises=[],
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _easy_run(run_id, day="2026-11-10"):
    return {
        "run_id": run_id,
        "workout_date": day,
        "duration_seconds": 4200,
        "laps": [{
            "band": "easy",
            "avg_power": 180,
            "avg_hr": 140.0,
            "distance_km": 2.0,
            "duration_seconds": 540.0,
        }],
        "decoupling_pct": 5.0,
        "avg_power": 180,
        "avg_hr": 140.0,
        "distance_km": 10.0,
    }


def _interval_laps():
    # 4:58 /km × 6 min (358 s / 1.203 km ≈ 297.6 s/km)
    return [{
        "band": "interval",
        "avg_power": 280,
        "avg_hr": 176.0,
        "distance_km": 1.203,
        "duration_seconds": 358.0,
    } for _ in range(3)]


def _hard_run(run_id, day="2026-11-08"):
    return {
        "run_id": run_id,
        "workout_date": day,
        "duration_seconds": 2400,
        "laps": [{
            "band": "interval",
            "avg_power": 250,
            "avg_hr": 170.0,
            "distance_km": 1.0,
            "duration_seconds": 330.0,
        }],
        "avg_power": 250,
        "avg_hr": 170.0,
        "distance_km": 5.0,
        "speed_signal": 1.12,
        "speed_signal_basis": "pace",
        "speed_signal_window_seconds": 360,
    }


def _assert_row_invariants(rows):
    assert [r["axis"] for r in rows] == list(AXIS_LABELS)
    for r in rows:
        assert r["reason"], r
        if r["status"] in DELTA_STATUSES:
            assert r["delta"] is not None, r
        if r["status"] in NO_DELTA_STATUSES:
            assert r["delta"] is None, r


def test_tempo_run_speed_raised_endurance_has_hard_efforts():
    tempo = {
        "run_id": "sess-1",
        "workout_date": "2026-11-22",
        "duration_seconds": 3763,
        "laps": _interval_laps(),
        "avg_power": 280,
        "avg_hr": 176.0,
        "distance_km": 9.0,
    }
    easy = [_easy_run(f"e{i}", f"2026-11-0{i+1}") for i in range(3)]
    hards = [_hard_run(f"h{i}", f"2026-11-1{i}") for i in range(3)]
    e_res = compute_endurance_score(easy + [tempo], PREFS, ZC)
    s_res = compute_speed_score(hards + [tempo], PREFS, ZC)
    assert e_res["run_skip_reasons"]["sess-1"] == "has_hard_efforts"
    w = _workout(id="sess-1", duration_seconds=3763, zone2_minutes=8)
    rows = session_axis_signal(
        None, w, TODAY, endurance_result=e_res, speed_result=s_res, scores=SCORES
    )
    _assert_row_invariants(rows)
    by = {r["axis"]: r for r in rows}
    assert by["speed"]["status"] == "raised"
    assert by["speed"]["delta"] is not None and by["speed"]["delta"] > 0
    assert "4:58" in by["speed"]["reason"] or "raised" in by["speed"]["reason"]
    assert by["endurance"]["status"] == "not_counted"
    assert "has_hard_efforts" in e_res["run_skip_reasons"]["sess-1"]
    assert "tempo" in by["endurance"]["reason"] or "interval" in by["endurance"]["reason"] or "hard" in by["endurance"]["reason"]
    assert by["strength"]["status"] == "not_this_kind"
    assert "lifts" in by["strength"]["reason"].lower() or "anchor" in by["strength"]["reason"].lower()
    assert axis_signal_summary(rows)["total"] == 7
    assert axis_signal_summary(rows)["moved"] == sum(
        1 for r in rows if r["status"] in ("raised", "lowered", "first")
    )


def test_easy_61_min_durability_mentions_minutes():
    easy_w = _workout(
        id="easy-1",
        name="Lunch Run",
        duration_seconds=61 * 60,
        zone2_minutes=50,
    )
    easy_runs = [_easy_run(f"e{i}", f"2026-11-0{i+1}") for i in range(3)]
    this = {
        "run_id": "easy-1",
        "workout_date": "2026-11-21",
        "duration_seconds": 61 * 60,
        "laps": [{
            "band": "easy",
            "avg_power": 175,
            "avg_hr": 138.0,
            "distance_km": 2.0,
            "duration_seconds": 560.0,
        }],
        "decoupling_pct": 4.0,
        "avg_power": 175,
        "avg_hr": 138.0,
        "distance_km": 7.15,
    }
    e_res = compute_endurance_score(easy_runs + [this], PREFS, ZC)
    s_res = compute_speed_score(easy_runs + [this], PREFS, ZC)
    assert s_res["run_skip_reasons"].get("easy-1") == "no_hard_effort"
    rows = session_axis_signal(
        None, easy_w, TODAY, endurance_result=e_res, speed_result=s_res, scores=SCORES
    )
    _assert_row_invariants(rows)
    by = {r["axis"]: r for r in rows}
    assert by["endurance"]["status"] in ("counted", "raised", "lowered", "first")
    assert by["durability"]["status"] == "not_counted"
    assert "61" in by["durability"]["reason"]
    assert by["speed"]["status"] == "not_counted"


def test_strength_session_raises_and_runs_are_not_this_kind(monkeypatch):
    from backend.services.axis_strength import session_contribution as strength_contrib

    w = _workout(
        id="str-1",
        workout_type="strength",
        name="Strength · lower body",
        duration_seconds=45 * 60,
        exercises=[
            SimpleNamespace(
                name="Back squat",
                weight_kg=80,
                reps=5,
                sets=3,
                sets_json=json.dumps([
                    {"weight": 80, "reps": 5, "type": "working"},
                    {"weight": 80, "reps": 5, "type": "working"},
                    {"weight": 80, "reps": 5, "type": "working"},
                ]),
            )
        ],
    )
    anchors = [{
        "key": "back_squat",
        "label": "Back squat",
        "target_factor": 1.0,
        "match": ["back squat", "squat"],
    }]
    prior = [{
        "workout_date": date(2026, 10, 1),
        "name": "Back squat",
        "sets_json": json.dumps([{"weight": 75, "reps": 5, "type": "working"}]),
        "weight_kg": 75,
        "reps": 5,
        "workout_id": "old",
    }]
    def _contrib(workout, as_of, **kw):
        kw.setdefault("exercises", w.exercises)
        kw.setdefault("prior_rows", prior)
        kw.setdefault("anchors", anchors)
        kw.setdefault("trend_mass_kg", 100.0)
        return strength_contrib(workout, as_of, **kw)

    monkeypatch.setattr("backend.services.axis_strength.session_contribution", _contrib)
    st, delta, reason = _contrib(w, TODAY)
    assert st == "raised"
    assert delta is not None and delta > 0
    assert "80" in reason and "75" in reason

    scores = dict(SCORES)
    scores["strength"] = 27
    rows = session_axis_signal(
        None, w, TODAY,
        exercises=w.exercises,
        scores=scores,
    )
    by = {r["axis"]: r for r in rows}
    assert by["endurance"]["status"] == "not_this_kind"
    assert by["speed"]["status"] == "not_this_kind"
    assert by["economy"]["status"] == "not_this_kind"
    assert by["durability"]["status"] == "not_this_kind"
    assert by["power_to_weight"]["status"] == "not_this_kind"
    assert by["strength"]["status"] == "raised"
    assert by["strength"]["delta"] is not None
    _assert_row_invariants(rows)


def test_delta_present_iff_counted_status():
    w = _workout()
    rows = session_axis_signal(
        None, w, TODAY,
        endurance_result={
            "run_contributions": {"sess-1": 0.0},
            "run_skip_reasons": {},
        },
        speed_result={
            "run_skip_reasons": {"sess-1": "no_hard_effort"},
            "run_contributions": {},
        },
        scores=SCORES,
    )
    _assert_row_invariants(rows)


def test_scores_match_performance_radar_display():
    overall = {
        "endurance": {"score": 46.6, "stale": False},
        "speed": {"score": 52.4, "stale": False},
    }
    axis_blocks = {
        "economy": {"score": 42.0, "stale": False},
        "strength": {"score": 25.2, "stale": False},
        "mobility": {"score": None, "never_measured": True, "stale": True},
        "power_to_weight": {"score": 91.0, "stale": False},
        "durability": {"score": None, "never_measured": True, "stale": True},
    }
    axes = build_axes(overall, axis_blocks, {k: None for k in AXIS_LABELS})
    radar = {a["axis"]: a["score_display"] for a in axes}
    w = _workout()
    rows = session_axis_signal(
        None, w, TODAY,
        endurance_result={"run_skip_reasons": {"sess-1": "has_hard_efforts"}, "run_skip_detail": {"sess-1": {"hard_desc": "3 × 6 min at tempo"}}},
        speed_result={"run_contributions": {"sess-1": 3.5}, "run_effort": {"sess-1": {"pace_s_per_km": 298, "duration_seconds": 360}}},
        scores={
            k: (overall.get(k) or axis_blocks.get(k) or {}).get("score")
            for k in AXIS_LABELS
        },
    )
    for row in rows:
        assert row["score"] == radar[row["axis"]]
        assert row["score"] == display_score(
            overall.get(row["axis"], axis_blocks.get(row["axis"], {})).get("score")
        )


def _run_table_js(body: str, payload: dict) -> str:
    script = r"""
const fs = require('fs'); const vm = require('vm');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const sb = { console, AppCommon: { escapeHtml: s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;') }, document: { addEventListener(){}, removeEventListener(){} } };
sb.window = sb; vm.createContext(sb);
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), sb);
const html = sb.FitnessSignalTable.render(payload);
""" + body
    proc = subprocess.run(
        ["node", "-e", script, str(REPO / "frontend" / "js" / "lib" / "fitness-signal-table.js")],
        input=json.dumps(payload), capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    return proc.stdout


_PAYLOAD = {
    "workout_type": "run",
    "axis_signal_summary": {"moved": 1, "total": 7},
    "axis_signal": [
        {"axis": "endurance", "label": "Endurance", "score": 54, "status": "not_counted", "delta": None, "reason": "easy aerobic volume"},
        {"axis": "speed", "label": "Speed", "score": 52, "status": "raised", "delta": 2.2, "reason": "Back squat e1RM 82 kg, an anchor lift"},
        {"axis": "economy", "label": "Economy", "score": 28, "status": "counted", "delta": 0, "reason": "counted"},
        {"axis": "strength", "label": "Strength", "score": 23, "status": "not_this_kind", "delta": None, "reason": "runs never count"},
        {"axis": "mobility", "label": "Mobility", "score": None, "status": "not_measured", "delta": None, "reason": "not measured"},
        {"axis": "power_to_weight", "label": "Power/wt", "score": 91, "status": "not_counted", "delta": None, "reason": "no power data"},
        {"axis": "durability", "label": "Durability", "score": None, "status": "not_counted", "delta": None, "reason": "needs 90 min"},
    ],
}


def test_table_headings_title_and_delta_glyphs():
    out = _run_table_js(r"""
const heads = (html.match(/class="fst-h"[^>]*>[A-Za-z]+/g) || []).map(x => x.split('>').pop());
if (heads.join(',') !== 'End,Spd,Eco,Str,Mob,Pow,Dur') throw new Error('heads ' + heads);
if (html.indexOf('Fitness signal \u00b7 moved 1 of 7') < 0 && html.indexOf('Fitness signal · moved 1 of 7') < 0) throw new Error('title');
if (html.indexOf('Performance \u203a') < 0 && html.indexOf('Performance ›') < 0) throw new Error('link');
if (html.indexOf('>+2<') < 0) throw new Error('+2 missing');
if ((html.match(/fst-c is-moved/g) || []).length !== 1) throw new Error('moved tint');
if (html.indexOf('>·<') < 0 || html.indexOf('>—<') < 0) throw new Error('glyphs');
console.log('ok');
""", _PAYLOAD)
    assert "ok" in out


def test_every_score_has_reason_tooltip():
    out = _run_table_js(r"""
const cells = html.match(/class="fst-c[^"]*"[^>]*title="[^"]+"/g) || [];
if (cells.length !== 7) throw new Error('cells ' + cells.length);
if (html.indexOf('Back squat e1RM 82 kg, an anchor lift') < 0) throw new Error('reason');
console.log('ok');
""", _PAYLOAD)
    assert "ok" in out


def test_old_seven_row_renderer_removed():
    src = (REPO / "frontend" / "js" / "lib" / "run-detail-view.js").read_text()
    assert "rd4-signal" not in src
    assert "renderFitnessSignal" not in src
    css = (REPO / "frontend" / "css" / "run-detail-v4.css").read_text()
    assert "rd4-signal" not in css
    css = (REPO / "frontend" / "css" / "fitness-signal.css").read_text()
    assert "repeat(7" in css
    import re
    assert not [m for m in re.findall(r"font-size:\s*(\d+)px", css) if int(m) < 11]


def test_mock_colours_and_mono_delta_font():
    css = (REPO / "frontend" / "css" / "fitness-signal.css").read_text()
    assert ".fst-c.is-moved { background: #e3f6dc; }" in css
    assert "#dff5d6" not in css
    assert ".fst-d--up { color: #2d8a3e;" in css
    assert "#2d5e10" not in css
    delta = [l for l in css.splitlines() if l.startswith(".fst-d {")][0]
    assert "ui-monospace" in delta


def test_footer_wording_per_context():
    out = _run_table_js(r"""
const run = sb.FitnessSignalTable.render(payload);
const str = sb.FitnessSignalTable.render(payload, { kind: 'strength' });
if (run.indexOf("what this run added (· counted, no change; — didn&#39;t count). Hover for why.") < 0 && run.indexOf("what this run added (· counted, no change; — didn't count). Hover for why.") < 0) throw new Error('run foot');
if (str.indexOf("Hover or tap a score for why it moved or didn't.") < 0 && str.indexOf("Hover or tap a score for why it moved or didn&#39;t.") < 0) throw new Error('str foot');
if (str.indexOf('this run added') >= 0) throw new Error('strength has run text');
console.log('ok');
""", _PAYLOAD)
    assert "ok" in out


def test_first_time_axis_has_no_new_word():
    p = json.loads(json.dumps(_PAYLOAD))
    p["axis_signal"][0].update(status="first", delta=None, reason="first")
    out = _run_table_js(r"""
if (/>new</.test(html)) throw new Error('new shown');
console.log('ok');
""", p)
    assert "ok" in out
