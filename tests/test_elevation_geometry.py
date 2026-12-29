"""Synthetic Gaze4HRI arrays only. No images or participant data needed."""

import json
import math

import numpy as np
import pytest

from tools.elevation.geometry import REQUIRED, compare, select

NEUTRAL = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]])
EPOCH = 1_700_000_000_000.0


def trial(times=(0, 500, 1000, 1500, 2000), ray=(1, 0, -1), rotation=NEUTRAL):
    t = EPOCH + np.array(times, dtype=float)
    eye = np.array([0.75, 0.1, 1.2])
    calibration = np.array([0.1, -0.05, 0.02])
    head = np.eye(4)
    head[:3, :3] = rotation
    head[:3, 3] = eye - rotation @ calibration
    table = np.eye(4)
    table[:3, :3] = NEUTRAL
    table[:3, 3] = [1, 0, 0.2]

    def stream(values):
        return np.column_stack((t, np.tile(values.ravel(), (len(t), 1))))

    return {
        "rgb_timestamps": t,
        "blink_annotations": np.ones(len(t), dtype=np.int16),
        "head_bboxes": np.array([[50 + i, 40, 100, 120, 7, i] for i in reversed(range(len(t)))]),
        "eye_positions": stream(eye),
        "target_positions": stream(eye + ray),
        "head_poses": stream(head),
        "camera_poses": stream(np.eye(4)),
        "table_pose": table,
        "eye_position_in_head_frame": calibration,
    }


def test_temporal_midpoint_is_independent_of_index_target_and_bbox_row_order():
    arrays = trial(times=(0, 100, 200, 503, 1000), ray=(3, 4, -5))
    assert set(arrays) == set(REQUIRED)
    sample = select(arrays)
    assert sample["frame_index"] == 3
    assert sample["frame_count"] == 5
    assert sample["timestamp_ms"] == EPOCH + 503
    assert sample["midpoint_offset_ms"] == 3
    assert sample["bbox"] == [53, 40, 100, 120]
    assert sample["target_elevation_deg"] == pytest.approx(45)
    assert sample["target_yaw_deg"] == pytest.approx(53.130102)
    assert sample["target_distance_m"] == pytest.approx(math.sqrt(50))
    assert sample["target_depth_m"] == 3
    assert sample["target_table_m"] == pytest.approx([2.75, -4, -4.1])
    assert sample["head_elevation_deg"] == sample["head_yaw_deg"] == 0
    assert sample["eye_calibration_error_mm"] == pytest.approx(0)
    arrays["target_positions"][:, 1] += 10
    assert select(arrays)["frame_index"] == 3
    json.dumps(sample, allow_nan=False)


@pytest.mark.parametrize("label", [0, 2, 3])
def test_only_explicit_open_qualifies_inclusive_window_earlier_tie(label):
    arrays = trial()
    arrays["blink_annotations_by_eray"] = arrays.pop("blink_annotations")
    arrays["blink_annotations_by_eray"][2] = label
    sample = select(arrays)
    assert sample["frame_index"] == 1
    assert sample["midpoint_offset_ms"] == -500
    arrays["blink_annotations_by_eray"][1] = 0
    assert select(arrays)["midpoint_offset_ms"] == 500
    arrays["blink_annotations_by_eray"][3] = 2
    with pytest.raises(ValueError, match="No annotated open"):
        select(arrays)


def test_midpoint_tie_at_sub_epoch_precision():
    # Exact midpoint is between two representable absolute timestamps.
    ulp = np.spacing(EPOCH)
    arrays = trial(times=(0, 500 - ulp, 500, 1000 - ulp))
    sample = select(arrays)
    assert sample["frame_index"] == 1
    assert sample["midpoint_offset_ms"] == -ulp / 2


def test_blink_ambiguity_and_invalid_labels_fail_closed():
    arrays = trial()
    arrays["blink_annotations_by_berk"] = arrays.pop("blink_annotations")
    assert select(arrays)["frame_index"] == 2
    arrays["blink_annotations_by_gorkem"] = np.ones(5)
    with pytest.raises(ValueError, match="exactly one blink"):
        select(arrays)
    del arrays["blink_annotations_by_berk"]
    arrays["blink_annotations_by_gorkem"][2] = 1.5
    with pytest.raises(ValueError, match="valid blink"):
        select(arrays)


def test_independent_nearest_samples_ties_and_signed_sync_diagnostics():
    arrays = trial()
    for key, offset in (("eye_positions", -2), ("camera_poses", 10), ("head_poses", 7)):
        arrays[key] = arrays[key][[2]]
        arrays[key][0, 0] += offset
    targets = arrays["target_positions"][[2, 2]]
    targets[:, 0] += [-4, 4]
    targets[1, 1] += 10
    arrays["target_positions"] = targets
    sample = select(arrays)
    assert sample["max_sync_error_ms"] == 10
    assert sample["sync_offsets_ms"] == {
        "eye_positions": -2,
        "head_poses": 7,
        "camera_poses": 10,
        "target_positions": -4,
    }
    assert sample["target_depth_m"] == 1


