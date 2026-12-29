"""Prepare the fixed, disjoint five-condition photo test offline. Never collect answers."""

from __future__ import annotations

import argparse
import random
from itertools import combinations, product
from math import ceil, floor
from pathlib import Path
from statistics import median

import numpy as np
from PIL import Image

from tools.customer.trial import ROOT, check, dump, sha, write
from tools.glance.packets import code_for
from tools.referent import sample as original
from tools.referent.plates import encode, selected_images
from tools.referent.sample import CAMERA, CHOICES, FACE, SITE, SOURCE, SPACE, catalogue, settings

WORK = ROOT / ".local/resolution14"
LOCK = "4fb14fecd284316891e38ba81430cbbfdc6341eb35bd29b3636d7dad541b1222"
MODES = ("native", "half", "quarter", "eyes", "lower")
CELLS = tuple(product(CAMERA, SPACE))
LINES = tuple(tuple(range(i, i + 3)) for i in (0, 3, 6)) + tuple(tuple(range(i, 9, 3)) for i in range(3))
PROTECTED = {"13": [[332, 156, 360, 180]]}


def protocol(root=ROOT):
    data = (root / "docs/referent-stress-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    check(sha(data) == LOCK, "Changed stress protocol")
    return data.decode("utf-8").splitlines()


def prompts(root=ROOT):
    lines = [s[2:] + "\n" for s in protocol(root) if s.startswith("> ")]
    check(lines == [original.prompts(root)["photo"]], "Different Photo prompt")
    return dict.fromkeys(MODES, lines[0])


def masks(root=ROOT):
    """Read the preselected half-open rectangles directly from the locked table."""
    regions = {}
    for line in protocol(root):
        if not line.startswith("| ") or not line[2].isdigit():
            continue
        key, *cells = [v.strip() for v in line.strip("|").split("|")]
        x, y, u, v, left, top = map(int, cells)
        right, bottom = left + u - x, top + v - y
        check(
            0 <= x < u <= 448 and 0 <= left < right <= 448 and 0 <= y < v <= top < bottom <= 448,
            "Invalid mask extents",
        )
        check(key not in regions, "Duplicate setting")
        regions[key] = ([x, y, u, v], [left, top, right, bottom])
    check(list(regions) == [f"{i:02}" for i in range(1, 19)], "Missing mask")
    return regions


def repeats(square):
    return sum(square[i] == square[j] for line in LINES for i, j in combinations(line, 2))


def layout(groups, old, site, rng):
    names = sorted({k[3] for k in groups if k[0] == site})
    available = {k for k, g in groups.items() if len(g) == 6 and k not in old}
    options = [[name for name in names if (site, view, gap, name) in available] for view, gap in CELLS]
    valid = [sq for sq in product(*options) if all(sq.count(name) == 3 for name in names)]
    best = min(map(repeats, valid), default=None)
    tied = sorted(sq for sq in valid if repeats(sq) == best)
    check((len(valid), best, len(tied)) == (12, 3, 2), "Different layout constraints")
    return rng.choice(tied)


def object_groups(square):
    return [tuple(i for i, name in enumerate(square) if name == label) for label in sorted(set(square))]


def split(bits, lines):
    return all(sum(bits[i] for i in group) in (1, 2) for group in lines)


def vectors(square):
    lines = [*LINES, *object_groups(square)]
    return [b for b in product((0, 1), repeat=9) if sum(b) in (4, 5) and split(b, lines)]


def pooled_counts(bits):
    return [sum(bits[i] + bits[9 + i] for i in line) for line in LINES]


def assignments(squares):
    """Balance head side and the letter on the right, then constrain their agreement."""
    choices = sorted(
        a + b for a, b in product(*(vectors(sq) for sq in squares)) if pooled_counts(a + b) == [3] * 6
    )
    objects = [object_groups(sq) for sq in squares]
    allowed = []
    for heads, first in product(choices, repeat=2):
        same = tuple(h == f for h, f in zip(heads, first, strict=True))
        if sum(same) not in (8, 10) or any(k not in (2, 4) for k in pooled_counts(same)):
            continue
        halves = (same[:9], same[9:])
        if all(sum(b) in (4, 5) and split(b, g) for b, g in zip(halves, objects, strict=True)):
            allowed.append((heads, first))
    check((len(choices), len(allowed)) == (126, 192), "Unexpected assignment count")
    return random.Random(892701).choice(sorted(allowed))


def face_box(rows):
    """Union across all six author boxes, snapped outwards to the common block grid."""
    bounds = []
    for j, field in enumerate(FACE):
        extreme, snap = (min, floor) if j < 2 else (max, ceil)
        bounds.append(4 * snap(extreme(r[field] for r in rows) * 448 / 4))
    x, y, u, v = bounds
    check(0 <= x < u <= 448 and 0 <= y < v <= 448, "Face outside frame")
    return bounds


def contains(box, point):
    x, y, u, v = box
    return x <= point[0] < u and y <= point[1] < v


def build(rows, root=ROOT):
    groups = settings(rows)
    old = {k for k, _ in original.sample(groups)}
    old_ids = {i for k in old for i in groups[k].values()}
    rng = random.Random(850423)
    squares = [layout(groups, old, site, rng) for site in SITE]
    heads, first = assignments(squares)
    covers = masks(root)
    sample, sources = {}, {}
    widths = []
    for n, (site, view, gap) in enumerate(product(SITE, CAMERA, SPACE)):
        key = f"{n + 1:02}"
        candidates = squares[n // 9][n % 9]
        names = candidates.split("+")
        group = groups[site, view, gap, candidates]
        check(old_ids.isdisjoint(group.values()), "Repeated source setting")
        head = CHOICES[heads[n] ^ first[n]]
        ids = {
            head + letter: group[names[heads[n]], names[i ^ first[n]]]
            for i, letter in enumerate(CHOICES)
        }
        # Reuse the earlier checked six-image loader. Only the chosen two are ever presented.
        sources[key] = dict(
            ids={k: v for k, v in group.items() if k[0] != "-1"},
            refs={k: v for k, v in group.items() if k[0] == "-1"},
        )
        box = face_box([rows[i] for i in group.values()])
        eyes, lower = covers[key]
        for sid in ids.values():
            r = rows[sid]
            widths.append(448 * (r["face_x_max"] - r["face_x_min"]))
            for option in ("option1", "option2"):
                point = (r[option + "_x"] * 448, r[option + "_y"] * 448)
                check(not any(contains(b, point) for b in (box, eyes, lower)), "Target centre covered")
        sample[key] = dict(
            site=site,
            view=view,
            spacing=int(gap),
            first=CHOICES[first[n]],
            head=head,
            ids=ids,
            box=box,
            eyes=eyes,
            lower=lower,
            protected=PROTECTED.get(key, []),
        )
    check(len({i for s in sample.values() for i in s["ids"].values()}) == 36, "Repeated query")
    width = dict(min=round(min(widths), 3), median=round(median(widths), 3), max=round(max(widths), 3))
    return dict(settings=sample, face_width_px=width), sources


def reduce_detail(image, box, step, protected=()):
    """Use integer per-channel means, ties up, with no filtering across the boundary."""
    x, y, u, v = box
    check(step in (2, 4) and all(i % 4 == 0 for i in box), "Invalid block grid")
    check(0 <= x < u <= image.width and 0 <= y < v <= image.height, "Invalid region")
    crop = np.asarray(image.crop(box))
    tiles = crop.reshape((v - y) // step, step, (u - x) // step, step, 3)
    area = step * step
    means = (tiles.sum(axis=(1, 3), dtype=np.uint16) + area // 2) // area
    out = image.copy()
    out.paste(Image.fromarray(means.astype(np.uint8).repeat(step, 0).repeat(step, 1)), box)
    for rect in protected:
        a, b, c, d = rect
        check(
            x <= a < c <= u and y <= b < d <= v and all(i % 4 == 0 for i in rect),
            "Invalid protected tiles",
        )
        out.paste(image.crop(rect), rect)
    return out


def transform(image, session, mode):
    check(mode in MODES and image.mode == "RGB" and image.size == (448, 448), "Bad input")
    if mode == "native":
        return image.copy()
    if mode in ("half", "quarter"):
        return reduce_detail(image, session["box"], 2 if mode == "half" else 4, session["protected"])
    x, y, u, v = session[mode]
    for a, b, c, d in session["protected"]:
        check(u <= a or x >= c or v <= b or y >= d, "Mask over protected tiles")
    out = image.copy()
    out.paste((128, 128, 128), (x, y, u, v))
    return out


def sequence(codes):
    order = sorted(codes)
    random.Random(314870).shuffle(order)
    return order


def packets(source=SOURCE, work=None):
    questions = prompts()
    rows = catalogue(source)
    sample, sources = build(rows)
    pictures = selected_images(source, sources)
    records = {}
    for key, session in sample["settings"].items():
        names = rows[next(iter(session["ids"].values()))]["candidates"].split("+")
        if session["first"] == "B":
            names.reverse()
        options = dict(zip(CHOICES, names, strict=True))
        for case, sid in session["ids"].items():
            check(
                rows[sid]["head_target"] == options[case[0]] and rows[sid]["label"] == options[case[1]],
                "Wrong assignment",
            )
            for mode in MODES:
                png = encode(transform(pictures[sid], session, mode))
                prompt = questions[mode].format(**options)
                digest = sha(png)
                code = code_for(digest, prompt)
                check(code not in records, "Packet collision")
                records[code] = dict(
                    case=key + case, mode=mode, code=code, png=digest, text=sha(prompt.encode("ascii"))
                )
                if work is not None:
                    path = work / "images" / code
                    write(path / "read.txt", prompt.encode("ascii"))
                    write(path / "1.png", png)
    check(len(records) == len({r["png"] for r in records.values()}) == 180, "Duplicate picture")
    return sample, records


def prepare(source=SOURCE, work=WORK):
    sample, records = packets(source, work)
    dump(work / "sample.json", sample)
    dump(work / "records.json", records)
    dump(work / "order.json", sequence(records))
    print(len(records), "picture tasks", sha((work / "order.json").read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--work", type=Path, default=WORK)
    args = parser.parse_args()
    prepare(args.source, args.work)
