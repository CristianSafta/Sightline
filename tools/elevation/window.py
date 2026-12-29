"""Explore whether head order survives every open-frame pairing.

This sensitivity check never reselects a frame for a reader. It consumes only
numeric NPY files from the already validated Gaze4HRI H2/H5 subset and counts
a pair only once. Compare the lower bound with zero before rounding.

Run python -m tools.elevation.window SOURCE_DIRECTORY after verifying the
archive hashes. Use --json FILE to store the 150 coded labels.
"""

import argparse
import hashlib
import json
import math
import random
from collections import Counter
from itertools import product
from pathlib import Path

import numpy as np

PEOPLE = sorted(set(range(1, 56)) - {17, 21, 28, 10, 20})
POSES = ("left", "middle", "right")
MARKERS = ("h2", "h5")
PIN = "20726d651f7103b39e172c393d23b87bce6da117b4c219ef9600b798cf0b01a3"


def _require(condition, error):
    if not condition:
        raise ValueError(error)


def _read(path):
    _require(8 < path.stat().st_size <= 2**20, "Unexpected array size")
    x = np.load(path, allow_pickle=False)
    _require(x.dtype.kind in "iuf" and np.isfinite(x).all(), "Expected finite numbers")
    return x


def _match(stream, times, width):
    _require(
        stream.ndim == 2
        and stream.shape[1] == width
        and len(stream) > 1
        and np.all(np.diff(stream[:, 0]) > 0),
        "Invalid numeric stream",
    )
    right = np.searchsorted(stream[:, 0], times).clip(max=len(stream) - 1)
    left = (right - 1).clip(min=0)
    earlier = abs(times - stream[left, 0]) <= abs(times - stream[right, 0])
    indices = np.where(earlier, left, right)
    _require(np.all(abs(times - stream[indices, 0]) <= 10), "A frame lacks synchronized measurements")
    return stream[indices, 1:]


def _down(xyz):
    """Positive-down world elevation via the arcsine of the normalized vertical component."""
    norms = np.linalg.norm(xyz, axis=1)
    _require(np.all(norms > abs(xyz[:, 2])), "Invalid or vertical ray")
    return np.degrees(np.arcsin(-xyz[:, 2] / norms))


def support(folder):
    """Return measured head and instructed target pitch for every eligible time."""
    t = _read(folder / "rgb_timestamps.npy")
    _require(t.ndim == 1 and len(t) >= 2 and np.all(np.diff(t) > 0), "Invalid RGB times")
    use = abs(2 * (t - t[0]) - (t[-1] - t[0])) <= 1000
    fields = sorted(folder.glob("blink_annotations_by_*.npy"))
    _require(1 <= len(fields) <= 2, "Missing or unexpected blink annotations")
    for path in fields:
        labels = _read(path)
        _require(labels.shape == t.shape and np.isin(labels, (0, 1, 2, 3)).all(), "Bad blink labels")
        use &= labels == 1
    _require(use.any(), "No open frame within 500 ms of the midpoint")
    boxes = _read(folder / "head_bboxes.npy")
    _require(
        boxes.shape == (len(t), 6)
        and np.all(boxes == np.trunc(boxes))
        and len(set(boxes[:, 4])) == 1
        and np.array_equal(boxes[:, 5], np.arange(len(t))),
        "Expected one box per frame in this subset",
    )
    x, y, u, v = boxes[use, :4].T
    _require(np.all((x >= 0) & (u <= 1920) & (x < u) & (y >= 0) & (v <= 1080) & (y < v)), "Bad box")
    poses = [
        _match(_read(folder / f"{name}_poses.npy"), t[use], 17).reshape(-1, 4, 4)
        for name in ("head", "camera")
    ]
    for p in poses:
        r = p[:, :3, :3]
        _require(
            np.all(p[:, 3, :] == [0, 0, 0, 1])
            and np.all(np.linalg.det(r) > 0)
            and np.max(abs(np.linalg.svd(r, compute_uv=False) - 1)) < 1e-7,
            "Invalid rotation",
        )
    eye, target = [
        _match(_read(folder / f"{kind}_positions.npy"), t[use], 4) for kind in ("eye", "target")
    ]
    # The first column of head-to-world gives head-forward in world axes.
    return _down(poses[0][:, :3, 0]), _down(target - eye)


def bounds(first, second):
    """Extreme H5 minus H2 deltas, equivalent to checking the Cartesian product."""
    _require(len(first) > 0 and len(second) > 0, "Empty frame set")
    return float(min(second) - max(first)), float(max(second) - min(first))


def classify(low, high):
    _require(math.isfinite(low) and math.isfinite(high) and low <= high, "Invalid pitch bounds")
    if low > 0:
        return "aligned"
    if high < 0:
        return "opposed"
    # Includes ties even if nobody is strictly reversed.
    return "variable"


def recalculate(source):
    paths = {}
    for ts in source.glob("*/subj_*/head_pose_*/h?/*/rgb_timestamps.npy"):
        folder = ts.parent
        who, pose, marker, clock = folder.parts[-4:]
        key = (int(who.removeprefix("subj_")), pose.removeprefix("head_pose_"), marker)
        _require(
            key not in paths and clock.isdecimal() and len(clock) == 13, "Duplicate or malformed trial"
        )
        paths[key] = folder
    _require(set(paths) == set(product(PEOPLE, POSES, MARKERS)), "Incomplete or unexpected trial panel")
    roster = list(PEOPLE)
    random.Random(650209).shuffle(roster)
    labels, limits = {}, []
    frames = combinations = 0
    for i, who in enumerate(roster, 1):
        for pose in POSES:
            (a, first), (b, second) = (support(paths[who, pose, m]) for m in MARKERS)
            target_min, _ = bounds(first, second)
            _require(target_min > 0, "Unexpected marker ordering")
            low, high = bounds(a, b)
            labels[f"{i:02d}-{pose}"] = classify(low, high)
            limits.append((target_min, low, high))
            frames += len(a) + len(b)
            combinations += len(a) * len(b)
    summary = {
        "eligible_frames": frames,
        "time_combinations": combinations,
        "target_min_deg": min(v[0] for v in limits),
        "head_nearest_bound_deg": min(abs(x) for _, low, high in limits for x in (low, high)),
        "ties_at_bound": sum(low == 0 or high == 0 for _, low, high in limits),
        "pairs": dict(Counter(labels.values())),
        "people": {
            label: len({k.split("-")[0] for k, v in labels.items() if v == label})
            for label in sorted(set(labels.values()))
        },
    }
    return labels, summary


def encode(labels):
    return (json.dumps(labels, sort_keys=True, indent=2) + "\n").encode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    labels, summary = recalculate(args.source)
    data = encode(labels)
    digest = hashlib.sha256(data).hexdigest()
    _require(digest == PIN, "Unexpected timing classes")
    if args.json:
        with args.json.open("xb") as fp:
            fp.write(data)
    print(json.dumps(summary | {"sha256": digest}, indent=2))


if __name__ == "__main__":
    main()
