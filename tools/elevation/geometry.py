"""Select a single Gaze4HRI still and describe its instructed target.

The recorded eye position is a headband-derived midpoint. The ray to the
marker describes an instruction. Neither fixation nor eye rotation is observed.

Conventions follow GazeForHRI/Gaze4HRI at 778d39a1eb3b0249ee8d514b9786ad292a9d8d66
(data_collector.py, config.py, head_gaze_conflict_vs_error.py, head_detection.py,
blink_annotation.py). Times are milliseconds. World axes are forward, left, up.
Local head axes are forward, up, right. Poses map local to world. Here, positive
elevation means down, positive yaw means left, and angles are in degrees.
"""

import math

import numpy as np

REQUIRED = (
    "rgb_timestamps",
    "blink_annotations",
    "head_bboxes",
    "eye_positions",
    "target_positions",
    "head_poses",
    "camera_poses",
    "table_pose",
    "eye_position_in_head_frame",
)
WINDOW_MS = 500.0
MAX_SYNC_MS = 10.0  # One nominal 100 Hz motion capture period.


def _numeric(arrays: dict[str, np.ndarray], key: str) -> np.ndarray:
    if key not in arrays or np.asarray(arrays[key]).dtype.kind not in "iuf":
        raise ValueError(f"Missing or nonnumeric {key}")
    return np.asarray(arrays[key], dtype=np.float64)


def _check_times(times: np.ndarray, key: str) -> None:
    if times.ndim != 1 or not times.size or not np.isfinite(times).all() or (np.diff(times) <= 0).any():
        raise ValueError(f"Expected finite, strictly increasing timestamps for {key}")


def _frame(times: np.ndarray, arrays: dict[str, np.ndarray], anchor_ms: float) -> tuple[int, float]:
    _check_times(times, "rgb_timestamps")
    keys = [k for k in arrays if k == "blink_annotations" or k.startswith("blink_annotations_by_")]
    if len(keys) != 1:
        raise ValueError("Expected exactly one blink annotation stream")
    labels = _numeric(arrays, keys[0])
    if labels.shape != times.shape or not np.isin(labels, (0, 1, 2, 3)).all():
        raise ValueError("Expected one valid blink annotation per RGB frame")

    # Subtract the epoch before halving the span. Argmin keeps the earlier tie.
    elapsed = times - times[0]
    offsets = elapsed - elapsed[-1] / 2
    # 0 unlabeled, 1 open, 2 uncertain, 3 closed.
    distance = np.abs(offsets - anchor_ms)
    candidates = np.flatnonzero((labels == 1) & (distance <= WINDOW_MS))
    if not candidates.size:
        origin = "RGB midpoint" if not anchor_ms else "specified anchor"
        raise ValueError(f"No annotated open frame within 500 ms of {origin}")
    index = int(candidates[np.argmin(distance[candidates])])
    return index, float(offsets[index])


def _box(boxes: np.ndarray, index: int, count: int) -> list[int]:
    # The last two columns are track ID and zero-based RGB frame index.
    if boxes.ndim != 2 or boxes.shape[1] != 6 or not np.isfinite(boxes).all() or (boxes % 1).any():
        raise ValueError("Expected integer head_bboxes with six columns")
    indices = boxes[:, 5]
    if (indices < 0).any() or (indices >= count).any() or np.unique(boxes[:, 4]).size != 1:
        raise ValueError("Invalid head track or frame indices")
    rows = boxes[indices == index]
    if len(rows) != 1:
        raise ValueError("Expected exactly one head box for selected RGB frame")
    x1, y1, x2, y2 = map(int, rows[0, :4])
    if not (0 <= x1 < x2 <= 1920 and 0 <= y1 < y2 <= 1080):
        raise ValueError("Selected head box empty or outside 1920 × 1080 frame")
    return [x1, y1, x2, y2]


def _nearest(stream: np.ndarray, key: str, width: int, timestamp: float) -> tuple[np.ndarray, float]:
    if stream.ndim != 2 or stream.shape[1] != width:
        raise ValueError(f"Expected {width} columns for {key}")
    _check_times(stream[:, 0], key)
    offsets = stream[:, 0] - timestamp
    i = np.argmin(np.abs(offsets))
    if abs(offsets[i]) > MAX_SYNC_MS or not np.isfinite(stream[i, 1:]).all():
        raise ValueError(f"No valid synchronized sample for {key}")
    return stream[i, 1:], float(offsets[i])


def _pose(matrix: np.ndarray, key: str) -> np.ndarray:
    if matrix.shape != (4, 4) or not np.isfinite(matrix).all():
        raise ValueError(f"Invalid {key} pose")
    r = matrix[:3, :3]
    if (
        not np.allclose(matrix[3], [0, 0, 0, 1], rtol=0, atol=1e-6)
        or not np.allclose(r.T @ r, np.eye(3), rtol=0, atol=1e-6)
        or np.linalg.det(r) <= 0
    ):
        raise ValueError(f"Expected proper rigid transform for {key}")
    return matrix


def _angles(direction: np.ndarray) -> tuple[float, float]:
    x, y, z = direction
    horizontal = math.hypot(x, y)
    if horizontal < 1e-12:
        raise ValueError("Undefined yaw for zero or vertical direction")
    return math.degrees(math.atan2(-z, horizontal)), math.degrees(math.atan2(y, x))


