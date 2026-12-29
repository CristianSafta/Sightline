"""Exercise the delayed check on invented tracks and the public aggregates only."""

import json

import numpy as np
import pytest

from scripts.delayed_check import ROOT, check, verify
from tools.mogaze.delayed import inspect, quiet_gaps, recording, summarize, timing
from tools.mogaze.delayed_geometry import N, Scene, locate


def scene(n=7401):
    # One move ends at 200. The last available frame is exactly the 60-second check.
    objects = np.zeros((n, N, 3))
    objects[:, :, 2] = 0.05
    fixtures = np.zeros((n, 3, 7))
    fixtures[:, :, 6] = 1
    fixtures[:, :, 0] = [0, 2, 4]
    # Before departure the shelf maps local +x to world +y. Later it translates and turns.
    fixtures[:100, 1, 5:] = np.sqrt(0.5)
    fixtures[100:, 1, 0] += 0.3
    objects[:100, 0, :2] = [2, 0.20]
    objects[-30:, 1, 0] = 2.5
    moving = np.zeros((n, N), bool)
    moving[100:201, 0] = True
    boxes = np.array([[0, 0.4, 0.4, 0], [1, 0.30, 0.12, 0], [2, 0.20, 0.12, 0]])
    return Scene(
        objects,
        fixtures,
        boxes,
        moving,
        np.array([100]),
        np.array([200]),
        np.array([0]),
        np.array([0, 300]),
        np.array([0, 1]),
    )


def observation(data):
    return inspect(
        0,
        1,
        0,
        data.window(40),
        data.window(231),
        data.window(7371),
        0.10,
        0.05,
        0.02,
        (True, None, False, False),
    )


def test_shelf_relative_spot_and_clipped_deadlines():
    data = scene()
    assert np.allclose(data.window(40).median[0, 1], [0.2, 0, 0.05])
    data.fixtures[:100, 1, 3:] *= -1
    assert np.allclose(data.window(40).median[0, 1], [0.2, 0, 0.05])
    result = recording(data)
    main = result["total"]["primary"]
    assert main["spot"] == dict(paired=1, original=0, other_only=1, empty=0, other_away=1)
    assert main["isolated_same_type"] == main["spot"]
    assert main["locations"]["destination"] == 1
    assert main["observed"] == 1 and result["other_delays"]["120"]["clipped"] == 1
    assert result["common_delays"]["60"]["spot"]["paired"] == 0
    assert recording(scene(7400))["total"]["primary"]["clipped"] == 1
    assert data.window(-1) is None and data.window(7372) is None


def test_same_type_ties_and_initially_shared_spots():
    data = scene()
    data.objects[-30:, 1, 0] = 0
    data.objects[-30:, 4, 0] = 2.5  # A plate in a cup's spot.
    data.objects[:100, 4, :2] = [2, 0.14]
    result = summarize([observation(data)])
    assert result["spot"]["other_only"] == result["same_type"]["empty"] == 1
    assert result["isolated"]["paired"] == 0
    # Original and another object both in range. The original is present.
    data.objects[-30:, 0, 0] = 2.45
    result = summarize([observation(data)])
    assert result["spot"]["original"] == result["same_type"]["original"] == 1
    assert result["locations"]["source"] == 1


def test_motion_blocks_only_the_affected_readings():
    data = scene()
    data.moving[-30:, 2] = True  # Another ID far from the spot.
    assert observation(data).paired
    data.objects[-1, 2, 0] = 2.5  # One frame inside the sphere suffices.
    result = summarize([observation(data)])
    assert result["blocked"] == 1 and not result["spot"]["paired"]
    data.moving[-1, 0] = True
    result = summarize([observation(data)])
    assert result["locations"]["moving"] == 1 and result["blocked"] == 0
    data.moving[-1, 0] = False
    data.objects[-1, 0, 0] += 0.021
    assert observation(data).location == "unstable"


def test_lower_shelf_levels_height_and_ambiguous_assignments():
    boxes = np.array([[0, 0.4, 0.4, 0], [1, 0.3, 0.1, 0.5], [1, 0.3, 0.1, -0.5], [2, 0.2, 0.1, 0]])
    positions = np.ones((5, 3, 3)) * 5
    positions[:, 1] = [[0, 0, -0.4], [0, 0, -0.6], [0, 0, -0.2], [0, 0.13, 0.5], [0, 0, 0.5]]
    positions[-1, 2] = [0, 0, 0]
    assert locate(positions, boxes, 0.05).tolist() == [1, -1, -1, 1, -1]
    assert locate(positions, boxes, 0).tolist() == [1, -1, -1, -1, -1]


def test_timing_includes_deadline_and_excludes_end_stamp():
    later = np.array([205, 210, 215])
    assert timing(200, 204, later, np.array([200])) == (False, None, False, False)
    assert timing(200, 205, later, np.array([200, 205])) == (True, 5, False, True)
    assert timing(200, 210, later, np.array([200, 210])) == (True, 5, True, False)
    # File edges, a 419-frame gap, a 423-frame gap and an exactly 420-frame gap.
    gaps = quiet_gaps(np.array([420, 921, 1425]), np.array([501, 1001, 1500]), 1921)
    assert list(gaps) == [0, 1003, 1501]


def test_delayed_public_totals_and_digest():
    result = verify()
    assert (result["departures"], result["observed"], result["paired"]) == (951, 925, 868)
    assert result["repeated"] == 580
    assert result["other_only"] == 274 and result["original"] == 72
    assert result["other_pct"] == 31.57 and result["occupied_other_pct"] == 79.19
    assert result["participant_mean_pct"] == 31.08


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("participants.p3.primary.spot.empty", "Spot partition"),
        ("total.primary.repeat.multiple", "Follow-up accounting"),
        ("total.primary.locations_with_repeat.source", "Later location"),
        ("diagnostics.other_ids.same", "Diagnostic denominators"),
        ("common_radii.15.source", "Radius ordering"),
        ("common_delays.30.spot.original", "Spot partition"),
        ("other_radii.5.new_instruction", "Radius changed"),
        ("participants.p1.duration_frames", "Participant totals"),
    ],
)
def test_delayed_public_reconciliation_rejects_drift(path, message):
    data = json.loads((ROOT / "docs/delayed-check.json").read_bytes())
    row = data
    *parts, field = path.split(".")
    for key in parts:
        row = row[key]
    row[field] += 1
    with pytest.raises(ValueError, match=message):
        check(data)
