"""PP-OCRv6 Small, direct CPU ONNX inference on a single metadata-free frame."""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .weights import checked


@dataclass(frozen=True)
class Line:
    text: str
    score: float
    polygon: list[list[int]]


def detection_input(image: np.ndarray) -> np.ndarray:
    h, w = image.shape[:2]
    scale = max(1.0, 736 / min(h, w))
    size = tuple(32 * round(scale * d / 32) for d in (w, h))
    scaled = cv2.resize(image, size, interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255
    scaled -= np.array([0.485, 0.456, 0.406], np.float32)
    scaled /= np.array([0.229, 0.224, 0.225], np.float32)
    return np.ascontiguousarray(scaled.transpose(2, 0, 1)[None])


def recognition_input(image: np.ndarray) -> np.ndarray:
    h, w = image.shape[:2]
    width = min(3200, math.ceil(w * 48 / h))
    output = np.zeros((48, max(320, width), 3), np.float32)
    resized = cv2.resize(image, (width, 48), interpolation=cv2.INTER_LINEAR)
    output[:, :width] = resized.astype(np.float32) / 127.5 - 1.0
    return np.ascontiguousarray(output.transpose(2, 0, 1)[None])


def decode(prob: np.ndarray, alphabet: list[str]) -> tuple[str, float]:
    if prob.shape[1] != len(alphabet) or not np.isfinite(prob).all():
        raise ValueError("CTC output mismatch")
    ids = prob.argmax(axis=1)
    keep = np.flatnonzero((ids != 0) & (ids != np.r_[0, ids[:-1]]))
    text = "".join(alphabet[i] for i in ids[keep])
    confidence = float(prob[keep, ids[keep]].mean()) if keep.size else 0.0
    return text, confidence


def _regions(prob: np.ndarray, width: int, height: int):
    import pyclipper

    # Score each rotated rectangle before enlarging it to recover text boundaries.
    contours, _ = cv2.findContours((prob > 0.30).astype("uint8"), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    for contour in contours[:3000]:
        rect = cv2.minAreaRect(contour)
        if min(rect[1]) < 3:
            continue
        box = cv2.boxPoints(rect).round().astype(np.int32)
        x, y, w, h = cv2.boundingRect(box)
        x0, y0 = max(0, x), max(0, y)
        region = prob[y0 : y + h, x0 : x + w]
        mask = np.zeros(region.shape, np.uint8)
        cv2.fillConvexPoly(mask, box - np.array([x0, y0], np.int32), 1)
        if cv2.mean(region, mask=mask)[0] < 0.60:
            continue
        offset = pyclipper.PyclipperOffset()
        offset.AddPath(box.tolist(), pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
        distance = 1.5 * cv2.contourArea(box) / cv2.arcLength(box, True)
        larger = offset.Execute(distance)
        if len(larger) != 1:
            continue
        expanded = cv2.minAreaRect(np.asarray(larger[0], dtype=np.int32))
        if min(expanded[1]) < 5:
            continue
        points = cv2.boxPoints(expanded) * [width / prob.shape[1], height / prob.shape[0]]
        points = np.clip(points.round(), 0, [width - 1, height - 1]).astype(np.float32)
        by_x = points[np.argsort(points[:, 0], kind="stable")]
        tl, bl = sorted(by_x[:2], key=lambda p: p[1])
        tr, br = sorted(by_x[2:], key=lambda p: p[1])
        yield np.array([tl, tr, br, bl])


def _rectify(image: np.ndarray, box: np.ndarray) -> np.ndarray | None:
    top, right, bottom, left = np.linalg.norm(box - np.roll(box, 1, axis=0), axis=1)[[1, 2, 3, 0]]
    w, h = round(float(max(top, bottom))), round(float(max(left, right)))
    if min(w, h) < 3 or cv2.contourArea(box) < 1:
        return None
    target = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    return cv2.warpPerspective(
        image,
        cv2.getPerspectiveTransform(box, target),
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


class Reader:
    def __init__(self):
        import onnxruntime as ort
        import yaml

        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        ort.disable_telemetry_events()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.detector, self.recognizer = (
            ort.InferenceSession(checked(stage + ".onnx"), opts, providers=["CPUExecutionProvider"])
            for stage in ("det", "rec")
        )
        checked("det.yml")
        chars = yaml.safe_load(checked("rec.yml"))["PostProcess"]["character_dict"]
        self.alphabet = ["", *chars, " "]

    def __call__(self, data: bytes) -> tuple[int, int, list[Line]]:
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError("Invalid photo")
        height, width = image.shape[:2]
        key = self.detector.get_inputs()[0].name
        prob = self.detector.run(None, {key: detection_input(image)})[0][0, 0]
        key = self.recognizer.get_inputs()[0].name
        lines = []
        for box in _regions(prob, width, height):
            crop = _rectify(image, box)
            if crop is None:
                continue
            values = self.recognizer.run(None, {key: recognition_input(crop)})[0][0]
            text, score = decode(values, self.alphabet)
            lines.append(Line(text, score, box.astype(int).tolist()))
        return width, height, lines
