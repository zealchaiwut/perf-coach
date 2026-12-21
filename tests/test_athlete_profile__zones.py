"""#2269 AC: zones from 360 s/km and 297 W; one shared band table."""
from backend.services import athlete_profile as ap
from backend.services import lap_classify as lc


def _fmt(s):
    return f"{int(s) // 60}:{int(s) % 60:02d}"


def test_zones_from_owner_values():
    z = ap.build_zones(297, 360)
    assert z["easy"]["pace"]["slow_s_per_km"] is None
    assert _fmt(z["easy"]["pace"]["fast_s_per_km"]) == "7:30"
    assert z["easy"]["power"] == {"min_w": None, "max_w": 238}
    assert (_fmt(z["steady"]["pace"]["fast_s_per_km"]), _fmt(z["steady"]["pace"]["slow_s_per_km"])) == ("6:40", "7:30")
    assert (z["steady"]["power"]["min_w"], z["steady"]["power"]["max_w"]) == (238, 267)
    assert (_fmt(z["tempo"]["pace"]["fast_s_per_km"]), _fmt(z["tempo"]["pace"]["slow_s_per_km"])) == ("6:00", "6:40")
    assert (z["tempo"]["power"]["min_w"], z["tempo"]["power"]["max_w"]) == (267, 297)
    assert (_fmt(z["threshold"]["pace"]["fast_s_per_km"]), _fmt(z["threshold"]["pace"]["slow_s_per_km"])) == ("5:40", "6:00")
    assert (z["threshold"]["power"]["min_w"], z["threshold"]["power"]["max_w"]) == (297, 315)
    assert _fmt(z["hard"]["pace"]["slow_s_per_km"]) == "5:40"
    assert z["hard"]["pace"]["fast_s_per_km"] is None
    assert z["hard"]["power"]["min_w"] == 315 and z["hard"]["power"]["max_w"] is None


def test_zone_for_boundaries_and_shared_table():
    assert [lc.zone_for(r) for r in (0.79, 0.80, 0.89, 0.90, 0.99, 1.0, 1.05, 1.06)] == [
        "easy", "steady", "steady", "tempo", "tempo", "threshold", "threshold", "hard"]
    assert lc._ratio_to_band(0.85) == lc.zone_for(0.85)
    assert ap.BANDS is lc.BANDS


def test_missing_thresholds_give_no_ranges():
    z = ap.build_zones(None, None)
    assert all(v["pace"] is None and v["power"] is None for v in z.values())
