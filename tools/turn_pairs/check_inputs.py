"""Verify every panel against earlier pictures, masks, order and repeated exposures.

This reads local inputs and does not read replies. It checks all shared pixels
with the preceding comparison before testing the withheld conditions.
"""

from collections import Counter
from io import BytesIO

import numpy as np
from PIL import Image

from tools.customer.trial import check, load, sha
from tools.elevation.design import design as original_plan
from tools.elevation.packets import MASKS
from tools.elevation.readings import inputs
from tools.glance.packets import code_for
from tools.turn_pairs.design import EDGES, GROUPS, MODES, POSES, TRIALS, plan, sequence
from tools.turn_pairs.packets import ORIGINAL, WORK, question


def panels(path, digest):
    data = path.read_bytes()
    check(sha(data) == digest, "Altered input")
    with Image.open(BytesIO(data)) as original:
        check(
            original.format == "PNG" and original.mode == "RGB" and not original.info,
            "Non-RGB or metadata",
        )
        h = original.height
        check(original.width == 2 * h + 16 and h <= 1080, "Size mismatch")
        rgb = np.asarray(original)
    check(np.all(rgb[:, h : h + 16] == 128), "Unexpected separator")
    return rgb[:, :h], rgb[:, h + 16 :]


def square(heads, step):
    x1, y1, x2, y2 = zip(*heads, strict=True)
    w = max(max(x2) - min(x1), max(y2) - min(y1))
    n = step * ((11 * w + 10 * step - 1) // (10 * step))
    x = max(0, min(1920 - n, (min(x1) + max(x2) - n) // 2))
    y = max(0, min(1080 - n, (min(y1) + max(y2) - n) // 2))
    return (x, y, n)


def subarray(pixels, area, overlap):
    x, y, w = area
    left, top, right, bottom = overlap
    check(pixels.shape == (w, w, 3), "Unexpected panel size")
    check(x <= left < right <= x + w and y <= top < bottom <= y + w, "Bad overlap")
    return pixels[top - y : bottom - y, left - x : right - x]


def downsample(src, factor):
    """Use floating means of integer samples to double-check the integer sums."""
    h, w, _ = src.shape
    low = src.reshape(h // factor, factor, w // factor, factor, 3).mean(axis=(1, 3))
    low = np.floor(low + 0.5).astype(np.uint8)
    i = np.arange(h) // factor
    j = np.arange(w) // factor
    return low[i[:, None], j[None, :]]


def group_reference(g, old, meta, masks):
    positions = {}
    regions = []
    for p, name in POSES.items():
        key = g + "-" + name
        boxes = [meta[key]["h" + z]["measurement"]["bbox"] for z in "25"]
        positions[p] = square(boxes, 1)
        regions.extend(boxes)
    area = square(regions, 8)
    a, b, n = area
    references = {}
    hidden = []
    for p, name in POSES.items():
        key = g + "-" + name
        x, y, w = positions[p]
        pp, side = old[key]
        left_edge, t, r, d = masks[key]
        hidden.append((left_edge + x, t + y, r + x, d + y))
        overlap = (max(x, a), max(y, b), min(x + w, a + n), min(y + w, b + n))
        check(
            (overlap[2] - overlap[0]) * (overlap[3] - overlap[1]) >= w * w * 0.8, "Insufficient overlap"
        )
        for z in "25":
            which = 0 if (z == "5") == (side == "A") else 1
            references[p, z] = (overlap, subarray(pp[which], positions[p], overlap))
    left_edge = min(x[0] for x in hidden)
    t = min(x[1] for x in hidden)
    r = max(x[2] for x in hidden)
    d = max(x[3] for x in hidden)
    covers = {"eyes": (left_edge, t, r, d), "lower": (left_edge, d + 8, r, 2 * d - t + 8)}
    return area, covers, references


def compare_mode(mode, panel, expected, area, covers):
    if mode in ("eyes", "lower"):
        result = expected.copy()
        subarray(result, area, covers[mode])[:] = 128
    elif mode in ("quarter", "eighth"):
        result = downsample(expected, 4 if mode == "quarter" else 8)
    else:
        raise ValueError("Unknown image change")
    check(np.array_equal(panel, result), "Unexpected change to panel")


def verify(work=WORK, original=ORIGINAL):
    inputs(original)
    prompt = question()
    old = load(original / "records.json")
    sides = {r["group"] + "-" + r["pose"]: r["answer"] for r in original_plan().values()}
    old_pairs = {r["name"]: (z, r["png"]) for z, r in old.items() if r["mode"] == "visible"}
    meta = load(original / "scales.json")
    masks = load(MASKS)
    crops = load(work / "crops.json")
    records = load(work / "records.json")
    check(sequence(records) == load(work / "order.json"), "Different order")
    mapping = {(r["name"], r["mode"]): code for code, r in records.items()}
    check(len(mapping) == TRIALS, "Duplicated task")
    pixels = {}
    counts = Counter()
    for group in GROUPS:
        tasks = {
            name: (panels(original / "images" / z / "1.png", digest), sides[name])
            for name, (z, digest) in old_pairs.items()
            if name.startswith(group + "-")
        }
        area, covers, references = group_reference(group, tasks, meta, masks)
        x, y, w = area
        check(
            crops[group]
            == {"area": [x, y, x + w, y + w], "bands": {k: list(v) for k, v in covers.items()}},
            "Panel geometry",
        )
        for g, pq, left, extra in plan():
            if group != g:
                continue
            for markers in EDGES:
                name = "-".join((g, pq, markers))
                base = None
                for mode in MODES if extra else ("visible",):
                    code = mapping.pop((name, mode))
                    row = records[code]
                    text = (work / "images" / code / "read.txt").read_bytes()
                    check(text == prompt.encode("ascii") and sha(text) == row["text"], "Wrong question")
                    check(code == code_for(row["png"], prompt), "Different ID")
                    pp = panels(work / "images" / code / "1.png", row["png"])
                    for which, (p, z) in enumerate(zip(pq, markers, strict=True)):
                        pos = which if left else 1 - which
                        pic = pp[pos]
                        if mode == "visible":
                            key = (g, p, z)
                            overlap, reference = references[p, z]
                            check(
                                np.array_equal(subarray(pic, area, overlap), reference),
                                "Shared pixels differ",
                            )
                            digest = sha(pic.tobytes())
                            check(digest == pixels.setdefault(key, digest), "Repeated photo differs")
                            counts[g, p, z, pos] += 1
                        else:
                            check(base is not None, "Need uncovered pair first")
                            compare_mode(mode, pic, base[pos], area, covers)
                    if mode == "visible":
                        base = pp
    check(not mapping and len(set(pixels.values())) == 300, "Missing or duplicated frame")
    check(len(counts) == 600 and set(counts.values()) == {2}, "Repeated presentation count")
    return TRIALS


if __name__ == "__main__":
    print(verify(), "verified presentations. 300 unique source views, each twice on each side.")
