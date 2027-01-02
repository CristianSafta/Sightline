"""Frame sampling, head tracking and inference for the local provider."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import closing

import av
import cv2
import numpy as np

from sightline.contracts import Analysis, AnalysisError, Box, Clip, Observation
from sightline.media import movie_bytes
from sightline.sampling import MAX_SKEW_MS, display_frames

from . import detector, status
from .estimate import MIN_SCORE, classify, peak_from
from .tracking import HeadTrack, grayscale
from .weights import BACKBONE, DECODER

MODEL = "Gaze-LLE"
VERSION = "dinov2_vitb14_inout@v1.0.0 / optical-flow-v1"


def _samples(clip: Clip, *, detect: bool = False) -> Iterator[tuple[np.ndarray | None, Box | None]]:
    """Track every frame, running the expensive gaze model only at each midpoint."""
    locator = detector.get_detector() if detect else None
    snapshot = movie_bytes(clip.path, clip.digest)
    with closing(display_frames(snapshot, clip.times_ms())) as steps:
        for i, step in enumerate(steps):
            image = step.frame.to_ndarray(format="rgb24")
            if locator:
                if not i:
                    head = clip.layout.head
                    spatial = detector.SpatialTrack(head, step.fps)
                else:
                    head = spatial.advance(locator.predict(image))
            elif not i:
                head = clip.layout.head
                tracker = HeadTrack(grayscale(image), head, step.fps)
            else:
                head = tracker.advance(grayscale(image))
            for at in step.requests_ms:
                if abs(step.time_ms - at) > MAX_SKEW_MS:
                    yield None, None
                else:
                    yield image, head


def _load():
    info = status()
    if info["error"]:
        raise AnalysisError(info["error"])
    try:
        if info["device"] == "intel-gpu":
            from .intel import get_gpu_model

            return get_gpu_model()
        from .model import get_model

        return get_model()
    except (OSError, ImportError, RuntimeError) as exc:
        raise AnalysisError("Could not load the local model. Check the local dependencies.") from exc


def run(clip: Clip, progress: Callable[[int], None], *, detect: bool = False) -> Analysis:
    progress(1)
    model = _load()
    progress(4)
    windows = clip.windows()
    samples = _samples(clip, detect=detect)
    observations = []
    inferred = 0
    compute_time = 0.0
    try:
        for start, end in windows:
            try:
                image, head = next(samples)
            except (av.FFmpegError, OSError, cv2.error, IndexError, StopIteration) as exc:
                raise AnalysisError("Local analysis could not read the normalized clip.") from exc
            zone = "unknown"
            point = score = None
            if image is None:
                reason = "No video frame at this time."
            elif head is None:
                reason = "The head track was lost."
            else:
                tick = time.perf_counter()
                try:
                    peak = peak_from(*model.predict(image, head))
                except RuntimeError as exc:
                    raise AnalysisError("Local inference stopped. Check the configured device.") from exc
                compute_time += time.perf_counter() - tick
                inferred += 1
                zone, reason = classify(peak, head, clip.layout)
                point = peak.point if zone != "unknown" else None
                score = round(peak.score, 5)
            observations.append(
                Observation(
                    start_ms=start,
                    end_ms=end,
                    zone=zone,
                    reason=reason,
                    point=point,
                    head=head,
                    score=score,
                )
            )
            progress(4 + 96 * len(observations) // len(windows))
    finally:
        samples.close()

    return Analysis(
        model=MODEL,
        version=("dinov2_vitb14_inout@v1.0.0 / " + detector.VERSION) if detect else VERSION,
        observations=observations,
        metadata={
            "device": model.device,
            "backend": model.backend,
            "sample_ms": clip.step_ms,
            "tracking": "detector" if detect else "flow",
            "tracked_samples": sum(o.head is not None for o in observations),
            **(
                {
                    "detector_sha256": detector.MODEL.sha256,
                    "detector_device": model.device,
                    "detector_backend": "OpenVINO FP16"
                    if model.device == "Intel GPU"
                    else "ONNX Runtime FP32",
                    "minimum_detection": detector.MIN_DETECTION,
                }
                if detect
                else {}
            ),
            "inferred_frames": inferred,
            "inference_ms": round(compute_time * 1000),
            "score_definition": "Peak heatmap response times in-frame score, uncalibrated.",
            "minimum_score": MIN_SCORE,
            "backbone_sha256": BACKBONE.sha256,
            "decoder_sha256": DECODER.sha256,
        },
    ).check(clip)
