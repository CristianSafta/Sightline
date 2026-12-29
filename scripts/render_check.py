"""Verify the archived study schedule, measured rig traces and saved head-track scores."""

import hashlib
import json
from pathlib import Path

import numpy as np

from sightline.demo import read_demo

ROOT = Path(__file__).resolve().parents[1]


def compare_track(reference, observations):
    overlaps, distances = [], []
    for true, estimate in zip(reference, observations, strict=True):
        if (
            2 * true["t_ms"] != estimate["start_ms"] + estimate["end_ms"]
            or true["frame"] * 1000 != 24 * true["t_ms"]
        ):
            raise ValueError("Reference and track times differ.")
        if estimate["head"] is None:
            continue
        a, b = np.array(true["head"]), np.array(estimate["head"])
        intersection = np.maximum(0, np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2])).prod()
        union = (a[2:] - a[:2]).prod() + (b[2:] - b[:2]).prod() - intersection
        overlaps.append(float(intersection / union))
        shift = ((a[:2] + a[2:]) - (b[:2] + b[2:])) / 2
        distances.append(float(np.linalg.norm(shift * [1280, 720])))
    return {
        "tracked": len(overlaps),
        "mean_iou": sum(overlaps) / len(reference),
        "min_iou": min(overlaps, default=None),
        "median_px": float(np.median(distances)) if distances else None,
        "max_px": max(distances, default=None),
    }


def verify(root: Path = ROOT, films: Path | None = None):
    data = json.loads((root / "docs" / "render-checks.json").read_bytes())
    old = json.loads((root / "docs" / "render-baseline.json").read_bytes())
    hashes = data["hashes"]
    films = films or root / "demo"
    geometry = data["geometry"]
    if any(
        geometry[k]["rays"] != n or geometry[k]["min_margin_mm"] <= 0
        for k, n in (("shelf", 672), ("phone", 72))
    ):
        raise ValueError("Unexpected held pupil ray counts or clearance.")
    result = {}
    for sid, folder, prefix in (("demo", films, ""), ("rotation", films / "rotation", "rotation/")):
        _, clip, movie, reference = read_demo(folder)
        previous = old["studies"][sid]
        if (
            reference != old["reference"]
            or [[k, min(k + 500, clip.duration_ms)] for k in range(0, clip.duration_ms, 500)]
            != old["windows_ms"]
        ):
            raise ValueError("The reference or time windows changed.")
        if clip.layout.model_dump(mode="json") != previous["layout"]:
            raise ValueError("Study marks or zone names changed.")
        if (
            previous["sha256"] != hashes["original"][prefix + "scene.mp4"]
            or movie.digest != hashes["revised"][prefix + "scene.mp4"]
            or previous["sha256"] == movie.digest
        ):
            raise ValueError("Unexpected original or revised film.")
        for name in ("scene.json", "empty.webp"):
            raw = (folder / name).read_bytes()
            if name.endswith(".json"):
                # The rendered scene receipts were produced on Windows, before packaging as LF.
                raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            if (
                hashes["original"][prefix + name] != hashes["revised"][prefix + name]
                or hashlib.sha256(raw).hexdigest() != hashes["revised"][prefix + name]
            ):
                raise ValueError("Shelf or script changed between renders.")
        for key in ("gaze", "detector"):
            saved = json.loads((folder / (key + ".json")).read_bytes())
            result[sid + " " + key] = compare_track(data["heads"], saved["observations"])
    return result


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
