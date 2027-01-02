"""Estimate scene targets without manual boxes, hand labels or remote data."""

from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass
from functools import cached_property
from itertools import chain
from pathlib import Path

import av
import cv2
import numpy as np

from sightline.contracts import AnalysisError, Box
from sightline.gaze import detector, page, provider
from sightline.gaze.estimate import MIN_SCORE, Peak, peak_from
from sightline.gaze.tracking import HeadTrack, grayscale
from sightline.media import FPS
from sightline.sampling import Step, display_frames

from .models import LocalModel, Reading, Sample
from .motion import CameraCheck

VERSION = "dinov2_vitb14_inout@1.0 / tinylens-dfine / visit-v1"
LIMIT = "The local model can use head pose and scene context even when eyes are hidden."


@dataclass
class _View:
    """Keep at most three consecutive frames for a one-frame detector gap."""

    step: Step
    locator: detector.Detector | detector.IntelDetector

    @cached_property
    def rgb(self) -> np.ndarray:
        return self.step.frame.to_ndarray(format="rgb24")

    @cached_property
    def boxes(self) -> list[Box]:
        return self.locator.predict(self.rgb)


def _recover(previous: _View | None, current: _View, following: _View | None) -> Box | None:
    """Require two one-step optical-flow tracks to agree on the missing box."""
    if previous is None or following is None:
        return None
    if following.step.time_ms - previous.step.time_ms > 2000 / FPS + 1:
        return None
    if len(previous.boxes) != 1 or len(following.boxes) != 1:
        return None
    gray = grayscale(current.rgb)
    left = HeadTrack(grayscale(previous.rgb), previous.boxes[0], FPS).advance(gray)
    right = HeadTrack(grayscale(following.rgb), following.boxes[0], FPS).advance(gray)
    if left is None or right is None or detector.overlap(left, right) < 0.65:
        return None
    return tuple((a + b) / 2 for a, b in zip(left, right, strict=True))


def _quality(rgb: np.ndarray, head: Box) -> str | None:
    """Reject unusable crops. A pass does not establish that eyes are visible."""
    height, width = rgb.shape[:2]
    x1, y1, x2, y2 = np.rint(np.array(head) * (width, height, width, height)).astype(int)
    if min(x2 - x1, y2 - y1) < 24:
        return "The head is too small to resolve."
    edges = sum([x1 <= 1, y1 <= 1, x2 >= width - 1, y2 >= height - 1])
    if edges >= 2 or not 0.38 <= (x2 - x1) / (y2 - y1) <= 2.2:
        return "The head box may be cut off."
    crop = cv2.cvtColor(rgb[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY)
    middle = cv2.resize(crop, (64, 64), interpolation=cv2.INTER_AREA)[18:45, 5:59]
    if middle.std() < 5 or cv2.Laplacian(middle, cv2.CV_32F).std() < 2.5:
        return "Too little detail in the head region."
    return None


def _decision(ms: int, head: Box, peak: Peak, recovered: bool) -> Sample:
    x1, y1, x2, y2 = head
    x, y = peak.point
    if x1 <= x <= x2 and y1 <= y <= y2:
        return Sample(ms=ms, state="unclear", head=head, reason="The estimate falls on the head.")
    if peak.in_frame < 0.5:
        return Sample(ms=ms, state="away", head=head, reason="The model favors an offscreen target.")
    if peak.score < MIN_SCORE:
        return Sample(ms=ms, state="unclear", head=head, reason="The target signal is too weak.")
    reason = "The head box was tracked from both adjacent frames." if recovered else None
    return Sample(ms=ms, state="target", head=head, x=x, y=y, reason=reason)


def _estimate(ms: int, previous: _View | None, current: _View, following: _View | None, model) -> Sample:
    if abs(current.step.time_ms - ms) > 500 / FPS + 1:
        return Sample(ms=ms, state="unclear", reason="No frame at this time.")
    if len(current.boxes) > 1:
        return Sample(ms=ms, state="unclear", reason="Multiple possible heads in the picture.")
    head = current.boxes[0] if current.boxes else _recover(previous, current, following)
    if head is None:
        return Sample(ms=ms, state="unclear", reason="No reliable head box.")
    if reason := _quality(current.rgb, head):
        return Sample(ms=ms, state="unclear", head=head, reason=reason)
    heat, inside = model.predict(current.rgb, head)
    if (
        heat.shape != (64, 64)
        or not 0 <= inside <= 1
        or not np.isfinite(heat).all()
        or heat.min() < 0
        or heat.max() > 1
    ):
        raise AnalysisError("The local model returned an invalid estimate. Check the installation.")
    # A flat map has no winning region. argmax would pick its top-left cell by default.
    if np.ptp(heat) < 1e-6:
        return Sample(ms=ms, state="unclear", head=head, reason="No distinct target in the gaze map.")
    return _decision(ms, head, peak_from(heat, inside), not current.boxes)


def _samples(
    path: Path | bytes, times: list[int], locator, model, camera: CameraCheck
) -> Iterator[Sample]:
    try:
        with closing(display_frames(path, times)) as frames:
            previous = None
            current = _View(next(frames), locator)
            for step in chain(frames, (None,)):
                following = _View(step, locator) if step else None
                if current.step.requests_ms:
                    camera.observe(current.rgb)
                    for ms in current.step.requests_ms:
                        yield _estimate(ms, previous, current, following, model)
                previous, current = current, following
    except (av.FFmpegError, OSError, StopIteration, IndexError, cv2.error):
        raise AnalysisError("Local analysis could not read the normalized clip.") from None
    except RuntimeError:
        raise AnalysisError("Local inference stopped. Check the configured device.") from None


def analyze(
    path: Path | bytes,
    times_ms: list[int],
    progress: Callable[[int, str], None],
    *,
    local_model: LocalModel = "gazelle",
) -> Reading:
    """Read every requested frame locally. Never evaluate interaction labels."""
    progress(1, "Loading the head detector")
    # Keep OpenCV on the CPU in this worker. On Windows, its OpenCL context can
    # crash at shutdown alongside OpenVINO. Inference can still use the GPU.
    cv2.ocl.setUseOpenCL(False)
    locator = detector.get_detector()
    if local_model == "page":
        name, version, load = page.MODEL, page.VERSION, page.load
    elif local_model == "gazelle":
        name, version, load = provider.MODEL, VERSION, provider._load
    else:
        raise AnalysisError("Unknown local gaze model.")
    progress(5, f"Loading {name}")
    model = load()
    progress(10, "Finding the shopper")
    camera = CameraCheck()
    gaze: list[Sample] = []
    total = len(times_ms)
    with closing(_samples(path, times_ms, locator, model, camera)) as samples:
        for sample in samples:
            gaze.append(sample)
            progress(10 + 88 * len(gaze) // total, f"Checked {len(gaze)} of {total} frames")
    if [s.ms for s in gaze] != times_ms:
        raise AnalysisError("The local reading is missing frames. Try importing the clip again.")
    reading = Reading(
        model=name,
        version=version,
        device=f"{model.device} · {model.backend}",
        gaze=gaze,
        frames=total,
        warnings=[LIMIT],
        camera_moved=camera.moved,
    )
    progress(100, "Local analysis complete")
    return reading
