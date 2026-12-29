"""CPU-only gaze elevation from an RGB frame and one annotated head box.

Python adaptation of Intel Open Model Zoo gaze_estimation_demo (2018–2024 Intel
Corporation, Apache-2.0). Added bound checks, head selection and pair controls.
Each call uses unrounded scores. No frame paths, annotations of gaze or network I/O.
"""

import hashlib
from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, isfinite, radians, sin
from pathlib import Path
from threading import Lock

import cv2
import numpy as np

from sightline.gaze.weights import model_dir

# Open Model Zoo 2023.0 FP32 IRs. Source sizes and SHA-384 in each
# https://github.com/openvinotoolkit/open_model_zoo/blob/1b8ed573991e915937610b99dcc6cdfa4f68de6a/models/intel/<model>/model.yml
GAZE = "gaze-estimation-adas-0002"
POSE = "head-pose-estimation-adas-0001"
LANDMARKS = "facial-landmarks-35-adas-0002"
FACE = "face-detection-retail-0004"
FILES = {
    "gaze-estimation-adas-0002.xml": (
        68724,
        "2c70fa1448aa923869b96848f1d218ac2efab5f718a57b486d7256c46853726fde71e3165398458e973200612e17529c",
    ),
    "gaze-estimation-adas-0002.bin": (
        7529380,
        "044e39075331a7e5b3a7da7a39ccc40defda03326375295aa091b273e7395b3ab92db076d7828b9a68795fd496b572c8",
    ),
    "head-pose-estimation-adas-0001.xml": (
        53705,
        "7b155bf7821ff6e7f46e32fc6fc2cc11c7f8692957e3762d84e2aaba2718a5e07dfd1eb885a3f2953ac2b170d83975a7",
    ),
    "head-pose-estimation-adas-0001.bin": (
        7647616,
        "29c6f24561fd81516c2d12c3648fb8a5018b1a09846ef57a664667f39c3796b1007c71d8c8801eb0babaf38ac8c2556e",
    ),
    "facial-landmarks-35-adas-0002.xml": (
        254460,
        "8f004da1bd7cc8124dbaab6d5514402bd48067b4a4f6e63bb1a37c607fbb0e7af2da5e215563e6f6f652795c105cf9c2",
    ),
    "facial-landmarks-35-adas-0002.bin": (
        18381164,
        "22a134ab9f84ab362a725696def1f26e4fc8bf47d3333a9717f6678a32779b5d1996f74abfddf98637c0a67bb1dc008d",
    ),
    "face-detection-retail-0004.xml": (
        105340,
        "1933e7a49baafaf809c4d4c89d6380f018cccdd3be9f96360bc5de3f3008412fbb262236e06fddb3ecdbb5a6a990d010",
    ),
    "face-detection-retail-0004.bin": (
        2352984,
        "a2b4fa6dc07a37fb70d3ff11c207e19c167d45b6db5392e7e759b924df8ce16dbcdb8edff682c38820cc2e54bf6fdabf",
    ),
}
DEFAULT_WEIGHTS = model_dir() / "elevation"
Box = tuple[int, int, int, int]  # (left, top, right exclusive, bottom exclusive)
Head = tuple[float, float, float, float]  # pixel edges or normalized, as specified by the method
Pose = tuple[float, float, float]  # degrees, yaw pitch roll


class SetupError(RuntimeError):
    """Setup issues should stop a run, never become missing subject observations."""


class Unresolved(ValueError):
    """A sample-level error with a stable, non-identifying string code."""


def _verified(directory: Path, key: str) -> bytes:
    size, digest = FILES[key]
    try:
        with (directory / key).open("rb") as f:
            content = f.read(size + 1)
    except OSError as exc:
        raise SetupError(f"weight_unavailable: {key}") from exc
    if len(content) != size or hashlib.sha384(content).hexdigest() != digest:
        raise SetupError(f"weight_mismatch: {key}")
    return content


def _compile(directory):
    try:
        import openvino as ov
    except ImportError as exc:
        raise SetupError("openvino_unavailable") from exc

    core = ov.Core()
    config = {"INFERENCE_PRECISION_HINT": "f32", "INFERENCE_NUM_THREADS": 1, "NUM_STREAMS": 1}
    models = []
    for name in (FACE, POSE, LANDMARKS, GAZE):
        xml = _verified(directory, f"{name}.xml")
        weights = _verified(directory, f"{name}.bin")
        model = core.read_model(model=xml, weights=weights)
        net = core.compile_model(model, "CPU", config)
        if (
            net.get_property("INFERENCE_PRECISION_HINT") != ov.Type.f32
            or net.get_property("INFERENCE_NUM_THREADS") != 1
            or net.get_property("NUM_STREAMS") != 1
            or list(net.get_property("EXECUTION_DEVICES")) != ["CPU"]
        ):
            raise SetupError("unexpected_cpu_configuration")
        models.append(net)
    return models


@dataclass(frozen=True)
class Geometry:
    face_xyxy: Box
    left_eye_xyxy: Box
    right_eye_xyxy: Box
    pose_ypr: Pose
    detector_confidence: float


