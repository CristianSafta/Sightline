"""Tiny artificial tracks for the KIT measurement study. No external data needed."""

import json
from fractions import Fraction

import pytest

from scripts.kit_lift_check import ROOT, check, verify
from tools.kit_lift.study import (
    Event,
    Reading,
    balanced,
    boxes,
    calibrate,
    decisions,
    events,
    measure,
    paired,
    partition,
    predict,
    target,
)


def detection(key, y=0, x=0, cls="bowl"):
    return {
        "instance_name": key,
        "class_name": cls,
        "bounding_box": dict(x0=x, x1=x + 10, y0=y, y1=y + 10, z0=-150, z1=-140),
    }


def trace(hand=60, obj=10, switch=False):
    return {
        i: boxes(
            [
                detection("h", hand if i >= 7 else 0, 0, "LeftHand"),
                detection("b" if switch and i >= 0 else "a", obj if i >= 7 else 0, 10),
            ]
        )
        for i in range(-7, 11)
    }


def test_immediate_labels_and_retreat_exclusions():
    seq = [
        0,
        1,
        2,
        1,
        4,
        3,
        6,
        3,
        14,
        4,
        16,
        2,
        19,
        1,
        22,
        5,
        35,
        3,
        44,
        2,
        50,
        1,
        52,
        5,
        66,
        2,
        70,
        1,
        77,
    ]
    assert list(events("h", seq)) == [
        Event("h", 4, "lift", 10),
        Event("h", 22, "hold_lift", 13),
        Event("h", 52, "hold", 14),
        Event("h", 77, "unfinished", 0),
    ]
    seq = [0, 1, 4, 5, 9, None, 11, 1, 15, 6, 19, 3, 22, 2, 24]
    assert [e.action for e in events("h", seq)] == ["unfinished", "other"]
    with pytest.raises(ValueError):
        list(events("h", [0, 1, 3, 2, 3]))


def test_neither_person_nor_task_crosses_split():
    assert partition(1, 1) == "calibration"
    assert partition(3, 3) == "test"
    assert partition(3, 1) == partition(1, 3) == "omitted"


def test_tie_breaks_and_incomplete_tracks():
    frame = boxes(
        [detection("h", cls="LeftHand"), detection("b", x=9), detection("c", x=3), detection("a", x=3)]
    )
    assert target("LeftHand", [frame, {}, frame]) == "a"
    assert target("LeftHand", [frame, {}, {}]) is None
    assert measure(trace(), "LeftHand", 0) == dict(proximity=0, hand=60, object=10, joint=10, right=0)
    assert measure(trace(switch=True), "LeftHand", 0) == dict(
        proximity=0, hand=60, object=None, joint=None, right=0
    )
    assert measure(trace(), "RightHand", 0) == dict(
        proximity=None, hand=None, object=None, joint=None, right=1
    )


def test_no_outer_samples_and_two_valid_observations_required():
    frames = trace()
    a = measure(frames, "LeftHand", 0)
    for i in (-7, 10, -1, 8):
        frames.pop(i)
    assert measure(frames, "LeftHand", 0) == a
    frames.pop(9)
    assert measure(frames, "LeftHand", 0) == dict(
        proximity=0, hand=None, object=None, joint=None, right=0
    )


def test_reject_bad_boxes_and_hand_ambiguity():
    dup = detection("d")
    wrong = detection("w")
    wrong["bounding_box"]["y1"] = -1
    unknown = detection("n", float("nan"))
    hands = [detection(k, cls="LeftHand") for k in ["1", "2"]]
    assert not boxes([dup, dup, wrong, unknown, *hands])
    valid = boxes([detection("a"), detection("b", x=13, y=14), detection("c", x=7)])
    assert valid["a"].gap(valid["b"]) == valid["b"].gap(valid["a"]) == 5
    assert valid["a"].gap(valid["c"]) == 0


def reading(truth, rise, t):
    return Reading(
        (4, 3, 1),
        Event("LeftHand", t, truth, 12),
        dict(proximity=0, hand=rise, object=rise, joint=rise, right=0),
    )


def test_no_answer_counts_against_balanced_accuracy():
    assert predict("hand", None, 1) == "unknown"
    rows = [reading("lift", 50, 3), reading("lift", None, 6), reading("hold", 0, 9)]
    thresholds = calibrate(rows)
    assert thresholds == dict(proximity=0, hand=5, object=5, joint=5, right=1)
    matrix = decisions(rows, "hand", 5)
    assert balanced(matrix) == Fraction(3, 4)
    assert matrix["lift"]["unknown"] == 1


def test_pair_uses_first_event_for_each_hand_and_class():
    rows = [reading("lift", None, 9), reading("hold", 0, 5), reading("lift", 10, 1)]
    p = paired(rows, calibrate(rows))
    assert p["n"] == 1
    assert p["methods"]["hand"] == dict(both=1, stronger=1, weaker=0, tie=0, unknown=0)
    assert p["methods"]["proximity"]["tie"] == 1
    assert p["methods"]["right"]["both"] == 0


def test_public_report_and_wrong_stratum_counts():
    assert verify()["hand"] == {"lifts": 243, "false_lifts": 28}
    data = json.loads((ROOT / "docs/kit-lift.json").read_bytes())
    row = data["test"]["person"]["3"]["methods"]["hand"]["hold"]
    row["lift"] -= 1
    row["hold"] += 1
    with pytest.raises(ValueError, match="reconcile"):
        check(data)


def test_pairs_cannot_count_a_tie_as_both_correct():
    data = json.loads((ROOT / "docs/kit-lift.json").read_bytes())
    data["test"]["pairs"]["methods"]["right"]["both"] = 1
    with pytest.raises(ValueError, match="contrast"):
        check(data)
