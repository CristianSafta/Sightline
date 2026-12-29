"""Optional local head boxes and a short-lived spatial association rule.

Only positions, scales and a recent displacement are used for association. No
appearance embeddings, IDs, face descriptions or cross-clip memory are built.
"""

from __future__ import annotations

import importlib.util
import math
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from sightline.contracts import AnalysisError, Box

from .weights import Resource, model_dir

MODEL = Resource(
    "https://huggingface.co/tinylens/head-detector-base/resolve/"
    "811125ada0248e2fd2951efa7814a37c62c42072/onnx/model.onnx",
    44_696_095,
    "a986481f9bb949bd5976a2d728d8fdca783f9eae626f00388e6e7f8e7def7d2e",
)
FILENAME = "tinylens-head-base-fp32.onnx"
MIN_DETECTION = 0.4
VERSION = "tinylens-dfine-base / spatial-v1"


def ready() -> bool:
    return importlib.util.find_spec("onnxruntime") is not None and MODEL.verified(model_dir() / FILENAME)


def overlap(a: Box, b: Box) -> float:
    w = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h
    return w * h / union if union > 0 else 0.0


def boxes(scores: np.ndarray, raw: np.ndarray) -> list[Box]:
    """Decode normalized CXCYWH and merge near-duplicates in descending score order."""
    if scores.shape != (1, 300, 1) or raw.shape != (1, 300, 4):
        raise AnalysisError("Unexpected head detector outputs. Reinstall the model.")
    result: list[Box] = []
    for k in np.argsort(-scores[0, :, 0], kind="stable"):
        score = float(scores[0, k, 0])
        if not MIN_DETECTION < score <= 1.0:
            continue
        x, y, w, h = map(float, raw[0, k])
        if not all(math.isfinite(v) for v in (x, y, w, h)):
            continue
        box = (max(0.0, x - w / 2), max(0.0, y - h / 2), min(1.0, x + w / 2), min(1.0, y + h / 2))
        if box[2] - box[0] < 0.015 or box[3] - box[1] < 0.015:
            continue
        if not any(overlap(box, b) > 0.72 for b in result):
            result.append(box)
    return result


def preprocess(rgb: np.ndarray) -> np.ndarray:
    image = Image.fromarray(rgb).resize((640, 640), Image.Resampling.BILINEAR)
    return (np.asarray(image, np.float32) / 255).transpose(2, 0, 1)[None]


class Detector:
    def __init__(self, path: Path):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        opts.add_session_config_entry("session.inter_op.allow_spinning", "0")
        ort.disable_telemetry_events()
        self.session = ort.InferenceSession(
            str(path), sess_options=opts, providers=["CPUExecutionProvider"]
        )

    def predict(self, rgb: np.ndarray) -> list[Box]:
        scores, raw = self.session.run(["scores", "boxes"], {"pixel_values": preprocess(rgb)})
        return boxes(scores, raw)


class IntelDetector:
    """Same verified ONNX graph compiled directly for an Intel GPU."""

    def __init__(self, path: Path):
        from .intel import _runtime

        ov = _runtime()
        core = ov.Core()
        self.runner = core.compile_model(
            core.read_model(str(path)),
            "GPU",
            {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_PRECISION_HINT": "f16"},
        )

    def predict(self, rgb: np.ndarray) -> list[Box]:
        result = self.runner({"pixel_values": preprocess(rgb)})
        return boxes(result["scores"], result["boxes"])


@lru_cache(maxsize=2)
def _load(path: Path, device: str) -> Detector | IntelDetector:
    try:
        return IntelDetector(path) if device == "intel-gpu" else Detector(path)
    except Exception as e:
        raise AnalysisError("The local head detector failed to load. Check setup.") from e


def get_detector(device: str | None = None) -> Detector | IntelDetector:
    if device is None:
        device = os.getenv("SIGHTLINE_DEVICE", "cpu").strip().lower()
    if device not in ("cpu", "intel-gpu"):
        raise AnalysisError("Set SIGHTLINE_DEVICE to cpu or intel-gpu.")
    if not ready():
        raise AnalysisError("Install the head detector with python -m scripts.setup_gaze --detector.")
    return _load(model_dir() / FILENAME, device)


def _center(box: Box) -> tuple[float, float]:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


class SpatialTrack:
    """Associate by position and scale. Withhold ambiguous or missing observations."""

    def __init__(self, head: Box, fps: float):
        self.last = head
        self.velocity = (0.0, 0.0)
        self.gap = 0
        self.fps = fps
        self.max_gap = max(1, round(0.8 * fps))

    def advance(self, detections: list[Box]) -> Box | None:
        if self.gap > self.max_gap:
            return None
        w = self.last[2] - self.last[0]
        h = self.last[3] - self.last[1]
        x, y = _center(self.last)
        vx, vy = self.velocity
        age = self.gap + 1
        px = x + vx * min(3, age)
        py = y + vy * min(3, age)
        limit = min(1.9, 0.42 + 4.2 / self.fps + 0.18 * self.gap)
        matches = []
        for box in detections:
            cx, cy = _center(box)
            width = (box[2] - box[0]) / w
            height = (box[3] - box[1]) / h
            if min(width, height) < 0.46 or max(width, height) > 2.15:
                continue
            distance = math.hypot((cx - px) / w, (cy - py) / h)
            if distance > limit:
                continue
            scale = abs(math.log(width)) + abs(math.log(height))
            matches.append((distance + 0.24 * scale, box))
        matches.sort()
        if not matches or (len(matches) > 1 and matches[1][0] - matches[0][0] < 0.18):
            self.gap += 1
            return None
        selected = matches[0][1]
        cx, cy = _center(selected)
        self.velocity = (0.5 * vx + 0.5 * (cx - x) / age, 0.5 * vy + 0.5 * (cy - y) / age)
        self.last = selected
        self.gap = 0
        return selected
