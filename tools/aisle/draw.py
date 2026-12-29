"""Choose product crops and same-photo alignment controls without reading image pixels."""

from __future__ import annotations

import random
from collections import Counter

import numpy as np

from tools.packs.cases import need

SEED = 1009267
FAMILIES = {
    "Bakoma Twist · 400 g": (1022, 1023, 1063),
    "Hortex Vitaminka · 1 L": (1915, 1916, 2239),
    "Tymbark · 1 L": (2244, 2245, 2246),
    "Piątnica Skyr · 150 g": (2309, 3074, 3863),
}
SHORT = {
    1022: "Vanilla",
    1023: "Strawberry",
    1063: "Raspberry",
    1915: "Banana, carrot and apple",
    1916: "Peach, carrot and apple",
    2239: "Raspberry, carrot and apple",
    2244: "Apple",
    2245: "Orange",
    2246: "Blackcurrant",
    2309: "Plain",
    3074: "Blueberry",
    3863: "Strawberry",
}
LABELS = tuple(SHORT)


def all_picks(catalog, boxes):
    sizes = np.array([(r["width"], r["height"]) for r in catalog["images"]])
    need(all(r["id"] == i for i, r in enumerate(catalog["images"])), "Photo order changed")
    counts = np.bincount(boxes[:, 1], minlength=len(sizes))
    part = boxes[np.isin(boxes[:, 2], LABELS)]
    rng = random.Random(SEED)
    pools = {}
    for k in LABELS:
        c = part[part[:, 2] == k]
        x, y, w, h = c[:, 3:].T
        width, height = sizes[c[:, 1]].T
        eligible = c[
            (x >= w)
            & (x + 2 * w <= width)
            & (10 * y >= h)
            & (10 * y + 11 * h <= 10 * height)
            & (w >= 16)
            & (h >= 32)
            & (counts[c[:, 1]] >= 10)
        ]
        pools[k] = eligible.tolist()
        rng.shuffle(pools[k])
    chosen = []
    forbidden = set()
    for _ in range(6):
        for k in LABELS:
            while pools[k] and pools[k][-1][1] in forbidden:
                pools[k].pop()
            need(pools[k], "Insufficient eligible photos")
            row = pools[k].pop()
            forbidden.update(range(row[1] - 6, row[1] + 7))
            chosen.append(row)
    return chosen


def window(item, others):
    _, _, _, x, y, w, h = item
    # Use annotations at half height. Break an exact distance tie to the right.
    mid = 2 * y + h
    possible = [r for r in others if r[0] != item[0] and 2 * r[4] <= mid < 2 * (r[4] + r[6])]

    def distance(r):
        dx = 2 * r[3] + r[5] - (2 * x + w)
        return abs(dx), -dx, r[0]

    near = min(possible, key=distance) if possible else None
    sign = 1 if not near or distance(near)[1] <= 0 else -1
    delta = sign * ((w + 1) // 3)
    left = x + delta

    def overlap(r):
        _, _, _, a, b, c, d = r
        return max(0, min(a + c, left + w) - max(a, left)) * max(0, min(b + d, y + h) - max(b, y))

    at_centre = [r[2] for r in possible if 2 * r[3] <= 2 * left + w < 2 * (r[3] + r[5])]
    return dict(
        dx=delta, near=near[2] if near else None, overlap=overlap(near) if near else 0, covered=at_centre
    )


def sample(catalog, boxes):
    chosen = all_picks(catalog, boxes)
    actual = {r["id"]: r["name"] for r in catalog["categories"]}
    allowed = {r[1]: [] for r in chosen}
    for r in boxes[np.isin(boxes[:, 1], list(allowed))].tolist():
        allowed[r[1]].append(r)
    records = []
    for item in chosen:
        annotation, image, label, *box = item
        records.append(
            dict(annotation=annotation, image=image, label=label, box=box, name=actual[label])
        )
    anchors = {sku: [row for row in records[48:] if row["label"] == sku] for sku in LABELS}
    photographs = {sku: [i for i in range(48) if chosen[i][2] == sku] for sku in LABELS}
    cases = []
    rng = random.Random(SEED + 1)
    for family, ids in FAMILIES.items():
        for omit in ids:
            a, b = [i for i in ids if i != omit]
            if rng.randrange(2):
                a, b = b, a
            # For each fixed list, one correct A, one correct B, and two omitted.
            for target in (a, b, omit, omit):
                number = photographs[target].pop(0)
                data = records[number]
                options = [a, b]
                cases.append(
                    dict(
                        **data,
                        family=family,
                        options=options,
                        **window(chosen[number], allowed[data["image"]]),
                    )
                )
    random.Random(SEED + 2).shuffle(cases)
    need(
        len(cases) == 48 and Counter(r["label"] for r in cases) == Counter({k: 4 for k in LABELS}),
        "Unbalanced",
    )
    return dict(references={str(k): v for k, v in anchors.items()}, cases=cases)
