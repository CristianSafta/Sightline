"""Paired replay checks using invented data and anonymous counts."""

import json

import numpy as np
import pytest

from scripts.gaze_refresh import ROOT, check, check_group, summarize, verify
from tools.mogaze.refresh import (
    OBJECTS,
    mild_motion,
    paired_slots,
    replay,
    stable_scene,
    summarize_pairs,
)


def fixture(n=1):
    quaternion = np.array([0.0, 0, 0, 1])
    head = np.tile(np.r_[0, 0, 0, quaternion], (n, 120, 1))
    eyes = np.zeros((n, 120, 18))
    eyes[:, :, 4] = eyes[:, :, 17] = 1
    eyes[:, :60, 2] = 0.5
    candidates = np.tile([[i / 2, 0.0, 1] for i in range(10)], (n, 120, 1, 1))
    return eyes, quaternion, head, candidates


def test_window_never_crosses_instruction_or_prior_motion_and_uses_no_future_frames():
    starts, ends = np.array([100, 350, 620, 850]), np.array([200, 490, 670, 900])
    keep, index, lost = paired_slots(starts, ends, np.array([0, 475]), 950)
    assert keep.tolist() == [False, False, False, True]
    assert lost == dict(file_start=1, instruction=1, previous_motion=1)
    assert index.tolist() == [list(range(700, 820))]


def test_world_pose_of_the_prior_reading_does_not_change_prediction():
    eyes, q, head, centres = fixture()
    head[:, :60, :3] = 2
    head[:, :60, 3:] = [0, 1, 0, 0]
    centres[:, :60] = -1
    now, old, slots = replay(eyes, q, head, centres)
    assert (now[0], old[0]) == OBJECTS[:2]
    assert slots.tolist() == [[60, 0, 0, 0]]
    # Current headset translation must affect both methods.
    head[:, 60:, 0] = 0.5
    now, old, _ = replay(eyes, q, head, centres)
    assert (now[0], old[0]) == OBJECTS[1:3]
    head[:, 60:, 3:] = [0, 1, 0, 0]
    now, old, _ = replay(eyes, q, head, centres)
    assert now[0] == old[0] == "no_votes"


def test_mask_is_the_intersection_even_when_both_streams_alone_would_pass():
    eyes, q, head, centres = fixture()
    eyes[0, :15, 4] = -1
    eyes[0, 75:90, 17] = 0.4
    now, old, slots = replay(eyes, q, head, centres)
    assert slots.tolist() == [[30, 15, 15, 0]]
    assert (now[0], old[0]) == OBJECTS[:2]
    eyes[0, 90, 2] = np.nan
    now, old, slots = replay(eyes, q, head, centres)
    assert slots.tolist() == [[29, 15, 16, 0]]
    assert now[0] == old[0] == "insufficient"


def test_large_pose_changes_and_scene_instability_use_every_slot_and_object():
    _, _, head, centres = fixture(4)
    centres[1, 119, -1, 1] = 0.0201
    centres[2, 0, 2, 1] = 0.021
    centres[3, 59, 0, 1] = 0.02
    assert stable_scene(centres).tolist() == [True, False, False, True]
    head[0, 60:, 3:] *= -1
    head[:2, 60, 0] = [0.1, 0.11]
    angle = np.deg2rad(11 / 2)
    head[2:, 119, 3:] = [np.sin(angle), 0, 0, np.cos(angle)]
    head[3, 59, 0] = 0.10001
    mild, losses = mild_motion(head)
    assert mild.tolist() == [True, False, False, False]
    assert losses == dict(translation=1, rotation=1, both=1)


def test_pair_table_distinguishes_switches_from_abstentions():
    a, b = OBJECTS[:2]
    current = np.array([a, a, a, b, "no_votes"])
    earlier = np.array([a, b, "tie", b, a])
    row = summarize_pairs(np.array([a] * 5), current, earlier, np.tile([60, 0, 0, 0], (5, 1)))
    check_group(row)
    assert row["table"] == [[1, 1, 1], [0, 1, 0], [1, 0, 0]]
    result = summarize(row)
    assert result["both_called"] == 3 and result["current_on_both"] == 2
    assert result["earlier_on_both"] == 1 and result["gain_pp"] == 20


def test_aggregate_checks_without_raw_data():
    result = verify()
    assert result["eligible"]["current_only"] == 677
    assert result["eligible"]["earlier_only"] == 24
    assert result["mild"]["events"] == 11
    data = json.loads((ROOT / "docs/gaze-refresh.json").read_bytes())
    data["total"]["eligible"]["slots"]["usable"] += 1
    with pytest.raises(ValueError, match="Shared slot"):
        check(data)
