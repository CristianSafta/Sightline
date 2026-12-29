"""No real frames, labels, network, or model downloads. Optional local FP32 test."""

import json
from math import inf, nan

import numpy as np
import pytest

from tools.elevation import ov_gaze as ovg

BOX = (64, 64, 192, 192)
UNIT = (0.25, 0.25, 0.75, 0.75)
FACE = [0, 1, 0.5, *UNIT]
IMAGE = np.full((256, 256, 3), [60, 20, 5], dtype=np.uint8)
OTHER = np.full_like(IMAGE, [20, 10, 5])


def _ssd(*rows):
    return np.array(rows, dtype=np.float32).reshape(1, 1, len(rows), 7)


@pytest.fixture
def estimator(monkeypatch):
    # Fixed face and eye geometry. A synthetic red channel controls both pose and
    # gaze independently so the test distinguishes unaligned and shared-pose paths.
    calls = []

    def detect(inputs):
        image = inputs[0]
        assert image.shape == (1, 3, 300, 300) and image.dtype == np.float32
        assert image[0, 0, 0, 0] == 5  # BGR
        return [_ssd(FACE)]

    def pose(inputs):
        image = inputs[0]
        assert image.shape == (1, 3, 60, 60) and image.dtype == np.float32
        red = image[0, 2, 0, 0]
        values = [red / 2, red / 5, red / 4]
        return {f"angle_{k}_fc": np.array([[v]]) for k, v in zip("ypr", values, strict=True)}

    def landmarks(inputs):
        result = np.zeros((1, 70), dtype=np.float32)
        result[0, :8] = [0.25, 0.375, 0.375, 0.375, 0.625, 0.375, 0.75, 0.375]
        return [result]

    def gaze(inputs):
        assert set(inputs) == {"left_eye_image", "right_eye_image", "head_pose_angles"}
        for key in ("left_eye_image", "right_eye_image"):
            assert inputs[key].shape == (1, 3, 60, 60)
            assert inputs[key].dtype == np.float32
        angles = inputs["head_pose_angles"]
        assert angles.shape == (1, 3) and angles.dtype == np.float32
        calls.append(angles[0].tolist())
        vertical = -inputs["left_eye_image"][0, 2, 0, 0]
        return [np.array([[0.0, vertical, -100.0]], dtype=np.float32)]

    monkeypatch.setattr(ovg, "_compile", lambda _: [detect, pose, landmarks, gaze])
    return ovg.Elevation(), calls


def test_boxes_and_rounding():
    assert ovg._expand_face(BOX) == (56, 60, 203, 207)
    assert ovg._eye_box(np.array([11, 22]), np.array([21, 22])) == (7, 13, 25, 31)
    # OpenCV Point2i divides by integer 2, truncating the midpoint to (15, 21).
    assert ovg._eye_box(np.array([10, 21]), np.array([21, 21])) == (6, 12, 25, 31)


def test_unique_center_matches_with_inclusive_threshold():
    low = [0, 1, 0.49, *UNIT]
    other = [0, 1, 0.97, 0, 0, 0.1, 0.1]
    assert ovg._select_face(_ssd(other, FACE, low), IMAGE.shape, BOX) == ((56, 60, 203, 207), 0.5)
    with pytest.raises(ovg.Unresolved, match="multiple_faces"):
        ovg._select_face(_ssd(FACE, FACE), IMAGE.shape, BOX)
    with pytest.raises(ovg.Unresolved, match="no_face"):
        ovg._select_face(_ssd(FACE, low), IMAGE.shape, (0, 0, 128, 128))
    with pytest.raises(ovg.Unresolved, match="invalid_detection"):
        ovg._select_face(_ssd([0, 1, nan, *UNIT]), IMAGE.shape, BOX)


def test_vertical_sign_normalization_and_roll():
    assert ovg._down_deg([0, -3, -3], 0) == pytest.approx(45)
    assert ovg._down_deg([0, 2, 2], 0) == pytest.approx(-45)
    assert ovg._down_deg([1, 0, -1], 90) == pytest.approx(45)
    assert ovg._down_deg([1, 0, -1], -90) == pytest.approx(-45)
    for vector in ([0, 0, 0], [nan, 1, 2], [1, inf, 0]):
        with pytest.raises(ovg.Unresolved, match="invalid_gaze"):
            ovg._down_deg(vector, 0)


def test_pair_diagnostics_and_serialization(estimator):
    model, calls = estimator
    result = model.compare(IMAGE, OTHER, BOX, BOX)
    assert result["status"] == "ok"
    assert result["gaze"]["steeper"] == "a"
    assert result["pose_only"] == {"down_deg": [12.0, 4.0], "a_minus_b_deg": 8.0, "steeper": "a"}
    assert calls == [
        [30, 12, 0],
        [10, 4, 0],  # aligned
        [20, 8, 0],
        [20, 8, 0],  # mean pose
        [30, 12, 15],
        [10, 4, 5],  # unaligned
    ]
    # 147 px face, corners truncated to 92/111 and 147/166. Both eyes span
    # 19 px, giving a 34 px square. Midpoints truncate to 101 and 156.
    assert result["geometry"][0]["left_eye_xyxy"] == [84, 98, 118, 132]
    assert result["geometry"][0]["right_eye_xyxy"] == [139, 98, 173, 132]
    assert result == json.loads(json.dumps(result, allow_nan=False))
    assert model.compare_normalized(IMAGE, OTHER, UNIT, UNIT) == result
    assert model.predict(IMAGE, BOX)["down_deg"] == result["gaze"]["down_deg"][0]
    assert model.predict_normalized(IMAGE, UNIT) == model.predict(IMAGE, BOX)
    assert model.predict(IMAGE[:, ::-1], BOX) == model.predict(IMAGE, BOX)
    assert model.compare(IMAGE, OTHER, BOX, BOX) == result
    swapped = model.compare(OTHER, IMAGE, BOX, BOX)
    duplicate = model.compare(IMAGE, IMAGE, BOX, BOX)
    for key in ("gaze", "pose_only", "shared_pose", "unaligned"):
        assert swapped[key]["down_deg"] == result[key]["down_deg"][::-1]
        assert swapped[key]["steeper"] == "b"
        assert swapped[key]["a_minus_b_deg"] == -result[key]["a_minus_b_deg"]
        assert duplicate[key]["steeper"] == "tie"


