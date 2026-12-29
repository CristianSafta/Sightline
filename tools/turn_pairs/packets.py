"""Build each blinded four-photo comparison locally. No model or network calls."""

import argparse
from io import BytesIO
from itertools import product
from pathlib import Path

import numpy as np
from PIL import Image

from tools.customer.trial import ROOT, check, dump, load, sha, write
from tools.elevation.archives import iter_trials, source_digest
from tools.elevation.crop import FILL, GAP, band_boxes, frame, union
from tools.elevation.design import design as reference_plan
from tools.elevation.measure import SIZE, decode, measure
from tools.elevation.packets import MASK_LOCK, MASKS, SOURCE_LOCK, instructions
from tools.elevation.packets import WORK as ORIGINAL
from tools.elevation.scales import reduce_rgb
from tools.glance.packets import code_for
from tools.turn_pairs.design import EDGES, GROUPS, MODES, POSES, TRIALS, balance, plan, sequence

PROTOCOL = Path(__file__).resolve().parents[2] / "docs/turn-pairs-protocol.md"
LOCK = "efbfbfff491a79e9984c5299c0538f0cc3219884ec357ab61285522638aeb675"
WORK = ROOT / ".local/turn16"


def question():
    data = PROTOCOL.read_bytes().replace(b"\r\n", b"\n")
    check(sha(data) == LOCK, "Altered turn protocol")
    text = instructions()
    check(
        [line[2:] + b"\n" for line in data.splitlines() if line.startswith(b"> ")]
        == [text.encode("ascii")],
        "Changed question",
    )
    return text


def region(boxes):
    """Round up a padded union once so every detail level has exactly the same extent."""
    x, y, u, v = union(boxes)
    w, h = SIZE
    size = 8 * ((11 * max(u - x, v - y) + 79) // 80)
    check(0 <= x < u <= w and 0 <= y < v <= h and 0 < size <= min(w, h), "Bad head union")
    left = max(0, min(w - size, (x + u - size) // 2))
    top = max(0, min(h - size, (y + v - size) // 2))
    return left, top, left + size, top + size


def bands(area, heads, masks):
    full = []
    for p in POSES:
        original = frame(heads[p, "2"], heads[p, "5"])
        full.append(band_boxes(original, masks[p])["eyes"])
    x, y = area[:2]
    a, b, u, v = union(full)
    return band_boxes(area, (a - x, b - y, u - x, v - y))


def condition(rgb, area, masks, mode):
    x, y, u, v = area
    check(rgb.dtype == np.uint8 and rgb.shape == (SIZE[1], SIZE[0], 3), "Expected full-size RGB")
    crop = rgb[y:v, x:u]
    check(
        crop.shape == (v - y, u - x, 3) and v - y == u - x and 0 < v - y and (v - y) % 8 == 0,
        "Unaligned crop",
    )
    if mode == "visible":
        return crop
    if mode in ("eyes", "lower"):
        a, b, c, d = masks[mode]
        check(x <= a < c <= u and y <= b < d <= v, "Invalid cover")
        out = crop.copy()
        out[b - y : d - y, a - x : c - x] = FILL
        return out
    if mode in ("quarter", "eighth"):
        scale = 4 if mode == "quarter" else 8
        return reduce_rgb(crop, scale).repeat(scale, 0).repeat(scale, 1)
    raise ValueError("Unsupported condition")


def png(a, b, earlier_left):
    check(
        type(earlier_left) is bool and a.shape == b.shape and a.dtype == b.dtype == np.uint8,
        "Invalid order or crops",
    )
    left, right = (a, b) if earlier_left else (b, a)
    spacer = np.full((a.shape[0], GAP, 3), FILL, dtype=np.uint8)
    plate = np.concatenate((left, spacer, right), axis=1)
    buf = BytesIO()
    Image.fromarray(plate).save(buf, "PNG", compress_level=3)
    return buf.getvalue()


def add(work, records, prompt, group, poses, markers, mode, encoded):
    digest = sha(encoded)
    code = code_for(digest, prompt)
    check(code not in records, "Duplicate input")
    folder = work / "images" / code
    text = prompt.encode("ascii")
    write(folder / "read.txt", text)
    write(folder / "1.png", encoded)
    records[code] = dict(name=group + "-" + poses + "-" + markers, mode=mode, png=digest, text=sha(text))


def source_frames(source):
    check(source_digest(source) == SOURCE_LOCK, "Source bytes changed")
    reference = reference_plan()
    paths = {}
    for person, pose, target, path in iter_trials(source):
        k = (reference[person, pose]["group"], pose[0], target[-1])
        check(k not in paths, "Repeated source photo")
        paths[k] = path
    check(set(paths) == set(product(GROUPS, POSES, "25")), "Incomplete source")
    return paths


def prepare(work=WORK, original=ORIGINAL):
    prompt = question()
    balance()
    check(sha(MASKS.read_bytes().replace(b"\r\n", b"\n")) == MASK_LOCK, "Changed mask layout")
    masks = load(MASKS)
    meta = load(original / "scales.json")
    paths = source_frames(original / "source")
    records = {}
    crops = {}
    display = list(plan())
    for i, g in enumerate(GROUPS, 1):
        heads, source = {}, {}
        for p, m in product(POSES, "25"):
            path = paths[g, p, m]
            sample = measure(path)
            check(sample == meta[g + "-" + POSES[p]]["h" + m]["measurement"], "Different source frame")
            heads[p, m] = sample["bbox"]
            source[p, m] = decode(path, sample)
        area = region(heads.values())
        covers = bands(area, heads, {p: masks[g + "-" + name] for p, name in POSES.items()})
        crops[g] = dict(area=area, bands=covers)
        for group, poses, earlier_left, extra in display:
            if group != g:
                continue
            p, q = poses
            for mode in MODES if extra else ("visible",):
                panels = {
                    (r, m): condition(source[r, m], area, covers, mode) for r, m in product(poses, "25")
                }
                for ab in EDGES:
                    a, b = ab
                    encoded = png(panels[p, a], panels[q, b], earlier_left)
                    add(work, records, prompt, g, poses, ab, mode, encoded)
        if i % 5 == 0:
            print(i, "people", len(records), "presentations", flush=True)
    check(len(records) == TRIALS, "Wrong number of tasks")
    dump(work / "records.json", records)
    dump(work / "crops.json", crops)
    dump(work / "order.json", sequence(records))
    return {key: sha((work / (key + ".json")).read_bytes()) for key in ("records", "crops", "order")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--original", type=Path, default=ORIGINAL)
    args = parser.parse_args()
    print(prepare(args.work, args.original))
