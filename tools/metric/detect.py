"""Regenerate the numerical METRIC observations from the optional local range cache."""

from __future__ import annotations

import argparse
import io
import json
from hashlib import sha256

import cv2 as cv
import numpy as np

from tools.metric.plan import (
    DETECTOR,
    FOLLOWUP,
    PANELS,
    PROTOCOL,
    RIGS,
    ROOT,
    SOURCE,
    VISIBLE,
    folder,
    read_text_bytes,
    require,
)
from tools.metric.source import members


def parse_camera(data):
    fields = {}
    for line in data.decode("ascii").splitlines():
        if line.strip():
            key, value = line.split(":", 1)
            fields[key.strip()] = float(value)
    require(fields["has_dist_coeff"] == 1, "Expected camera distortion")
    return {
        "sha256": sha256(data).hexdigest(),
        "size": [int(fields["img_width"]), int(fields["img_height"])],
        "fx_fy_cx_cy": [fields[key] for key in ("fx", "fy", "cx", "cy")],
        "distortion": [
            fields[f"dist_{key}"] for key in ("k0", "k1", "px", "py", "k2", "k3", "k4", "k5")
        ],
    }


def parse_pose(data):
    pose = np.loadtxt(io.BytesIO(data))
    require(pose.shape == (4, 4) and np.allclose(pose[3], [0, 0, 0, 1]), "Expected 4x4 encoder pose")
    return {"pose_sha256": sha256(data).hexdigest(), "rotation": pose[:3, :3].round(12).tolist()}


def make_detector():
    require(cv.__version__ == DETECTOR["opencv"], "Use the locked OpenCV build for redetection")
    params = cv.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv.aruco.CORNER_REFINE_SUBPIX
    return cv.aruco.ArucoDetector(cv.aruco.getPredefinedDictionary(cv.aruco.DICT_6X6_250), params)


def detect(data, detector, size):
    image = cv.imdecode(np.frombuffer(data, dtype=np.uint8), cv.IMREAD_GRAYSCALE)
    require(image is not None and list(image.shape[::-1]) == size, "Image and calibration sizes differ")
    quads, ids, _ = detector.detectMarkers(image)
    tags = []
    if ids is not None:
        for tag, corners in zip(ids.ravel(), quads, strict=True):
            tags.append([int(tag), *corners.astype(float).ravel().round(3).tolist()])
    return {"image_sha256": sha256(data).hexdigest(), "tags": sorted(tags)}


def observe(*, visible=False):
    detector = make_detector()
    results = {}
    stream = members(visible=visible)
    for panel, indices in (VISIBLE if visible else PANELS).items():
        results[panel] = {}
        for rig in RIGS:
            prefix = folder(panel, rig)
            name, data = next(stream)
            require(name == prefix + "intrinsic_pars_file.yaml", "Unexpected camera file")
            camera = parse_camera(data)
            frames = {}
            for i in indices:
                name, data = next(stream)
                require(name == prefix + f"pose/{i:04d}.csv", "Unexpected pose")
                frames[i] = dict(frame=i, **parse_pose(data))
            for _ in indices:
                name, data = next(stream)
                i = int(name.split("/")[-1].removesuffix(".png"))
                require(name == prefix + f"image/{i:04d}.png" and i in frames, "Unexpected photo")
                require("tags" not in frames[i], "Duplicate photo")
                frames[i].update(detect(data, detector, camera["size"]))
            results[panel][rig] = {"camera": camera, "photos": list(frames.values())}
    require(next(stream, None) is None, "Extra source members")
    return {
        "protocol_sha256": FOLLOWUP if visible else PROTOCOL,
        "source": SOURCE,
        "detector": DETECTOR,
        "panels": results,
    }


def encode(data):
    # Keep one frame per line so diffs identify the precise image and pose.
    raw = json.dumps(data, allow_nan=False, separators=(",", ":"))
    return (raw.replace('{"frame":', '\n{"frame":') + "\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create missing observation file")
    parser.add_argument("--visible", action="store_true", help="Use the disjoint-photo follow-up only")
    args = parser.parse_args()
    output = (
        ROOT / "tools/metric" / ("visible-observations.json" if args.visible else "observations.json")
    )
    data = encode(observe(visible=args.visible))
    if args.write and not output.exists():
        with output.open("xb") as f:
            f.write(data)
    require(read_text_bytes(output) == data, "Redetection differs from frozen observations")
    print(f"{output.name} SHA-256 {sha256(data).hexdigest()}")