@pytest.mark.parametrize("key", ["eye_positions", "head_poses", "camera_poses", "target_positions"])
def test_unaligned_stream_never_causes_reselection(key):
    arrays = trial()
    arrays[key][2, 0] -= 10.001
    with pytest.raises(ValueError, match=key):
        select(arrays)
    arrays[key][2, 0] = arrays[key][1, 0]
    with pytest.raises(ValueError, match="strictly increasing"):
        select(arrays)


@pytest.mark.parametrize(
    "box", [[0, 0, 0, 5], [3, 3, 2, 5], [-1, 2, 3, 5], [2, 3, 1921, 5], [2, 3, 5, 1081]]
)
def test_invalid_selected_box_never_causes_reselection(box):
    arrays = trial()
    arrays["head_bboxes"][2, :4] = box
    with pytest.raises(ValueError, match="outside"):
        select(arrays)


def test_ambiguous_or_missing_track_rejected_and_image_edges_allowed():
    arrays = trial()
    boxes = arrays["head_bboxes"]
    boxes[2, :4] = [0, 0, 1920, 1080]
    assert select(arrays)["bbox"] == [0, 0, 1920, 1080]
    boxes[0, 4] += 1
    with pytest.raises(ValueError, match="track"):
        select(arrays)
    for bad in (np.delete(boxes, [0, 2], axis=0), boxes[[2, 2]]):
        arrays["head_bboxes"] = bad
        with pytest.raises(ValueError, match="exactly one head box"):
            select(arrays)


@pytest.mark.parametrize("key", REQUIRED)
def test_missing_inputs_are_reported(key):
    arrays = trial()
    del arrays[key]
    with pytest.raises(ValueError):
        select(arrays)


@pytest.mark.parametrize("component,value", [(0, -1), (3, np.nan), (15, 0), (0, 1.01)])
def test_pose_rejects_reflection_nonfinite_invalid_homogeneous_row_and_scale(component, value):
    arrays = trial()
    arrays["head_poses"][2, component + 1] = value
    with pytest.raises(ValueError, match="head"):
        select(arrays)


def test_rotation_and_instructed_ray_change_together():
    # 30 degrees down and 90 left, expressed in world coordinates.
    c = math.sqrt(3) / 2
    rotated = np.array([[0, -1, 0], [c, 0, 0.5], [-0.5, 0, c]]) @ NEUTRAL
    a = select(trial(ray=(1, 0, 0)))
    b = select(trial(ray=2 * rotated[:, 0], rotation=rotated))
    result = compare(a, b)
    assert result["target_elevation_delta_deg"] == pytest.approx(30)
    assert result["head_elevation_delta_deg"] == pytest.approx(30)
    assert result["head_yaw_delta_deg"] == pytest.approx(90)
    assert result["target_distance_delta_m"] == pytest.approx(1)
    assert result["target_depth_delta_m"] == pytest.approx(-1)
    assert result["target_angle_deg"] == pytest.approx(90)
    assert result["target_in_head_angle_deg"] == pytest.approx(0)
    assert result["target_in_head_elevation_delta_deg"] == pytest.approx(0)
    assert result["head_rotation_deg"] == pytest.approx(math.degrees(math.acos((c - 1) / 2)))
    assert result["eye_shift_mm"] == 0
    json.dumps(result, allow_nan=False)


def test_roll_changes_full_rotation_and_head_relative_target_even_with_identical_forward_axes():
    a = select(trial())
    b = select(trial(rotation=NEUTRAL @ NEUTRAL))
    result = compare(a, b)
    assert result["head_yaw_delta_deg"] == result["head_elevation_delta_deg"] == 0
    assert result["head_rotation_deg"] == 90
    assert result["target_angle_deg"] == 0
    assert result["target_in_head_angle_deg"] == pytest.approx(60)
    assert result["target_in_head_elevation_delta_deg"] == pytest.approx(-45)
    assert all(value == 0 for value in compare(a, a).values())


def test_yaw_wrap_and_camera_change():
    a = select(trial(ray=(-1, 1, 0)))
    second = trial(ray=(-1, -1, 0))
    second["camera_poses"][2, 1:] = np.diag([-1, -1, 1, 1]).ravel()
    second["camera_poses"][2, 4] = 0.005
    b = select(second)
    assert compare(a, b)["target_yaw_delta_deg"] == 90
    assert compare(b, a)["target_yaw_delta_deg"] == -90
    assert compare(a, b)["camera_rotation_deg"] == 180
    assert compare(a, b)["camera_shift_mm"] == 5
