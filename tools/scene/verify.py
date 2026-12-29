"""Check the released media against the animation schedule and the app's projection math."""

import argparse
import json
import sys
from collections import Counter
from fractions import Fraction

import av
import cv2
import numpy as np
from design import (
    AIM,
    BAY,
    CACHE,
    CAMERA,
    DEMO,
    DURATION,
    FPS,
    LENS_MM,
    PITCH,
    ROOT,
    TARGETS,
    TOP,
    metadata,
)

sys.path.insert(0, str(ROOT))

from sightline.contracts import AnalysisError, Clip, Layout
from sightline.gaze.provider import _samples
from sightline.geometry import zone_at, zone_polygons


def project(x, y, z):
    """Reconstruct the horizontal-fit pinhole camera independently of Blender."""
    forward = np.subtract(AIM, CAMERA)
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, (0.0, 0.0, 1.0))
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    p = np.subtract([x, y, z], CAMERA)
    scale = LENS_MM / (36 * (p @ forward))
    return 0.5 + scale * (p @ right), 0.5 - (16 / 9) * scale * (p @ up)


def check_layout(rotated=False):
    folder = DEMO / "rotation" if rotated else DEMO
    scene = json.loads((folder / "scene.json").read_text(encoding="utf-8"))
    layout = Layout.model_validate(scene["layout"])
    clip = Clip(folder / "scene.mp4", scene["duration_ms"], layout)
    expected_corners = [
        project(x, 0.015, z)
        for x, z in [
            (BAY / 2, TOP),
            (-BAY / 2, TOP),
            (-BAY / 2, TOP - 4 * PITCH),
            (BAY / 2, TOP - 4 * PITCH),
        ]
    ]
    np.testing.assert_allclose(expected_corners, layout.corners, atol=2e-6)
    assert metadata(scene["layout"]["corners"], scene["layout"]["head"], rotated) == scene
    for zone, _, x, y, z in TARGETS:
        assert zone_at(layout, *project(x, y, z)) == zone, zone
    counts = Counter()
    for t in clip.times_ms():
        intervals = [s for s in scene["labels"] if s["start_ms"] <= t < s["end_ms"]]
        assert len(intervals) == 1, f"Missing or overlapping references at {t} ms"
        counts[intervals[0]["zone"]] += 1
    assert counts == Counter(A1=2, A2=10, A3=4, B1=2, B2=7, B3=3, off=3, unknown=9)
    return clip


def video_frames(clip, rate=FPS):
    background = cv2.imread(str(clip.path.parent / "empty.webp"))
    assert background.shape == (720, 1280, 3)
    with av.open(str(clip.path)) as video:
        assert len(video.streams) == 1
        s = video.streams.video[0]
        s.codec_context.thread_count = 2
        assert s.codec_context.name == "h264" and s.codec_context.pix_fmt == "yuv420p"
        assert s.average_rate == rate and s.duration * s.time_base == DURATION
        frames = 0
        last_key = -rate
        for i, frame in enumerate(video.decode(video=0)):
            assert (frame.width, frame.height) == (1280, 720)
            assert frame.pts * frame.time_base == Fraction(i, rate), f"Unexpected timestamp on frame {i}"
            if frame.key_frame:
                last_key = i
            assert i - last_key < rate, f"More than one second of seeking at frame {i}"
            if i % max(1, rate // 2) == rate // 4:
                rendered = frame.to_ndarray(format="bgr24")
                change = cv2.absdiff(rendered, background)
                assert change[:, 760:].mean() < 8, f"Static shelf changed on frame {i}"
                assert change[:, :420].mean() > 12, f"Missing shopper on frame {i}"
                yield rendered
            frames += 1
        assert frames == round(DURATION * rate)
    print(f"Verified {frames} frames, {len(clip.times_ms())} reference windows and six shelf zones.")


def package_colors(clip):
    # Read colour from the actual image independently of the label dictionary.
    image = cv2.imread(str(clip.path.parent / "empty.webp"))
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2Lab)
    result = {}
    for zone, points in zone_polygons(clip.layout).items():
        poly = np.array(points) * [image.shape[1], image.shape[0]]
        center = poly.mean(axis=0)
        mask = np.zeros(image.shape[:2], dtype=np.uint8)
        cv2.fillConvexPoly(mask, np.int32(center + 0.81 * (poly - center)), 1)
        result[zone] = lab[mask > 0].mean(axis=0)
    return result


