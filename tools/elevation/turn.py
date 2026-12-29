"""Rank changed-marker pairs and count directions picked without a switch."""

import argparse
import json
import math
from collections import Counter
from itertools import combinations, product

from tools.customer.trial import ROOT, check, load, write
from tools.elevation.design import POSES, design
from tools.elevation.packets import SOURCE_LOCK, WORK, angles
from tools.elevation.scales import FACTORS, LOCK, compare_original

OUTPUT = ROOT / "docs/elevation-turn.json"
CUTOFFS = (0, 2, 5)
MARKERS = ("h2", "h5")
GROUPS = ("changed", "same", "turnChanged", "turnSame")


def calls(first, second) -> str:
    """Each A/B decision ranks which provided frame points more steeply down."""
    if isinstance(first, str) or isinstance(second, str):
        return "X" * len(CUTOFFS)
    check(type(first) is float and type(second) is float, "Invalid predictions")
    check(math.isfinite(first) and math.isfinite(second), "Non-finite score")
    diff = first - second
    side = "A" if diff > 0 else "B" if diff < 0 else "U"
    return "".join(side if abs(diff) >= k else "U" for k in CUTOFFS)


def pair(group, poses, markers, a, b):
    geom = angles(a["measurement"], b["measurement"])
    same = markers[0] == markers[1]
    turned = poses[0] != poses[1]
    world = geom["target_elevation_delta_deg"]
    camera = geom["camera_elevation_delta_deg"]
    if not same:
        positive = markers[1] == "h5"
        check((world > 0 if positive else world < 0) and camera * world > 0, "Marker order changed")
    check(len(a["predictions"]) == len(b["predictions"]) == len(FACTORS), "Scale count")
    return {
        "group": group,
        "poses": "".join(p[0] for p in poses),
        "markers": "".join(m[-1] for m in markers),
        "case": GROUPS[2 * turned + same],
        "close": max(abs(world), abs(camera)) <= 1,
        "steady": geom["camera_shift_mm"] <= 1 and geom["camera_rotation_deg"] <= 1,
        "calls": [calls(x, y) for x, y in zip(a["predictions"], b["predictions"], strict=True)],
    }


def comparisons(data):
    plan = design()
    known = {r["group"] + "-" + r["pose"] for r in plan.values()}
    check(set(data) == known, "Missing or extra portrait")
    for row in plan.values():
        group, pose = row["group"], row["pose"]
        d = data[group + "-" + pose]
        yield pair(group, (pose, pose), MARKERS, d["h2"], d["h5"])
        if "control" in row:
            marker = row["control"]["marker"]
            yield pair(group, (pose, pose), (marker, marker), d["before"], d["after"])
    for group in sorted({r["group"] for r in plan.values()}):
        for a, b in combinations(POSES, 2):
            for x, y in product(MARKERS, repeat=2):
                yield pair(group, (a, b), (x, y), data[group + "-" + a][x], data[group + "-" + b][y])


def release_data(work=WORK):
    data = load(work / "scales.json")
    replay = compare_original(data, load(work / "local.json"))
    rows = list(comparisons(data))
    check(
        Counter(row["case"] for row in rows) == dict(zip(GROUPS, (150, 50, 300, 300), strict=True)),
        "Sample",
    )
    check(sum(r["close"] and r["case"] == "turnSame" for r in rows) == 242, "Control drift")
    return dict(
        schema="sightline-elevation-turn/1",
        source="Gaze4HRI, Sezer et al., CC BY 4.0, https://gazeforhri.github.io/",
        sha256=dict(protocol=LOCK, source=SOURCE_LOCK),
        originalScaleCheck=replay,
        scales=list(FACTORS),
        thresholds=list(CUTOFFS),
        legend=dict(
            group="Three poses for each of 50 participants. The grouping can be reproduced from the source. Pairs reuse frames.",
            poses="In input order. l left, m middle, r right.",
            markers="In input order. 2 is H2 and 5 is H5. H5 is the steeper instruction.",
            case="A turn indicates separate trials with different head instructions.",
            close="Absolute marker pitch change at most one degree in world and camera coordinates.",
            steady="Camera change at most 1 mm and one degree.",
            calls="One string per scale factor. Characters use thresholds in order. A first steeper, B second steeper, U withheld, X failed. Unchanged markers have no answer key.",
        ),
        rows=rows,
    )


def outcome(row, scale, cutoff):
    value = row["calls"][scale][cutoff]
    if value in "XU":
        return value
    a, b = row["markers"]
    if a == b:
        return "direction"
    return "right" if ("A" if a == "5" else "B") == value else "wrong"


def groups(rows):
    for name in GROUPS:
        cases = [r for r in rows if r["case"] == name]
        yield name, cases
        if not name.startswith("turn"):
            continue
        yield name + "_steady", [r for r in cases if r["steady"]]
        if name == "turnSame":
            yield name + "_close", [r for r in cases if r["close"]]
            yield name + "_steady_close", [r for r in cases if r["steady"] and r["close"]]
        for sides in ("lm", "mr", "lr"):
            yield name + "_" + sides, [r for r in cases if r["poses"] == sides]


def scores(rows, scale, cutoff):
    results = [outcome(r, scale, cutoff) for r in rows]
    transitions = Counter()
    if scale > 0:
        for r, after in zip(rows, results, strict=True):
            transitions[outcome(r, 0, cutoff) + "-" + after] += 1
    return {
        "pairs": len(rows),
        "people": len({r["group"] for r in rows}),
        "counts": dict(Counter(results)),
        "peopleWithDirection": len(
            {r["group"] for r, call in zip(rows, results, strict=True) if call == "direction"}
        ),
        "transitions": dict(transitions),
    }


def summary(rows):
    return {
        name: {
            f"{f}/{t}": scores(selected, i, j)
            for i, f in enumerate(FACTORS)
            for j, t in enumerate(CUTOFFS)
        }
        for name, selected in groups(rows)
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="Recount from private scores.")
    parser.add_argument("--publish", action="store_true", help="Write a new public ledger from scores.")
    args = parser.parse_args()
    data = release_data() if args.publish or args.replay else load(OUTPUT)
    if args.publish:
        write(OUTPUT, (json.dumps(data, separators=(",", ":")) + "\n").encode())
    check(data == load(OUTPUT), "Different paired controls")
    print(json.dumps(summary(data["rows"]), indent=2))


if __name__ == "__main__":
    main()
