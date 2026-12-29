"""Synthetic head rotations and nominal clocks. No eye recordings required."""

import json

import numpy as np
import pytest

from scripts.head_check import ROOT, check, verify
from tools.head_control.study import apply, episode, rigid_control, rotations, statuses


def samples(angles):
    # Translate slightly between samples so that valid still poses remain distinguishable.
    a = np.radians(np.asarray(angles, dtype=float))
    index = np.arange(len(a))
    z = np.zeros(len(a))
    xyz = np.column_stack([0.4 + index * 0.001, z, z])
    q = np.column_stack([z, z, np.sin(a / 2), np.cos(a / 2)])
    gaze = np.column_stack([np.cos(a), np.sin(a), z])
    mid = xyz + 0.02 * gaze
    lateral = np.column_stack([-np.sin(a), np.cos(a), z])
    return dict(
        head_pose=np.column_stack([xyz, q]),
        left_eye_position=mid - 0.03 * lateral,
        right_eye_position=mid + 0.03 * lateral,
        direction=gaze,
        valid=np.ones((len(a), 2)),
        device_time=index / 30,
        surface_id=z.copy(),
        surface_point=np.zeros((len(a), 2)),
    )


def test_xyzw_rotates_counterclockwise_and_sign_is_irrelevant():
    d = samples([90, 90, -90, 180])
    q = d["head_pose"][:, 3:]
    q[1] *= -1
    r = rotations(q)
    v = apply(r, np.array([1.0, 0.0, 0.0]))
    np.testing.assert_allclose(v, [[0, 1, 0], [0, 1, 0], [0, -1, 0], [-1, 0, 0]], atol=1e-14)
    np.testing.assert_allclose(apply(r.transpose(0, 2, 1), v), np.tile([1, 0, 0], (4, 1)), atol=1e-14)


def test_orders_of_rotation_checked_against_eye_positions():
    d = samples(np.linspace(-60, 60, 90))
    spreads = rigid_control(d, statuses(d))
    assert all(item["sensor"] == 0 and item["world"] > 1 for item in spreads.values())
    d["head_pose"][:, 3:6] *= -1
    with pytest.raises(ValueError, match="Ambiguous"):
        rigid_control(d, statuses(d))


def test_not_enough_movement_to_check_convention():
    d = samples([0] * 60)
    with pytest.raises(ValueError, match="Ambiguous"):
        rigid_control(d, statuses(d))


@pytest.mark.parametrize("angle", [12, 90, 179])
def test_independent_hypotheses_and_no_test_calibration(angle):
    d = samples([0] * 30 + [angle] * 31)
    result = episode(d, statuses(d), True)
    assert result["head"]["median"] == 0
    assert result["world"]["median"] == angle
    assert result["at_least10"]["n"] == 31
    assert result["under10"]["head"]["median"] is None
    assert result["seconds"][-1] == dict(second=2, n=1, frames=1, head=0, world=angle)
    d["direction"][30:] = [1, 0, 0]
    reverse = episode(d, statuses(d), True)
    assert reverse["head"]["median"] == angle
    assert reverse["world"]["median"] == 0


def test_unmeasured_second_is_preserved():
    d = samples([0] * 61)
    d["valid"][30:60, 0] = 0
    d["head_pose"][60, 3:] *= -1
    result = episode(d, statuses(d), True)
    assert result["seconds"][0] == dict(second=1, n=0, frames=30, head=None, world=None)
    assert result["under10"]["n"] == 1
    assert result["test"]["eyes"] == 30


def test_minimum_calibration_is_fixed_in_time():
    d = samples([0] * 71)
    d["valid"][:21] = 0
    assert episode(d, statuses(d), True)["available"] is False
    d["valid"][20] = 1
    result = episode(d, statuses(d), True)
    assert result["calibration"]["used"] == 10
    assert result["test"]["used"] == 41


def test_motion_is_relative_to_first_valid_pose_and_centre_is_secondary():
    d = samples([0] + [20] * 29 + [12, 33, 20, 20, 20])
    d["valid"][0] = 0
    d["surface_id"][30] = 1
    d["surface_point"][31:] = [[0.05, 0], [0.03, 0.04], [0, 0.051], [np.nan, 0]]
    result = episode(d, statuses(d), True)
    assert result["under10"]["n"] == 4 and result["at_least10"]["n"] == 1
    assert result["centre"]["n"] == 2
    assert result["test"]["used"] == 5


def test_timestamps_choose_nearest_slot_and_earlier_tie():
    d = samples([0] * 9)
    d["device_time"][1:4] = 2.95 / 30
    d["device_time"][4:6] = 4.5 / 30
    d["device_time"][6] = 6.8 / 30
    assert list(statuses(d)) == [
        "used",
        "duplicate",
        "duplicate",
        "used",
        "used",
        "duplicate",
        "time",
        "used",
        "used",
    ]


def test_repeated_pose_compared_on_distinct_device_times():
    d = samples([0] * 6)
    d["device_time"][1:3] = 1 / 30
    d["head_pose"][1:4] = d["head_pose"][1]
    d["valid"][3] = 0
    assert list(statuses(d)) == ["used", "used", "duplicate", "stale", "used", "used"]


def test_missing_or_invalid_signals_do_not_count_as_direction_hits():
    d = samples([0] * 10)
    d["head_pose"][0, 2] = np.nan
    d["head_pose"][1, 6] = 0.8
    d["head_pose"][2, :3] = 0
    d["left_eye_position"][3] = d["right_eye_position"][3]
    d["valid"][4] = [1, 0]
    d["left_eye_position"][5] = np.nan
    d["direction"][6] = 0
    d["direction"][7] = np.nan
    d["left_eye_position"][8, 0] += 1
    d["right_eye_position"][8, 0] += 1
    assert list(statuses(d)) == ["pose"] * 3 + ["eyes"] * 3 + ["direction"] * 2 + ["eyes", "used"]


@pytest.mark.parametrize("time", [-1, np.nan, np.inf])
def test_indeterminate_device_clock_aborts(time):
    d = samples([0] * 8)
    d["device_time"][1] = time
    with pytest.raises(ValueError, match="clock"):
        statuses(d)


@pytest.mark.parametrize(
    "path",
    [
        "steady.test.stale",
        "steady.calibration.frames",
        "steady.head.within5",
        "steady.under10.n",
        "steady.at_least10.world.within5",
        "changing.world.p90",
        "steady.centre.head.within10",
        "changing.seconds.0.n",
        "rms_mm.eye_baseline.sensor",
    ],
)
def test_recomposition_catches_inconsistency(path):
    data = json.loads((ROOT / "docs/head-control.json").read_bytes())
    row = data
    *keys, last = path.split(".")
    for key in keys:
        row = row[int(key) if key.isdigit() else key]
    row[last] += 1 if last == "within5" else 999
    with pytest.raises(ValueError):
        check(data)


@pytest.mark.parametrize("name", ["head-control.json", "head-control-protocol.md"])
def test_crlf_allowed_and_changes_locked(tmp_path, name):
    folder = tmp_path / "docs"
    folder.mkdir()
    for item in ("head-control.json", "head-control-protocol.md"):
        raw = (ROOT / "docs" / item).read_bytes().replace(b"\r\n", b"\n")
        (folder / item).write_bytes(raw.replace(b"\n", b"\r\n"))
    assert verify(tmp_path) == verify()
    (folder / name).write_bytes((folder / name).read_bytes() + b" ")
    with pytest.raises(ValueError, match="Changed"):
        verify(tmp_path)