@pytest.mark.parametrize(
    "box",
    [(1, 1, 1, 2), (0, 0, 1, inf), (nan, 1, 2, 2), (-1, 0, 1, 1), (0, 0, 1, 257), (0, 1), None],
)
def test_bad_head_is_not_a_fallback(estimator, box):
    model, _ = estimator
    assert model.predict(IMAGE, box) == {"status": "unresolved", "reason": "invalid_head"}
    assert model.predict_normalized(IMAGE, BOX) == {"status": "unresolved", "reason": "invalid_head"}


def test_failures_preserve_side_and_independent_diagnostics(estimator):
    model, _ = estimator
    assert model.compare(IMAGE, OTHER, BOX, (1, 1, 8, 8)) == {
        "status": "unresolved",
        "failures": {"b": "no_face"},
    }
    assert model.compare(IMAGE[:, :, 0], OTHER.astype(float), BOX, BOX) == {
        "status": "unresolved",
        "failures": {"a": "invalid_rgb", "b": "invalid_rgb"},
    }
    model._gaze = lambda x: [np.array([[0, -1, -1] if x["head_pose_angles"][0, 2] == 0 else [0, 0, 0]])]
    result = model.compare(IMAGE, OTHER, BOX, BOX)
    assert result["status"] == "ok"
    assert result["unaligned"] == {"steeper": "unresolved", "reason": "invalid_gaze"}
    good_landmarks = model._landmarks
    model._landmarks = lambda _: [np.zeros((1, 70))]
    assert model.predict(IMAGE, BOX)["reason"] == "collapsed_eye"
    model._landmarks = lambda _: [np.full((1, 70), np.nan)]
    assert model.predict(IMAGE, BOX)["reason"] == "invalid_landmarks"
    model._landmarks = good_landmarks
    model._pose = lambda _: {f"angle_{k}_fc": np.array([[np.inf]]) for k in "ypr"}
    assert model.predict(IMAGE, BOX)["reason"] == "invalid_pose"
    model._detect = lambda _: [_ssd([0, 1, 1, 0.0, 0.0, 0.9, 0.7])]
    assert model.predict(IMAGE, BOX)["reason"] == "face_out_of_bounds"


def test_eye_region_can_be_selected_before_unsealing_any_predictions(estimator):
    model, _ = estimator
    model._pose = model._gaze = lambda _: pytest.fail("Unrequested model")
    first, second = model.eye_boxes(IMAGE, BOX)
    assert first[0] < first[2] < second[0] < second[2]
    assert first[1] == second[1]


def test_no_guessing_or_clipped_eye():
    with pytest.raises(ovg.Unresolved, match="left_eye_out_of_bounds"):
        ovg._crop(IMAGE, (-1, 10, 20, 31), "left_eye")


def test_hashes_stop_bad_files_before_parsing(tmp_path):
    key = f"{ovg.FACE}.xml"
    with pytest.raises(ovg.SetupError, match="weight_unavailable"):
        ovg._verified(tmp_path, key)
    (tmp_path / key).write_bytes(b"X" * ovg.FILES[key][0])
    with pytest.raises(ovg.SetupError, match="weight_mismatch"):
        ovg._verified(tmp_path, key)


def _synthetic_eye(horizontal, vertical):
    """Analytic 60×60 BGR test tensor, with a fixed elliptical aperture."""
    y, x = np.indices((60, 60))
    patch = np.full((60, 60, 3), [117, 160, 204], dtype=np.uint8)
    aperture = ((x - 29.5) / 16.8) ** 2 + ((y - 29.5) / 6.0) ** 2 < 1
    patch[aperture] = [199, 202, 212]
    radius2 = (x - 29.5 - horizontal) ** 2 + (y - 29.5 - vertical) ** 2
    patch[aperture & (radius2 < 6**2)] = [47, 67, 88]
    patch[aperture & (radius2 < 3.4**2)] = [14, 17, 18]
    return patch


@pytest.mark.skipif(not ovg.DEFAULT_WEIGHTS.exists(), reason="local Open Model Zoo files absent")
def test_local_cpu_direction():
    pytest.importorskip("openvino")
    model = ovg.Elevation()
    scores = [
        model._eyes_down(_synthetic_eye(1, dy), _synthetic_eye(-1, dy), (0, 0, 0)) for dy in (0, 2, 4, 6)
    ]
    assert scores[0] < scores[1] < scores[2] < scores[3]
    assert scores == pytest.approx([0.1025, 5.4955, 7.9388, 9.6358], abs=0.05)
    assert model.predict(np.zeros_like(IMAGE), BOX) == {"status": "unresolved", "reason": "no_face"}
