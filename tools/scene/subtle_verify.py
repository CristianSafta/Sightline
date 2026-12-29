"""Check the shipped steady-head film using the app environment, without running an estimator."""

import argparse
import json
import sys
from collections import Counter
from fractions import Fraction
from itertools import pairwise

import av
import cv2
import numpy as np
from design import DEMO, FPS, ROOT
from subtle import COUNT, DEST, HOLDS, MIDPOINTS, POINTS, WORK, metadata
from verify import project

sys.path.insert(0, str(ROOT))

from sightline.contracts import Clip, Layout
from sightline.geometry import zone_at


def check_schedule():
    original = json.loads((DEMO / "scene.json").read_text(encoding="utf-8"))
    scene = json.loads((DEST / "scene.json").read_text(encoding="utf-8"))
    layout = Layout.model_validate(scene["layout"])
    assert metadata(original["layout"]["corners"], list(layout.head)) == scene
    assert layout.names == original["layout"]["names"]
    for zone, point in POINTS.items():
        assert zone_at(layout, *project(*point)) == zone
    clip = Clip(DEST / "scene.mp4", scene["duration_ms"], layout)
    assert [ms * FPS // 1000 for ms in clip.times_ms()] == list(MIDPOINTS)
    zones = {}
    for (start, end), frame in zip(clip.windows(), MIDPOINTS, strict=True):
        matches = [s for s in scene["labels"] if s["start_ms"] <= start and end <= s["end_ms"]]
        assert len(matches) == 1, f"Expected one whole interval at {start} ms"
        zones[frame] = matches[0]["zone"]
    assert Counter(zones.values()) == Counter(A2=4, B2=4, B3=4, A3=4, unknown=4)
    return clip, zones


def check_pupils(clip, zones):
    """Project measured 3D pupil hits back through the application homography."""
    audit = json.loads((WORK / "audit.json").read_text(encoding="utf-8"))
    expected = {(f, eye) for f, z in zones.items() if z != "unknown" for eye in ("REye", "LEye")}
    near_eye = {zone: [] for zone in POINTS}
    for sample in audit["rays"]:
        frame, eye = sample["frame"], sample["eye"]
        expected.remove((frame, eye))
        zone = zones[frame]
        origin, ray = np.asarray(sample["origin"]), np.asarray(sample["ray"])
        target = POINTS[zone]
        assert sample["zone"] == zone and ray[1] < 0
        assert np.linalg.norm(np.cross(target - origin, ray)) < 0.00025
        contact = origin + ray * ((0.015 - origin[1]) / ray[1])
        assert zone_at(clip.layout, *project(*contact)) == zone
        if eye == "REye":
            # Radius from joint to pupil centre measured on the subdivided rest mesh.
            pupil = origin + ray * 0.015239
            relative = np.subtract(project(*pupil), project(*origin)) * [1280, 720]
            near_eye[zone].append(relative)
    assert not expected
    print(
        f"Verified {len(audit['rays'])} midpoint pupil rays against the physical targets and app grid."
    )
    means = {zone: np.mean(offsets, axis=0) for zone, offsets in near_eye.items()}
    for first, second in pairwise(zone for zone, _, _ in HOLDS):
        pixels = np.linalg.norm(means[first] - means[second])
        print(
            f"Mean projected right-pupil shift relative to its joint, {first} to {second}: {pixels:.2f} px"
        )


def check_video(clip):
    assert (DEMO / "empty.webp").read_bytes() == (DEST / "empty.webp").read_bytes()
    plate = cv2.imread(str(DEST / "empty.webp"))
    assert plate.shape == (720, 1280, 3)
    head = np.rint(np.asarray(clip.layout.head) * [1280, 720, 1280, 720]).astype(int)
    left, top, right, bottom = head
    with av.open(str(clip.path)) as video:
        assert len(video.streams) == 1
        stream = video.streams.video[0]
        stream.codec_context.thread_count = 2
        assert stream.codec_context.name == "h264" and stream.codec_context.pix_fmt == "yuv420p"
        assert stream.average_rate == FPS and stream.duration * stream.time_base == Fraction(COUNT, FPS)
        previous_key = -FPS
        total = 0
        for i, frame in enumerate(video.decode(video=0)):
            assert frame.pts * frame.time_base == Fraction(i, FPS)
            assert (frame.width, frame.height) == (1280, 720)
            if frame.key_frame:
                previous_key = i
            assert i - previous_key < FPS
            if i in MIDPOINTS:
                diff = cv2.absdiff(frame.to_ndarray(format="bgr24"), plate)
                assert diff[:, 448:].mean() < 8, f"Shelf changed on frame {i}"
                assert diff[top:bottom, left:right].mean() > 20, f"Missing head on frame {i}"
            total += 1
        assert total == COUNT
    print(f"Verified {total} frames, {len(MIDPOINTS)} complete windows and the original shelf.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rig", action="store_true", help="Also check data from subtle.py --check-rig")
    args = parser.parse_args()
    clip, zones = check_schedule()
    check_video(clip)
    if args.rig:
        check_pupils(clip, zones)