def _angle_between(a: np.ndarray, b: np.ndarray) -> float:
    return math.degrees(math.atan2(np.linalg.norm(np.cross(a, b)), a @ b))


def select(arrays: dict[str, np.ndarray], *, anchor_ms: float = 0.0) -> dict:
    """Return JSON-safe private measurements for a trial or raise ValueError.

    Accept one blink_annotations array or a single blink_annotations_by_* array.
    Select by time (anchor_ms relative to RGB midpoint) and blink label. Subsequent validation
    failures exclude the sample without searching for a more favorable frame.
    Each timed stream supplies its nearest observation, ties going to the earlier
    timestamp. This preserves actual rotations and avoids assuming row alignment.
    """
    times = _numeric(arrays, "rgb_timestamps")
    if not math.isfinite(anchor_ms):
        raise ValueError("Non-finite anchor")
    index, offset = _frame(times, arrays, anchor_ms)
    timestamp = float(times[index])
    bbox = _box(_numeric(arrays, "head_bboxes"), index, len(times))
    rows, offsets = {}, {}
    for key, width in (
        ("eye_positions", 4),
        ("target_positions", 4),
        ("head_poses", 17),
        ("camera_poses", 17),
    ):
        rows[key], offsets[key] = _nearest(_numeric(arrays, key), key, width, timestamp)

    head = _pose(rows["head_poses"].reshape(4, 4), "head")
    camera = _pose(rows["camera_poses"].reshape(4, 4), "camera")
    table = _pose(_numeric(arrays, "table_pose"), "table")
    calibration = _numeric(arrays, "eye_position_in_head_frame")
    if calibration.shape != (3,) or not np.isfinite(calibration).all():
        raise ValueError("Invalid eye_position_in_head_frame")
    eye, target = rows["eye_positions"], rows["target_positions"]
    rotation, origin = head[:3, :3], head[:3, 3]
    ray = target - eye
    target_elevation, target_yaw = _angles(ray)
    head_elevation, head_yaw = _angles(rotation[:, 0])
    local_x, local_y, local_z = rotation.T @ ray
    local_elevation, local_yaw = _angles(np.array([local_x, -local_z, local_y]))
    return {
        "frame_index": index,
        "frame_count": len(times),
        "bbox": bbox,
        "timestamp_ms": timestamp,
        "midpoint_offset_ms": offset,
        "sync_offsets_ms": offsets,
        "max_sync_error_ms": max(map(abs, offsets.values())),
        "eye_world_m": eye.tolist(),
        "target_world_m": target.tolist(),
        "head_world_m": origin.tolist(),
        "camera_world_m": camera[:3, 3].tolist(),
        "head_rotation": rotation.tolist(),
        "camera_rotation": camera[:3, :3].tolist(),
        "target_table_m": (table[:3, :3].T @ (target - table[:3, 3])).tolist(),
        "eye_calibration_error_mm": float(1000 * np.linalg.norm(rotation @ calibration + origin - eye)),
        "target_elevation_deg": target_elevation,
        "target_yaw_deg": target_yaw,
        "head_elevation_deg": head_elevation,
        "head_yaw_deg": head_yaw,
        "target_in_head_elevation_deg": local_elevation,
        "target_in_head_yaw_deg": local_yaw,
        "target_distance_m": float(np.linalg.norm(ray)),
        "target_depth_m": float(ray[0]),
    }


def _rotation_change(a: np.ndarray, b: np.ndarray) -> float:
    # Full SO(3) geodesic, including roll. Skew and trace give 2 sin and
    # 2 cos of the angle, keeping precision near identical rotations.
    r = a.T @ b
    skew = r - r.T
    sine = math.hypot(skew[2, 1], skew[0, 2], skew[1, 0])
    return math.degrees(math.atan2(sine, np.trace(r) - 1))


def compare(first: dict, second: dict) -> dict[str, float]:
    """Compare two selections. Signed deltas are second minus first.

    Yaw uses the shortest signed arc. Rotation, shift and inter-ray angles
    are unsigned. The head-relative angle compares the two instructed rays
    after undoing the corresponding full head rotations.
    """
    result = {}
    for name in ("target", "head", "target_in_head"):
        elevation, yaw = f"{name}_elevation_deg", f"{name}_yaw_deg"
        result[f"{name}_elevation_delta_deg"] = second[elevation] - first[elevation]
        result[f"{name}_yaw_delta_deg"] = (second[yaw] - first[yaw] + 180) % 360 - 180
    for name in ("target_distance", "target_depth"):
        result[f"{name}_delta_m"] = second[f"{name}_m"] - first[f"{name}_m"]
    for name in ("eye", "head", "camera"):
        key = f"{name}_world_m"
        result[f"{name}_shift_mm"] = float(1000 * np.linalg.norm(np.subtract(second[key], first[key])))

    a, b = np.asarray(first["head_rotation"]), np.asarray(second["head_rotation"])
    u = np.subtract(first["target_world_m"], first["eye_world_m"])
    v = np.subtract(second["target_world_m"], second["eye_world_m"])
    result["target_angle_deg"] = _angle_between(u, v)
    result["target_in_head_angle_deg"] = _angle_between(a.T @ u, b.T @ v)
    result["head_rotation_deg"] = _rotation_change(a, b)
    result["camera_rotation_deg"] = _rotation_change(
        np.asarray(first["camera_rotation"]), np.asarray(second["camera_rotation"])
    )
    return result
