"""#2277 T-1: long run variant by phase / weeks to A race; length = recent longest + at most 10%."""
from backend.services import session_builder as sb


def test_variant_by_phase_and_weeks_to_a():
    assert sb.long_variant("build", 14, stage="early") == "long_easy"
    assert sb.long_variant("build", 14, stage="late") == "long_progression"
    assert sb.long_variant("peak", 7) == "long_race_pace"
    assert sb.long_variant("peak", 7, no_race_pace=True) == "long_progression"
    assert sb.long_variant("taper", 2) == "long_easy"


def test_length_plus_at_most_ten_percent_with_why():
    m, why = sb.long_minutes(110)
    assert m == 121 and why == "Recent longest 110 min → +10%" or "+" in why
    assert sb.long_minutes(110)[0] <= 110 * 1.10 + 1
    assert sb.long_minutes(160)[0] <= 160  # never grows past the cap


def test_repeat_keeps_length():
    m, why = sb.long_minutes(110, repeat=True)
    assert m == 110 and "Repeat" in why
