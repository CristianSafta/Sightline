"""Record and independently count intervals where tracking the first print worked."""

from __future__ import annotations

import argparse
import json
import math

import numpy as np

from tools.soup.cases import keep, sha
from tools.soup.evidence import SOURCE_PATCH
from tools.soup.score import dump
from tools.soup.source import CACHE, CAN, ROOT, SERIES, VERSION, need

FILE = "docs/recovery-motion.json"
DIGEST = "e655e0b5fbd32280b3b456bd0f992875f3e8dbac47ea03a1527ae0583ea98d79"
TRACKER = "d8750bad70baf7519baf7f2e7e3ba00ec73fb071a3dc5dfa9476ef3c951fbffb"
COUNT = SERIES["solo"][1]


def spans(values):
    edges = np.flatnonzero(np.diff(np.r_[False, values, False]))
    return edges.reshape(-1, 2).tolist()


def derive(folder):
    data = json.loads((folder / "tracker.json").read_bytes())
    recorded = np.array([s["status"] == "observed" for s in data["samples"]])
    need(recorded.shape == (COUNT,), "Wrong sample count")
    with np.load(folder / "poses.npz", allow_pickle=False) as p:
        pose = p["poses"][:, :3, 3]
        movement = np.linalg.norm(pose - pose[0], axis=1) * 1000
        need(np.array_equal(recorded, p["tracker"][:, 0] >= 0), "Tracker coverage differs")
        locations = [[s["x"] * 640, s["y"] * 480] for s in data["samples"] if s["status"] == "observed"]
        need(np.allclose(locations, p["tracker"][recorded]), "Tracker locations differ")
        need(np.all(p["tracker"][recorded] == [332, 317]), "Print moved in reported frames")
        return {
            "source": "YCBMultiTrack-Real",
            "revision": VERSION,
            "recording": CAN,
            "tracker": TRACKER,
            "patch": SOURCE_PATCH,
            "frames": COUNT,
            "selected": data["selected"],
            "units": "Zero-based frames, exclusive upper bounds",
            "in_image": spans(p["inpic"]),
            "visible_mask": spans(p["mask"]),
            "possible_surface": spans(p["valid"]),
            "observed": spans(recorded),
            "mask_hit": spans(p["hit"]),
            "reported_xy": [332, 317],
            "initial_depth_mm": round(float(p["z"][0]) * 1000),
            "max_translation_mm_while_reporting": round(float(movement[recorded].max()), 4),
            "max_projection_error_px_while_reporting": round(float(p["err"][recorded].max()), 4),
        }


def expand(runs):
    mask = np.zeros(COUNT, dtype=bool)
    for a, b in runs:
        need(type(a) is int and type(b) is int and 0 <= a < b <= COUNT, "Invalid interval")
        mask[a:b] = True
    need(spans(mask) == runs, "Intervals must be ordered and disjoint")
    return mask


def summarize(record):
    visible = expand(record["in_image"]) & expand(record["visible_mask"])
    possible = expand(record["possible_surface"])
    seen = expand(record["observed"])
    on_can = expand(record["mask_hit"])
    need(np.all(~possible | visible), "Point test requires both visibility flags")
    need(np.all(~on_can | seen), "Mask hits without a report")
    need(np.any(seen), "No observations")
    last = int(np.flatnonzero(seen)[-1])
    need(
        all(
            math.isfinite(record[key]) and record[key] >= 0
            for key in ("max_translation_mm_while_reporting", "max_projection_error_px_while_reporting")
        ),
        "Missing distance",
    )
    return dict(
        frames=COUNT,
        reports=int(seen.sum()),
        last=last,
        reported_on_visible_masks=int(np.sum(seen & visible & on_can)),
        visible=int(visible.sum()),
        visible_after_last=int(visible[last + 1 :].sum()),
        possible=int(possible.sum()),
        possible_without_report=int(np.sum(possible & ~seen)),
    )


def verify(root=ROOT):
    raw = (root / FILE).read_bytes().replace(b"\r\n", b"\n")
    need(sha(raw) == DIGEST, "Development report changed")
    record = json.loads(raw)
    need(
        sha((root / "ui/productTrack.ts").read_bytes().replace(b"\r\n", b"\n"))
        == record["tracker"]
        == TRACKER,
        "Tracker changed",
    )
    need(
        record["frames"] == COUNT and record["patch"] == SOURCE_PATCH and record["revision"] == VERSION,
        "Setup changed",
    )
    return summarize(record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", action="store_true", help="Recheck cached development measurements.")
    args = parser.parse_args()
    if args.source:
        raw = dump(derive(CACHE / "solo"))
        print(sha(raw))
        keep(ROOT / FILE, raw)
    print(verify())
