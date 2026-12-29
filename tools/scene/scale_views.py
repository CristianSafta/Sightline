"""Make lossless scanner inputs for the six extra Blender views in the scale protocol."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "tools" / "scene" / "scale"
RENDERED = ROOT / ".local" / "scale-views"
FOLDER = ROOT / ".local" / "scale-inputs"
NAMES = ("front", "left", "high", "small", "one-small", "raised")


def inputs(names=NAMES, source=ARCHIVE):
    FOLDER.mkdir(exist_ok=True, parents=True)
    for name in names:
        raw = (source / f"{name}.png").read_bytes()
        rgb = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
        if rgb is None or rgb.shape != (720, 1280, 3):
            raise ValueError(f"Bad control view {name}")
        gray = cv2.cvtColor(rgb, cv2.COLOR_BGR2GRAY)
        record = json.loads((source / f"{name}.json").read_bytes())
        if name != record["name"]:
            raise ValueError("Unexpected render metadata")
        output = FOLDER / f"{name}.gray"
        output.write_bytes(gray.tobytes())
        print(name, hashlib.sha256(raw).hexdigest(), hashlib.sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*", help="Optional subset of rendered views")
    parser.add_argument("--rendered", action="store_true", help="Use new .local/scale-views renders")
    args = parser.parse_args()
    if any(key not in NAMES for key in args.names):
        parser.error("Unknown test view.")
    inputs(args.names or NAMES, RENDERED if args.rendered else ARCHIVE)
