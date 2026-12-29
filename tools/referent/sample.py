"""Map the authors' two tables by ID and construct the balanced 18-setting sample."""

from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from hashlib import file_digest
from itertools import permutations, product
from math import ceil, floor, hypot
from pathlib import Path
from statistics import median

from tools.customer.trial import ROOT, check, dump, sha

LOCK = "be38ba96cd3acdf4bff318904f6c084be21048c22c41e42507c40a5b61828c82"
SOURCE = ROOT / ".local/referent14"
WORK = ROOT / ".local/table"
PARQUET = "train-00000-of-00001.parquet"
TABLE = "stimuli_1766691418.csv"
SOURCES = {
    PARQUET: "f21c1b3e40f8008adf47df5d58c18bf6a2420f5743083dc385edc13360a07ce0",
    TABLE: "91798fae8c11a0ac90e9d7ddbd9fa730b6096a217d2f53ca9cb9947199ce790d",
}
SITE = ("SiteB", "SiteH")
CAMERA = ("front", "left", "right")
SPACE = ("1", "2", "3")
CHOICES = ("A", "B")
MODES = ("photo", "close", "examples")
KEYS = ("site", "angle", "proximity", "candidates")
POINTS = ("option1_x", "option1_y", "option2_x", "option2_y")
FACE = ("face_x_min", "face_y_min", "face_x_max", "face_y_max")


