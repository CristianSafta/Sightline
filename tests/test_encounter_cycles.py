"""Offline checks of the source choreography and the frozen action score."""

import json

import pytest

from scripts import encounter_cycles as cycles


def reference():
    return json.loads((cycles.audit.HERE / "audit.json").read_bytes())


def test_geometry_clock_and_shared_start():
    rig = reference()
    lift, grip = (cycles.frame_map(case) for case in cycles.CASES)
    assert len(lift) == len(grip) == 216
    assert lift[:168] == grip[:168]
    assert lift[168] == ("A-reachA", 72)
    assert grip[168] == ("A-reachA", 71)
    assert lift[198:] == grip[198:]
    for case in cycles.CASES:
        gaps = cycles.verify_poses(rig, case)
        assert gaps["minimum_hand_gap_px"] == 9.25
        assert gaps["minimum_sampled_gap_mm"] == 86.01
        poses = cycles.frame_map(case)
        assert poses[24:30] == [("A-reachA", 48)] * 6
        assert poses[91:101] == [("A-reachA", 50)] * 10
        assert poses[18] == poses[84] == poses[150] == ("A-reachA", 36)


def test_pose_discontinuity_or_an_early_contact_invalidates_controls():
    rig = reference()
    rig["order"]["lookB"][35] = rig["order"]["lookB"][1]
    with pytest.raises(ValueError, match="neutral"):
        cycles.verify_poses(rig, "case-01")
    rig = reference()
    rig["poses"][rig["order"]["reachA"][14]]["hand_box"][2] = 800.0
    with pytest.raises(ValueError, match="short"):
        cycles.verify_poses(rig, "case-02")


def event(kind, ms):
    return {"kind": kind, "ms": ms}


def test_missing_events_cannot_pass_and_ordinary_reaches_are_distinct():
    for control in cycles.CASES:
        unknown = cycles.score(control, None)
        assert not unknown["assessed"] and not unknown["third_outcome"]
        empty = cycles.score(control, [])
        assert empty["assessed"] and not empty["third_outcome"]
    ordinary = cycles.score("case-02", [event("reach", 2100), event("attempt", 8000)])
    assert ordinary["attempt_windows"] == 1 and not ordinary["two_attempts"]
    with pytest.raises(ValueError):
        cycles.score("unknown", [])


@pytest.mark.parametrize(
    "times,windows,holds,passes",
    [
        ([2000, 7583], 2, 2, True),
        ([2499, 8416], 2, 2, True),
        ([2500, 8417], 2, 0, True),
        ([1500, 7000], 2, 0, True),
        ([3000, 9000], 0, 0, False),
        ([2000, 2300], 1, 1, False),
        ([2000, 7700, 13000], 2, 2, False),
    ],
)
def test_empty_excursions_require_distinct_intervals(times, windows, holds, passes):
    result = cycles.score("case-01", [event("attempt", t) for t in times])
    assert result["attempt_windows"] == windows
    assert result["attempt_holds"] == holds
    assert result["two_attempts"] is passes


def test_lift_and_return_must_be_distinguished_from_a_stationary_grip():
    lift = [event("lift", 14000), event("return", 16500)]
    grip = [event("touch", 13833)]
    assert cycles.score("case-01", lift)["third_timing"]
    assert cycles.score("case-02", grip)["third_timing"]
    assert not cycles.score("case-01", grip)["third_outcome"]
    assert not cycles.score("case-02", grip + lift)["third_outcome"]
    assert not cycles.score("case-01", lift + [event("held", 17917)])["third_outcome"]
    assert not cycles.score("case-02", grip + [event("drop", 14333)])["third_outcome"]
    wrong_order = [event("lift", 16500), event("return", 15333)]
    assert not cycles.score("case-01", wrong_order)["third_outcome"]
    late = cycles.score("case-02", [event("touch", 2167), event("touch", 16750)])
    assert late["third_outcome"] and not late["third_timing"]
    assert late["early_touch_or_lift"] == 1
