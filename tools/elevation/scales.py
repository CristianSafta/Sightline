"""Run the local gaze reader on four scales of the already selected RGB frames."""

import argparse
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from tools.customer.trial import ROOT, check, dump, load, sha
from tools.elevation.archives import iter_trials, source_digest
from tools.elevation.design import design
from tools.elevation.measure import decode, measure
from tools.elevation.ov_gaze import DEFAULT_WEIGHTS, Elevation
from tools.elevation.packets import SOURCE_LOCK, WORK, instructions

PROTOCOL = ROOT / "docs/elevation-turn-protocol.md"
LOCK = "1572c67e7eef909631b0932b32bbfc83d15b001fd00e24735f94315455d01a7b"
FACTORS = (1, 2, 4, 8)


def reduce_rgb(rgb, factor):
    """Exact RGB block averaging, with ties rounded up in each byte channel."""
    h, w, c = rgb.shape
    if c != 3 or rgb.dtype != np.uint8 or factor not in FACTORS or w % factor or h % factor:
        raise ValueError("Unsupported shape, pixels or scale")
    if factor == 1:
        return rgb
    # An 8x8 block of pure white sums to 16,320 per channel.
    area = factor**2
    tiles = rgb.reshape(h // factor, factor, w // factor, factor, 3)
    return ((tiles.sum((1, 3), dtype=np.uint16) + area // 2) // area).astype(np.uint8)


def sample_at_scales(model, rgb, box):
    estimates = []
    for factor in FACTORS:
        reduced = reduce_rgb(rgb, factor)
        result = model.predict(reduced, [x / factor for x in box])
        if result["status"] == "ok":
            estimates.append(float(result["down_deg"]))
        elif result["status"] == "unresolved":
            estimates.append(result["reason"])
        else:
            raise ValueError("Unexpected inference result")
    return estimates


def _keys(row):
    yield "h2", 0
    yield "h5", 0
    if control := row.get("control"):
        yield control["marker"], -750
        yield control["marker"], 750


def collect(work: Path = WORK, weights: Path = DEFAULT_WEIGHTS):
    instructions()
    check(sha(PROTOCOL.read_bytes().replace(b"\r\n", b"\n")) == LOCK, "Protocol changed")
    check(source_digest(work / "source") == SOURCE_LOCK, "Source files changed")
    cv2.setNumThreads(1)
    model = Elevation(weights)
    source = {(i, h, t): folder for i, h, t, folder in iter_trials(work / "source")}
    collected = {}
    for n, ((person, pose), row) in enumerate(design().items(), 1):
        name = row["group"] + "-" + pose
        collected[name] = {}
        for target, anchor in _keys(row):
            key = target if not anchor else "before" if anchor < 0 else "after"
            path = source[person, pose, target]
            record = measure(path, anchor_ms=anchor)
            image = decode(path, record)
            results = sample_at_scales(model, image, record["bbox"])
            collected[name][key] = dict(measurement=record, predictions=results)
        if n % 10 == 0:
            print(n, "pose pairs completed", flush=True)
    dump(work / "scales.json", collected)
    return collected


def compare_original(frames, previous):
    """Check every original-scale output against the previous pair call in the correct order."""
    totals = Counter()
    for row in design().values():
        name = row["group"] + "-" + row["pose"]
        for mode, keys in (("changed", ("h2", "h5")), ("same", ("before", "after"))):
            if mode == "same" and "control" not in row:
                continue
            side = row["answer"] if mode == "changed" else row["control"]["later"]
            values = [frames[name][k]["predictions"][0] for k in keys]
            if side == "A":
                values.reverse()
            old = previous[name][mode]
            failures = {
                ab: value for ab, value in zip("ab", values, strict=True) if isinstance(value, str)
            }
            if failures:
                check(old == dict(status="unresolved", failures=failures), "Changed detection failure")
                totals["failed_pairs"] += 1
            else:
                check(old["gaze"]["down_deg"] == values, "Changed original-scale result")
                totals["same_values"] += 2
    return dict(totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    args = parser.parse_args()
    data = collect(args.work, args.weights)
    reference = args.work / "local.json"
    if reference.exists():
        print(compare_original(data, load(reference)))
    print("Private scores saved for 400 selections at four scales.")
