from fractions import Fraction
from types import SimpleNamespace

import numpy as np
import pytest

from scripts import shopbench_heldout as held
from scripts.shopbench_contact_audit import intersects
from scripts.shopbench_hand import study
from sightline.encounters.models import sample_times


def test_surface_clock_needs_crossing_not_just_overlapping_bounds():
    hand = np.array([[[0.0, 0, 0], [2, 0, 0], [0, 2, 0]]])
    package = np.array([[[0.5, 0.5, -1], [0.5, 0.5, 1], [0.5, 2, 1]]])
    assert intersects(hand, package)
    assert intersects(package, hand)
    assert not intersects(hand, package + [1.1, 1.1, 0])
    assert not intersects(hand, package + [0, 0, 2])


def test_one_ms_recovery_requires_identical_frame_clock():
    pts = [Fraction(i, 12) for i in range(116)]
    case = dict(frames=116, duration_ms=9667)
    held.verify_clock(case, 9666, pts)
    for duration, invalid in [(9665, pts), (9666, pts[:-1]), (9666, [pts[1], *pts[1:]])]:
        with pytest.raises(ValueError):
            held.verify_clock(case, duration, invalid)


def test_roster_rejects_leakage_and_duplicate_story():
    cases = [
        dict(id=f"s{i}_{j}", split="dev" if i < 6 else "test", shopper=i, scenario=j, sha256=f"{i}_{j}")
        for i in range(24)
        for j in range(24)
    ]
    assert len(held.roster(cases)) == 432
    for change in [dict(shopper=1), dict(scenario=0), dict(sha256=cases[0]["sha256"])]:
        with pytest.raises(ValueError):
            held.roster([*cases[:-1], dict(cases[-1], **change)])


def test_no_test_fallback_or_clock_substitution():
    with pytest.raises(ValueError):
        study(split="test")
    case = dict(id="clip", duration_ms=9667)
    reading = SimpleNamespace(
        model="PaGE",
        version="a",
        events=None,
        gaze=[SimpleNamespace(ms=t) for t in sample_times(case["duration_ms"])],
    )
    held.check_reading("page", case, "complete", reading, "a")
    with pytest.raises(ValueError):
        held.check_reading("page", case, "partial", reading, "a")
    reading.gaze[-1].ms += 1
    with pytest.raises(ValueError):
        held.check_reading("page", case, "complete", reading, "a")
