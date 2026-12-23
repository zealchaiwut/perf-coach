"""#2097 — derived TSS rules."""
from backend.services.session_schema import derive_duration_minutes, derive_tss
from backend.services.tss import compute_tss


def _strength(minutes, rpe=None):
    # #2346: stored minutes apply only to a session with no sets; the TSS rule (RPE method) is unchanged
    s = {"kind": "strength", "duration_minutes": minutes,
         "sections": [{"type": "straight", "exercises": [{"name": "x"}]}]}
    if rpe is not None:
        s["target_rpe"] = rpe
    return s


def test_strength_is_duration_times_rpe_factor():
    assert derive_tss(_strength(60, 10)) == 100
    assert derive_tss(_strength(60, 7)) == 49
    assert derive_tss(_strength(45, 8)) == 48


def test_strength_tss_is_integer():
    assert isinstance(derive_tss(_strength(45, 6)), int)


def test_mobility_is_zero_others_not():
    mob = {"kind": "mobility", "duration_minutes": 30, "sections": []}
    assert derive_tss(mob) == 0
    assert derive_tss(_strength(30, 5)) > 0
    empty = {"kind": "strength", "sections": []}
    assert derive_tss(empty) == 0


def test_run_uses_pace_method():
    s = {"kind": "run", "sections": [{"type": "run_main", "params": {"minutes": 60, "pace_target": "5:00"}}]}
    assert derive_tss(s, threshold_pace_s_per_km=300) == compute_tss(1.0, 3600) == 100
    assert derive_tss(s, threshold_pace_s_per_km=330) == compute_tss(330 / 300, 3600)


def test_run_uses_power_method():
    s = {"kind": "run", "sections": [{"type": "run_main", "params": {"minutes": 30, "power_target": 280}}]}
    assert derive_tss(s, ftp_w=280) == compute_tss(1.0, 1800) == 50


def test_run_without_thresholds_falls_back_to_rpe():
    s = {"kind": "run", "target_rpe": 6, "sections": [
        {"type": "run_main", "params": {"minutes": 60, "pace_target": "5:30"}}]}
    assert derive_tss(s) == 36


def test_explicit_target_tss_wins_and_duration_derives():
    assert derive_tss(dict(_strength(60, 7), target_tss=80)) == 80
    s = {"kind": "strength", "sections": [{"type": "warmup", "params": {"minutes": 6}},
                                          {"type": "cooldown", "params": {"minutes": 5}}]}
    assert derive_duration_minutes(s) == 11
