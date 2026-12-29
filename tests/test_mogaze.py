"""Test the gaze geometry and shuffle with invented slots and the public totals only."""

import json
from collections import Counter
from itertools import permutations

import numpy as np
import pytest

from scripts.mogaze_check import ROOT, assignments, check, shuffle, verify
from tools.mogaze.study import OBJECTS, classify, majority, summarize, windows


def test_half_open_window_and_inclusive_previous_motion():
    starts = np.array([100, 260, 500, 700])
    ends = np.array([170, 300, 520, 740])
    ids, keep, slots = windows(starts, ends, np.array([0, 420]), 800)
    assert ids.tolist() == [0, 0, 1, 1]
    # Event two touches the prior end. Event three straddles an instruction.
    assert keep.tolist() == [True, False, False, True]
    assert slots.tolist() == [*range(10, 70), *range(610, 670)]
    with pytest.raises(ValueError, match="clock"):
        windows(starts, ends, np.array([0]), 730)


def scene():
    # Calibration turns +z to +x. Headset then turns +x to +y.
    q = np.sqrt(0.5)
    calibration = np.array([0, q, 0, q])
    goggles = np.tile([3.0, -2, 1, 0, 0, q, q], (60, 1))
    gaze = np.zeros((60, 18))
    gaze[:, 2:5] = [40, 0, 100]
    gaze[:, 17] = 0.6
    objects = np.tile([0.0, -2, 1], (60, len(OBJECTS), 1))
    objects[:, :3] = [[0, 1, -0.4], [0, 1, 0], [0.2, 0, 0]]
    return gaze, calibration, goggles, objects + goggles[:, None, :3]


def test_eye_head_and_position_disagree_in_world_coordinates():
    gaze, calibration, goggles, objects = scene()
    calls, frames = classify(gaze, calibration, goggles, objects)
    assert calls.tolist() == [list(OBJECTS[:3])]
    assert frames["usable"] == 60
    gaze[:, 2:5] *= 0.01
    mirrored, _ = classify(gaze, -calibration, goggles * [1, 1, 1, -1, -1, -1, -1], objects)
    assert mirrored.tolist() == calls.tolist()
    goggles[0, 3:] = 0
    with pytest.raises(ValueError, match="pose"):
        classify(gaze, calibration, goggles, objects)


def test_missing_gaze_and_ambiguous_directions():
    gaze, calibration, goggles, objects = scene()
    gaze[:10, 4] = -1
    gaze[10:30, 17] = 0.599
    objects[:, 4] = objects[:, 0]
    calls, frames = classify(gaze, calibration, goggles, objects)
    assert frames["invalid_depth"] == 10 and frames["low_confidence"] == 20
    assert frames["gaze_ambiguous"] == 30
    assert calls.tolist() == [["no_votes", OBJECTS[1], OBJECTS[2]]]
    gaze[30, 17] = np.nan
    calls, _ = classify(gaze, calibration, goggles, objects)
    assert calls.tolist() == [["insufficient", "insufficient", OBJECTS[2]]]


def test_no_first_index_tie_break_or_dropping_uncertain_slots():
    votes = np.full((3, 60), -1)
    votes[:, :30] = 1
    votes[0, 30:] = 2
    votes[2, 30] = 1
    assert majority(votes, np.ones_like(votes, bool)).tolist() == ["tie", "no_majority", OBJECTS[1]]


def test_exact_shuffle_agrees_with_brute_force_with_repeats_and_misses():
    refs = ["a", "a", "b", "c", "d"]
    calls = ["c", "c", "a", "absent", "no_votes"]
    margins = ((1, 0), (1, 0), (1, 2), (2, 1))
    brute = Counter(sum(a == b for a, b in zip(calls, p, strict=True)) for p in permutations(refs))
    assert assignments(margins) == tuple(brute[i] for i in range(6))
    # A correct singleton is fixed, each two-slot block adds either zero or two.
    result = shuffle({((1, 1),): 1, ((1, 1), (1, 1)): 2})
    assert result == {"expected": 3, "central_95": [1, 5]}


def test_separate_instruction_rows_even_when_task_types_repeat():
    a, b = OBJECTS[:2]
    groups = [
        (np.array([a]), np.array([[b, a, b]])),
        (np.array([b]), np.array([[a, b, a]])),
        (np.array([a, b]), np.array([[a, a, a], ["no_votes", b, b]])),
    ]
    summary, hist = summarize(groups, Counter())
    assert summary["gaze"]["matches"] == 1 and summary["nearest"]["matches_on_gaze_calls"] == 1
    assert summary["expected"] == shuffle(hist)["expected"] == 0.5


def test_public_counts_reconstruct_shuffle_and_reject_drift():
    result = verify()
    assert result["shuffle"] == {"expected": 232.342857, "central_95": [205, 260]}
    assert result["events"] == 1435 and result["matches"]["gaze"] == 885
    data = json.loads((ROOT / "docs/mogaze.json").read_bytes())
    data["margins"][0][0] += 1
    with pytest.raises(ValueError, match="Shuffle"):
        check(data)
    data["participants"]["p4"]["gaze"]["overlap"] = 0
    with pytest.raises(ValueError, match="Motion"):
        check(data)
