"""Render a standalone four-card setup photo from previously cached packaging art.

Use .venv/Scripts/python.exe tools/scene/markers.py from the project root.
The four 29-module PNGs belong in .local/marker-input/ as TL, TR, BR and BL.
Only .local/marker-art/ receives output. No inference footage is modified.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
from design import CACHE, DEMO, ROOT

WORK = ROOT / ".local" / "marker-art"
ART = ROOT / ".local" / "marker-input"
LABELS = ("TL", "TR", "BR", "BL")


def image(path):
    pixels = cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if pixels is None:
        raise ValueError("Could not decode " + path.name)
    return pixels


def centre(points):
    # The diagonals meet at the physical marker centre under perspective.
    p = np.column_stack([points, np.ones(4)])
    intersection = np.cross(np.cross(p[0], p[2]), np.cross(p[1], p[3]))
    return intersection[:2] / intersection[2]


def validate_cards():
    for key in LABELS:
        card = image(ART / (key + ".png"))
        h, w = card.shape
        if h != w or h % 29 != 0:
            raise ValueError(f"Expected a 29-module square for {key}.")
        unit = h // 29
        cells = card.reshape(29, unit, 29, unit)
        lo, hi = cells.min(axis=(1, 3)), cells.max(axis=(1, 3))
        if not np.array_equal(lo, hi) or not np.isin(lo, [0, 255]).all():
            raise ValueError(f"Expected black and white module artwork for {key}.")
        if cv2.boundingRect(255 - lo) != (4, 4, 21, 21):
            raise ValueError(f"Unexpected quiet zone for {key}.")
        if cv2.QRCodeDetector().detectAndDecode(card)[0] != f"SL1:{key}":
            raise ValueError(f"Unexpected artwork for {key}.")


def inspect(path):
    pixels = image(path)
    if pixels.shape != (720, 1280):
        raise ValueError("Unexpected camera resolution.")
    size = np.array([1280, 720])
    source = json.loads((DEMO / "scene.json").read_text(encoding="utf-8-sig"))
    records = json.loads((WORK / "projection.json").read_bytes())
    corners = source["layout"]["corners"]
    payloads = {}
    for key, expected in zip(LABELS, corners, strict=True):
        entry = records[key]
        if entry["centre"] != expected:
            raise ValueError("The render did not use the demo camera.")
        ink = np.array(entry["ink_corners"]) * size
        if np.linalg.norm(centre(ink) - size * expected) > 0.003:
            raise ValueError("The inked area does not align with the marked bay.")
        payloads[f"SL1:{key}"] = size * expected
    # Independent diagnostic on the whole frame. Do not use reference corners for detection.
    found, labels, quads, _ = cv2.QRCodeDetector().detectAndDecodeMulti(pixels)
    decoded = {}
    if found:
        for name, quad in zip(labels, quads, strict=True):
            if name in payloads:
                decoded[name] = round(float(np.linalg.norm(centre(quad) - payloads[name])), 3)
    result = {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "render": path.name,
        "opencv": cv2.__version__,
        "whole_frame_centre_error_px": decoded,
        "missing": sorted(set(payloads) - decoded.keys()),
    }
    (WORK / f"{path.stem}-check.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


def main():
    default = shutil.which("blender")
    windows = Path("C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")
    if not default and windows.is_file():
        default = str(windows)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=default)
    parser.add_argument("--threads", type=int, choices=(1, 2), default=2)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not all((ART / f"{key}.png").is_file() for key in LABELS):
        parser.error("Generate all four marker PNGs before rendering.")
    validate_cards()
    if not args.check_only:
        if not args.blender or not (CACHE / "carton0.png").exists():
            parser.error("Generate the original shelf art and install Blender 5.2 first.")
        options = {}
        if os.name == "nt":
            options["creationflags"] = (
                subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW
            )
        subprocess.run(
            [
                args.blender,
                "-b",
                "-t",
                str(args.threads),
                "--factory-startup",
                "--disable-autoexec",
                "--python-exit-code",
                "1",
                "-P",
                str(Path(__file__).with_name("marker_render.py")),
                "--",
                "preview" if args.preview else "full",
            ],
            check=True,
            **options,
        )
    inspect(WORK / ("preview.png" if args.preview else "setup.png"))


if __name__ == "__main__":
    main()
