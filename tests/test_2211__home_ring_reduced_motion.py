"""#2211: under reduced motion the progress ring offset must be var(--off), not 327."""
import re
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "frontend/css/home-v4-motion.css").read_text()


def test_ring_reduced_motion_offset_wins_over_base_rule():
    m = re.search(r"@media \(prefers-reduced-motion:reduce\)\{(.*?)\}\.h4-ring\{stroke-dasharray", CSS, re.S)
    assert m, "reduced-motion block expected before base .h4-ring rule"
    assert re.search(r"\.h4-ring\{[^}]*stroke-dashoffset:var\(--off\)!important", m.group(1))