def check_pair(original, rotated, rate=FPS):
    assert original.layout.corners == rotated.layout.corners
    assert original.layout.head == rotated.layout.head
    assert original.times_ms() == rotated.times_ms()
    colors = package_colors(original)
    for zone, v in package_colors(rotated).items():
        predicted = min(colors, key=lambda other: np.linalg.norm(colors[other] - v))
        expected = f"{zone[0]}{int(zone[1]) % 3 + 1}"
        assert predicted == expected, f"Unexpected package colour in {zone}. Nearest match {predicted}"
        assert rotated.layout.names[zone] == original.layout.names[expected]
    shoulder_error, bay_error = [], []
    for a, b in zip(video_frames(original, rate), video_frames(rotated, rate), strict=True):
        delta = cv2.absdiff(a, b)
        # Both videos are encoded independently. Expect small compression errors.
        shoulder_error.append(float(delta[185:670, 70:364].mean()))
        bay_error.append(float(delta[155:473, 503:1100].mean()))
    assert len(shoulder_error) == len(original.times_ms())
    assert max(shoulder_error) < 5, "The shopper region diverged between the films"
    assert min(bay_error) > 12, "Product appearance did not change"
    print(
        f"Across paired midpoints, shopper crop maximum MAE {max(shoulder_error):.2f}/255, "
        f"bay crop minimum MAE {min(bay_error):.2f}/255."
    )


def check_tracking(clip, *, detect=False):
    """Run the app's tracker before loading any reference boxes. No gaze model is needed."""
    method = "Detector" if detect else "Optical flow"
    name = f"{method} on {clip.path.parent.name}"
    times = clip.times_ms()
    print(f"{name} started.", flush=True)
    tracks = []
    for _, box in _samples(clip, detect=detect):
        tracks.append(box)
        if detect and len(tracks) % 10 == 0:
            print(f"{name} processed {len(tracks)}/{len(times)} samples.", flush=True)
    truth = json.loads((CACHE / "head_truth.json").read_text(encoding="utf-8"))
    iou, distance = [], []
    for time, predicted, actual in zip(times, tracks, truth, strict=True):
        assert actual["t_ms"] == time and actual["frame"] == time * FPS // 1000
        if predicted is None:
            continue
        # The box coordinates use [left, top, right, bottom] in image fractions.
        a, b = np.asarray(predicted), np.asarray(actual["head"])
        overlap = np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2])
        intersection = np.maximum(0, overlap).prod()
        union = (a[2:] - a[:2]).prod() + (b[2:] - b[:2]).prod() - intersection
        iou.append(intersection / union)
        offset = ((a[2:] + a[:2]) - (b[2:] + b[:2])) / 2
        distance.append(np.linalg.norm(offset * [1280, 720]))
    print(
        f"{name} tracked {len(iou)}/{len(truth)} samples. "
        f"Mean IoU including misses {sum(iou) / len(truth):.3f}.",
        flush=True,
    )
    if iou:
        print(
            f"Tracked samples had mean IoU {np.mean(iou):.3f}, minimum {min(iou):.3f}. "
            f"Median centre error {np.median(distance):.1f} px, maximum {max(distance):.1f} px.",
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracking", action="store_true", help="Score optical flow against the rig")
    parser.add_argument(
        "--detector", action="store_true", help="Score the local head detector against the rig"
    )
    args = parser.parse_args()
    if (args.tracking or args.detector) and not (CACHE / "head_truth.json").is_file():
        parser.error("Run uv run --no-project --script tools/scene/build.py --check-rig first.")
    original, alternate = check_layout(), check_layout(rotated=True)
    check_pair(original, alternate)
    for enabled, detect in ((args.tracking, False), (args.detector, True)):
        if enabled:
            try:
                check_tracking(original, detect=detect)
                check_tracking(alternate, detect=detect)
            except AnalysisError as error:
                parser.error(str(error))
