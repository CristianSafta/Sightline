"""How much of each eye movement survives square RGB averaging?

The calculation operates on the signed channel difference in and around
a fixed eye rectangle. No image is resampled, encoded or exported.
"""

from __future__ import annotations

import json
from hashlib import sha256
from statistics import median

import numpy as np

from tools.glance.packets import ROOT, public_rgb
from tools.scene.glance import glance_pixels as photos
from tools.scene.glance import glance_plan as plan
from tools.scene.glance import glance_proof as proof

FACTORS = (1, 2, 4, 8, 16)
THRESHOLD = 12


def response(delta, box, n):
    """Evaluate every full n×n block touching the eye rectangle.

    For each of the n² possible alignments count how many bins retain a
    channel difference of at least THRESHOLD. A signed sum before the
    absolute value allows adjacent bright/dark changes to cancel.
    """
    x0, y0, x1, y1 = box
    margin = n - 1
    if x0 < margin or y0 < margin or x1 + margin > delta.shape[1] or y1 + margin > delta.shape[0]:
        raise ValueError("A partial block would be needed.")
    crop = delta[y0 - margin : y1 + margin, x0 - margin : x1 + margin]
    integral = np.pad(crop, ((1, 0), (1, 0), (0, 0))).cumsum(axis=0).cumsum(axis=1)
    summed = integral[n:, n:] - integral[n:, :-n] - integral[:-n, n:] + integral[:-n, :-n]
    peaks = np.abs(summed).max(axis=2) / (n * n)
    counts = []
    signals = []
    for dy in range(n):
        for dx in range(n):
            group = peaks[dy::n, dx::n]
            signals.append(float(group.max()))
            counts.append(int(np.count_nonzero(group >= THRESHOLD)))
    return dict(
        ge12=[min(counts), median(counts), max(counts)],
        peak=[round(x, 4) for x in (min(signals), median(signals), max(signals))],
        passing_phases=sum(c > 0 for c in counts),
        phases=len(counts),
    )


def measure(root=ROOT):
    doc = photos.read(root / "tools/scene/glance/audit.json")
    proof.verify(doc)
    pairs = {}
    for block in plan.BLOCKS:
        keys = [plan.key((*block, e)) for e in plan.EYES]
        first, second = [
            np.frombuffer(public_rgb(root, key), dtype=np.uint8).reshape(720, 1280, 3) for key in keys
        ]
        for key, image in zip(keys, (first, second), strict=True):
            if sha256(image.tobytes()).hexdigest() != doc["rows"][key]["rgb_sha256"]:
                raise ValueError("Picture changed " + key)
        delta = first.astype(np.int16) - second
        window = proof.eye_box(*[doc["rows"][k] for k in keys])
        values = {str(n): response(delta, window, n) for n in FACTORS}
        key = plan.key(block)
        evidence = doc["pairs"][key]
        if values["1"]["ge12"][0] != evidence["eye_changed_ge12_px"]:
            raise ValueError("Native count mismatch")
        pairs[key] = values
    summary = {}
    for camera in plan.VIEWS:
        subset = [v for k, v in pairs.items() if k.startswith(camera + "-")]
        if not subset:
            continue
        summary[camera] = {}
        for k in map(str, FACTORS):
            entries = [v[k] for v in subset]
            summary[camera][k] = dict(
                pairs=len(entries),
                phases=sum(d["phases"] for d in entries),
                passing_phases=sum(d["passing_phases"] for d in entries),
                always=sum(d["phases"] == d["passing_phases"] for d in entries),
                sometimes=sum(0 < d["passing_phases"] < d["phases"] for d in entries),
                never=sum(not d["passing_phases"] for d in entries),
                median_high_bins=median(d["ge12"][1] for d in entries),
                peak_range=[min(d["peak"][0] for d in entries), max(d["peak"][2] for d in entries)],
            )
    return dict(
        threshold=THRESHOLD,
        summary=summary,
        pairs=pairs,
        ordered_rgb_sha256=doc["summary"]["ordered_rgb_sha256"],
        units="signed 8-bit RGB channel values averaged inside a square before absolute difference",
    )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
