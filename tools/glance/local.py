"""One local gaze-model pass. Deliberately supply the rendered head box."""

from __future__ import annotations

from math import isfinite
from statistics import mean

import numpy as np

from sightline.gaze.estimate import MIN_SCORE, peak_from
from sightline.gaze.weights import BACKBONE, DECODER
from tools.customer.trial import ROOT, check, dump, load, sha
from tools.glance.packets import EYES, NAMES, SIZE, public_rgb, references
from tools.glance.score import AXES, pairs, scores

LOCK = "e8e63c47803ffc823e207ddcd3180413f9e1f8b5e1244aa08fc63631a80d7699"
GRID = 32
HEAT = 64


def plan(root=ROOT):
    source = (root / "docs/glance-local-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    check(sha(source) == LOCK, "Changed local protocol")


def head(row):
    return tuple(v / SIZE[i % 2] for i, v in enumerate(row["head_box"]))


def mask(row):
    return tuple(round(v * GRID) for v in head(row))


def contains(box, x, y):
    left, top, right, bottom = box
    return (left <= x) & (x <= right) & (top <= y) & (y <= bottom)


def maxima(heat, box):
    ys, xs = np.indices(heat.shape)
    selected = contains(box, (xs + 0.5) * SIZE[0] / heat.shape[1], (ys + 0.5) * SIZE[1] / heat.shape[0])
    check(selected.any(), "Empty can box")
    return float(heat[selected].max())


def prediction(row, heat, inside):
    check(heat.shape == (HEAT, HEAT), "Unexpected grid")
    peak = peak_from(heat, inside)
    return dict(
        px=[v * w for v, w in zip(peak.point, SIZE, strict=True)],
        strength=peak.strength,
        inside=peak.in_frame,
        boxes={k: maxima(heat, row["drinks"][k]["box"]) for k in EYES},
    )


def location(row, out):
    x, y = out["px"]
    if (
        contains(row["head_box"], x, y)
        or out["inside"] < 0.5
        or out["strength"] * out["inside"] < MIN_SCORE
    ):
        return "U"
    return next((k for k in EYES if contains(row["drinks"][k]["box"], x, y)), "X")


def difference(out):
    return out["boxes"]["A"] - out["boxes"]["B"]


def choice(out):
    delta = difference(out)
    return "A" if delta > 0 else "B" if delta < 0 else "U"


def validate(row, out):
    px = out["px"]
    check(
        len(px) == 2
        and all(0 < v < w and (v * HEAT / w) % 1 == 0.5 for v, w in zip(px, SIZE, strict=True)),
        "Invalid peak",
    )
    check(set(out["boxes"]) == set(EYES), "Missing can")
    vals = [out["inside"], out["strength"], *out["boxes"].values()]
    check(all(isfinite(v) and 0 <= v <= 1 for v in vals), "Invalid model value")
    for k in EYES:
        val = out["boxes"][k]
        check(val <= out["strength"], "Peak smaller than can response")
        if contains(row["drinks"][k]["box"], *px):
            check(val == out["strength"], "Peak in box missing")


def verify_masks(refs):
    for a, b in pairs("eyes"):
        check(mask(refs[a]) == mask(refs[b]), "A head mask reveals the target")
        for k in EYES:
            check(
                refs[a]["drinks"][k]["box"] == refs[b]["drinks"][k]["box"],
                "Can box changed within eye pair",
            )


def report(outputs, root=ROOT):
    plan(root)
    refs = references(root)
    verify_masks(refs)
    check(set(outputs) == set(NAMES), "Missing local result")
    for name, result in outputs.items():
        validate(refs[name], result)
    box = {k: choice(v) for k, v in outputs.items()}
    point = {k: location(refs[k], v) for k, v in outputs.items()}
    change = {
        axis: round(
            mean(abs(difference(outputs[a]) - difference(outputs[b])) for a, b in pairs(axis)), 9
        )
        for axis in AXES
    }
    return dict(
        schema="sightline-glance-local/1",
        protocol=LOCK,
        model="Gaze-LLE ViT-B/14 in-out",
        weights=[r.sha256 for r in (BACKBONE, DECODER)],
        backend="PyTorch CPU FP32",
        head_grid=GRID,
        heat_grid=HEAT,
        threshold=MIN_SCORE,
        outputs=outputs,
        box=box,
        point=point,
        summary=dict(box=scores(box), point=scores(point), change=change),
    )


def run():
    import torch

    from sightline.gaze.model import GRID as ACTUAL_GRID
    from sightline.gaze.model import get_model

    plan()
    check(GRID == ACTUAL_GRID, "Head grid changed")
    refs = references()
    verify_masks(refs)
    torch.set_num_threads(1)
    model = get_model()
    outputs = {}
    for name in NAMES:
        pixels = public_rgb(ROOT, name)
        row = refs[name]
        check(sha(pixels) == row["rgb_sha256"], "Changed RGB input")
        rgb = np.frombuffer(pixels, dtype=np.uint8).reshape(SIZE[1], SIZE[0], 3).copy()
        heat, inside = model.predict(rgb, head(row))
        outputs[name] = prediction(row, heat, inside)
    return report(outputs)


if __name__ == "__main__":
    path = ROOT / "docs/glance-local.json"
    result = run()
    if path.exists():
        prior = load(path)
        check(all(result[k] == prior[k] for k in ("point", "box")), "Recomputed assignments differ")
        print("Assignments reproduced. Recorded scores preserved.")
    else:
        dump(path, result)
    print(sha(path.read_bytes()), result["summary"])