def prompts(root=ROOT):
    plan = (root / "docs/referent-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    check(sha(plan) == LOCK, "Changed photographic protocol")
    lines = [s[2:] + "\n" for s in plan.decode().splitlines() if s.startswith("> ")]
    return dict(zip(MODES, lines, strict=True))


def verify(source):
    for name, key in SOURCES.items():
        with (source / name).open("rb") as stream:
            check(file_digest(stream, "sha256").hexdigest() == key, "Source mismatch: " + name)


def catalogue(source=SOURCE):
    import pyarrow.parquet as pq

    verify(source)
    with (source / TABLE).open(encoding="utf-8-sig", newline="") as stream:
        index = {int(r["Stimulus_ID"]): r for r in csv.DictReader(stream)}
    fields = [*KEYS, *POINTS, *FACE, "stimulus_id", "label", "list_id", "head_target", "n_candidates"]
    rows = pq.read_table(source / PARQUET, columns=fields, use_threads=False).to_pylist()
    check(
        len(index) == len(rows) == len({r["stimulus_id"] for r in rows}) == 2273,
        "Unexpected source size",
    )
    selected = {}
    for r in rows:
        if r["site"] not in SITE or r["list_id"] == -1 or r["n_candidates"] != 2:
            continue
        sid = r["stimulus_id"]
        raw = index[sid]
        check(
            raw["label"] == r["label"]
            and raw["Site"] == r["site"]
            and raw["Angle"] == r["angle"]
            and raw["Candidates"] == r["candidates"]
            and raw["HeadTarget"] == r["head_target"]
            and int(raw["n_candidates"]) == 2
            and int(raw["list_id"]) == r["list_id"],
            "Join mismatch",
        )
        check(int(raw["Proximity"]) + int(r["proximity"]) == 4, "Spacing must reverse for these IDs")
        check(all(float(raw[k]) == r[k] for k in POINTS), "Object position mismatch")
        check(r["option1_x"] > r["option2_x"], "Object order")
        check(
            r["label"] in r["candidates"].split("+")
            and r["head_target"] in ["-1", *r["candidates"].split("+")],
            "Bad target",
        )
        selected[sid] = r
    check(len(selected) == 318, "Missing binary photos")
    return selected


def distance(r):
    return hypot(r["option1_x"] - r["option2_x"], r["option1_y"] - r["option2_y"])


def settings(rows):
    groups = defaultdict(dict)
    for sid, r in rows.items():
        group = groups[tuple(r[k] for k in KEYS)]
        label = (r["head_target"], r["label"])
        check(label not in group, "Repeated condition")
        group[label] = sid
    return groups


def squares(groups, site, names):
    choices = set()
    for x, y in product(permutations(range(3)), repeat=2):
        sq = tuple((x[i] + y[j]) % 3 for i in range(3) for j in range(3))
        valid = all(
            len(groups.get((site, cam, gap, names[sq[3 * i + j]]), {})) == 6
            for i, cam in enumerate(CAMERA)
            for j, gap in enumerate(SPACE)
        )
        if valid:
            choices.add(sq)
    return sorted(choices)


def sample(groups):
    rng = random.Random(914207)
    for s, site in enumerate(SITE):
        names = sorted({k[3] for k in groups if k[0] == site})
        check(len(names) == 3, "Candidate sets")
        valid = squares(groups, site, names)
        check(len(valid) == 4, "Expected four balanced selections at each site")
        square = rng.choice(valid)
        for i, cam in enumerate(CAMERA):
            for j, gap in enumerate(SPACE):
                objects = names[square[3 * i + j]]
                sequence = objects.split("+")
                if (s + i + j) % 2:
                    sequence.reverse()
                yield (site, cam, gap, objects), dict(zip(CHOICES, sequence, strict=True))


def window(rows):
    left, top, right, bottom = (
        (min if i < 2 else max)(448 * r[key] for r in rows) for i, key in enumerate(FACE)
    )
    size = max(ceil(right) - floor(left), ceil(bottom) - floor(top)) + 16
    check(0 < size <= 448, "Invalid face size")
    x = int(max(0, min(448 - size, floor((left + right - size) / 2))))
    y = int(max(0, min(448 - size, floor((top + bottom - size) / 2))))
    check(x <= left < right <= x + size and y <= top < bottom <= y + size, "Face outside crop")
    return [x, y, x + size, y + size]


def build(rows):
    groups = settings(rows)
    check(len(groups) == 54 and sum(len(v) == 6 for v in groups.values()) == 50, "Setting count")
    pairs = []
    for (_, _, _, candidates), photos in sorted(groups.items()):
        for one, two in permutations(candidates.split("+")):
            if (one, one) in photos and (one, two) in photos:
                pairs.append([photos[one, one], photos[one, two]])
    check(len(pairs) == 103, "Eye pairs")
    sessions = {}
    selected = []
    for idx, (identity, options) in enumerate(sample(groups), 1):
        group = groups[identity]
        objects = identity[-1].split("+")
        refs = {k: group["-1", options[k]] for k in CHOICES}
        ids = {h + y: group[options[h], options[y]] for h, y in product(CHOICES, repeat=2)}
        queries = [rows[k] for k in group.values()]
        for h in CHOICES:
            selected.append([ids[h + h], ids[h + ("B" if h == "A" else "A")]])
        sessions[str(idx).zfill(2)] = dict(
            site=identity[0],
            view=identity[1],
            spacing=int(identity[2]),
            first="A" if options["A"] == objects[0] else "B",
            ids=ids,
            refs=refs,
            box=window(queries),
            separation=round(median(distance(r) for r in queries), 7),
        )
    check(len(selected) == 36 and all(pair in pairs for pair in selected), "Mismatched selection")
    check(len(set(i for pair in selected for i in pair)) == 72, "Duplicate queries")
    spacing = [
        round(median(distance(r) for r in rows.values() if r["proximity"] == g), 7) for g in SPACE
    ]
    check(spacing[0] > spacing[1] > spacing[2], "Spacing order")
    return dict(settings=sessions, median_separations=spacing), dict(selected=selected, all_pairs=pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    prompts()
    sample_rows, pair_info = build(catalogue(args.source))
    dump(WORK / "sample.json", sample_rows)
    dump(WORK / "pairs.json", pair_info)
    print(len(sample_rows["settings"]), "settings", sample_rows["median_separations"])