def _head_edges(image, head, normalized: bool) -> Head:
    if (
        not isinstance(image, np.ndarray)
        or image.dtype != np.uint8
        or image.ndim != 3
        or image.shape[2] != 3
        or image.size == 0
    ):
        raise Unresolved("invalid_rgb")
    try:
        coords = np.asarray(head)
        if coords.shape != (4,) or coords.dtype.kind not in "iuf":
            raise Unresolved("invalid_head")
        x, y, xp, yp = map(float, coords)
    except (TypeError, ValueError, OverflowError) as exc:
        raise Unresolved("invalid_head") from exc
    h, w = image.shape[:2]
    if normalized:
        x, y, xp, yp = x * w, y * h, xp * w, yp * h
    if not (0 <= x < xp <= w and 0 <= y < yp <= h):
        raise Unresolved("invalid_head")
    return x, y, xp, yp


def _select_face(raw, shape, head: Head) -> tuple[Box, float]:
    """The unique unpadded detection centered inside the supplied region."""
    h, w = shape[:2]
    x0, y0, x1, y1 = head
    selected = []
    for row in raw.reshape(-1, 7):
        if row[0] < 0:
            break  # SSD end marker
        if not np.isfinite(row).all():
            raise Unresolved("invalid_detection")
        if row[2] < 0.5 or row[1] != 1:
            continue
        x, y, xp, yp = row[3:] * np.array([w, h, w, h], dtype=np.float32)
        if not (x0 <= float(x + xp) / 2 < x1 and y0 <= float(y + yp) / 2 < y1):
            continue
        box = (int(x), int(y), int(x) + int(xp - x), int(y) + int(yp - y))
        selected.append((box, float(row[2])))
    if not selected:
        raise Unresolved("no_face")
    if len(selected) != 1:
        raise Unresolved("multiple_faces")
    box, confidence = selected[0]
    return _expand_face(box), confidence


def _tensor(image, size=60):
    data = cv2.resize(image, (size, size), interpolation=cv2.INTER_CUBIC)
    return np.ascontiguousarray(data.transpose(2, 0, 1)[None], dtype=np.float32)


def _crop(image, box, label):
    x0, y0, x1, y1 = box
    h, w = image.shape[:2]
    if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
        raise Unresolved(f"{label}_out_of_bounds")
    return image[y0:y1, x0:x1]


def _expand_face(box: Box) -> Box:
    """Expand a tight face detection per Intel's face_detector.cpp."""
    x, y, x1, y1 = map(int, box)
    w, h = x1 - x, y1 - y
    if min(w, h) < 1:
        raise Unresolved("invalid_detection")
    x -= int(0.067 * w)
    y -= int(0.028 * h)
    w += int(0.15 * w)
    h += int(0.13 * h)
    side = max(w, h)
    x -= (side - w) // 2
    y -= (side - h) // 2
    return x, y, x + side, y + side


def _eye_box(a, b) -> Box:
    # The demo divides a cv::Point2i by integer 2, truncating both coordinates.
    midpoint = (a + b) // 2
    side = int(np.float32(1.8) * np.float32(np.linalg.norm(a - b)))
    x, y = map(int, midpoint - side // 2)
    return x, y, x + side, y + side


def _align(eye, roll_deg):
    h, w = eye.shape[:2]
    mat = cv2.getRotationMatrix2D((w // 2, h // 2), roll_deg, 1.0)
    return cv2.warpAffine(eye, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _down_deg(vector, roll_deg):
    x, y, z = map(float, vector)
    norm = hypot(x, y, z)
    if not isfinite(norm) or norm == 0.0:
        raise Unresolved("invalid_gaze")
    c, s = cos(radians(roll_deg)), sin(radians(roll_deg))
    x, y, z = (x * c + y * s) / norm, (-x * s + y * c) / norm, z / norm
    return degrees(atan2(-y, hypot(x, z)))


def _comparison(scores):
    a, b = scores
    return {
        "down_deg": [a, b],
        "a_minus_b_deg": a - b,
        "steeper": "a" if a > b else "b" if b > a else "tie",
    }


@dataclass(frozen=True)
class _Sample:
    geometry: Geometry
    left_bgr: np.ndarray
    right_bgr: np.ndarray

    def details(self):
        g = self.geometry
        return {
            "face_xyxy": list(g.face_xyxy),
            "left_eye_xyxy": list(g.left_eye_xyxy),
            "right_eye_xyxy": list(g.right_eye_xyxy),
            "pose_ypr": list(g.pose_ypr),
            "detector_confidence": g.detector_confidence,
        }


class Elevation:
    """Intel FP32, one CPU thread. Use one reusable instance per process.

    All frames must be RGB uint8 arrays. Pass boxes in full-frame pixel edges to
    predict/compare and normalized edges to predict_normalized/compare_normalized.
    A detector result never substitutes for an invalid supplied head box.
    """

    def __init__(self, weights_dir: Path = DEFAULT_WEIGHTS):
        self._detect, self._pose, self._landmarks, self._gaze = _compile(Path(weights_dir))
        self._lock = Lock()  # compiled model's implicit inference request is shared

    def _locate(self, rgb, head, normalized):
        head = _head_edges(rgb, head, normalized)
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        detections = self._detect([_tensor(bgr, 300)])[0]
        face, confidence = _select_face(detections, bgr.shape, head)
        x, y, xp, _ = face
        data = _tensor(_crop(bgr, face, "face"))
        points = self._landmarks([data])[0].reshape(-1, 2)[:4]
        if not np.isfinite(points).all() or (points < 0).any() or (points > 1).any():
            raise Unresolved("invalid_landmarks")
        points = (points * (xp - x) + np.array([x, y], dtype=np.float32)).astype(int)
        left, right = _eye_box(*points[:2]), _eye_box(*points[2:])
        if left[0] == left[2] or right[0] == right[2]:
            raise Unresolved("collapsed_eye")
        return face, left, right, confidence, bgr, data

    def eye_boxes(self, rgb, head):
        """For the shared masks, run detection and landmarks only, in full-frame pixels."""
        with self._lock:
            _, left, right, *_ = self._locate(rgb, head, False)
            return left, right

    def _prepare(self, rgb, head, normalized) -> _Sample:
        face, left, right, confidence, bgr, data = self._locate(rgb, head, normalized)
        pose = self._pose([data])
        ypr = tuple(float(pose[f"angle_{axis}_fc"].item()) for axis in "ypr")
        if not all(map(isfinite, ypr)):
            raise Unresolved("invalid_pose")
        return _Sample(
            Geometry(face, left, right, ypr, confidence),
            _crop(bgr, left, "left_eye").copy(),
            _crop(bgr, right, "right_eye").copy(),
        )

    def _eyes_down(self, left, right, ypr: Pose, *, align=True) -> float:
        yaw, pitch, roll = ypr
        if align:
            left, right = _align(left, roll), _align(right, roll)
        output = self._gaze(
            {
                "left_eye_image": _tensor(left),
                "right_eye_image": _tensor(right),
                "head_pose_angles": np.array([[yaw, pitch, 0 if align else roll]], dtype=np.float32),
            }
        )[0]
        return _down_deg(output.reshape(3), roll if align else 0.0)

    def _score(self, sample, *, pose_override=None, align=True) -> float:
        ypr = sample.geometry.pose_ypr if pose_override is None else pose_override
        return self._eyes_down(sample.left_bgr, sample.right_bgr, ypr, align=align)

    def _predict(self, rgb, head, normalized):
        with self._lock:
            try:
                sample = self._prepare(rgb, head, normalized)
                return {"status": "ok", "geometry": sample.details(), "down_deg": self._score(sample)}
            except Unresolved as exc:
                return {"status": "unresolved", "reason": str(exc)}

    def predict(self, rgb: np.ndarray, head: Head) -> dict:
        """Single-frame estimate, pixel xyxy. Larger down_deg means steeper down."""
        return self._predict(rgb, head, False)

    def predict_normalized(self, rgb: np.ndarray, head: Head) -> dict:
        """Single-frame estimate, normalized xyxy."""
        return self._predict(rgb, head, True)

    def _control(self, a, b, **kwargs):
        try:
            return _comparison([self._score(a, **kwargs), self._score(b, **kwargs)])
        except Unresolved as exc:
            return {"steeper": "unresolved", "reason": str(exc)}

    def _compare(self, a, b, head_a, head_b, normalized):
        with self._lock:
            samples, scores, failures = [], [], {}
            for side, frame, head in (("a", a, head_a), ("b", b, head_b)):
                try:
                    sample = self._prepare(frame, head, normalized)
                    scores.append(self._score(sample))
                    samples.append(sample)
                except Unresolved as exc:
                    failures[side] = str(exc)
            if failures:
                return {"status": "unresolved", "failures": failures}
            sa, sb = samples
            pa, pb = sa.geometry.pose_ypr, sb.geometry.pose_ypr
            mean = tuple((x + y) / 2 for x, y in zip(pa, pb, strict=True))
            return {
                "status": "ok",
                "geometry": [sa.details(), sb.details()],
                "gaze": _comparison(scores),
                "pose_only": _comparison([pa[1], pb[1]]),
                "shared_pose": self._control(sa, sb, pose_override=mean),
                "unaligned": self._control(sa, sb, align=False),
            }

    def compare(self, a_rgb: np.ndarray, b_rgb: np.ndarray, head_a: Head, head_b: Head) -> dict:
        """Pixel xyxy. Rank by gaze.steeper. The other comparisons are diagnostics."""
        return self._compare(a_rgb, b_rgb, head_a, head_b, False)

    def compare_normalized(
        self, a_rgb: np.ndarray, b_rgb: np.ndarray, head_a: Head, head_b: Head
    ) -> dict:
        """Normalized xyxy. Never infers units from box size."""
        return self._compare(a_rgb, b_rgb, head_a, head_b, True)
