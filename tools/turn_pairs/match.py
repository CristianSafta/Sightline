"""Replay the 16 delay and movement matches from the private numeric recordings."""

import math
import statistics
from functools import cache
from itertools import product

import numpy as np

from tools.customer.trial import check, load
from tools.elevation.packets import WORK, angles
from tools.turn_pairs.design import EDGES, GROUPS, MATCHED, PAIRS, POSES


def camera_pitch(sample):
    forward = np.array(sample["head_rotation"])[:, 0]
    x, y, z = np.array(sample["camera_rotation"]).T @ forward
    return math.degrees(math.atan2(-z, math.hypot(x, y)))


def timing(data):
    """Always earlier instruction first. Positive pitch points down."""
    blocks = {}
    for g, pair in product(GROUPS, PAIRS):
        p, q = pair
        block = {}
        for markers in EDGES:
            a = data[g + "-" + POSES[p]]["h" + markers[0]]["measurement"]
            b = data[g + "-" + POSES[q]]["h" + markers[1]]["measurement"]
            v = angles(a, b)
            check(v["elapsed_ms"] > 0, "Non-chronological head pair")
            changed = markers[0] != markers[1]
            sign = 1 if markers == "25" else -1
            world = v["target_elevation_delta_deg"]
            camera = v["camera_elevation_delta_deg"]
            if changed:
                check(min(sign * world, sign * camera) > 7, "Unexpected marker geometry")
            block[markers] = dict(
                gap=v["elapsed_ms"] / 1000,
                rotation=v["head_rotation_deg"],
                pitch=v["head_elevation_delta_deg"],
                cameraPitch=camera_pitch(b) - camera_pitch(a),
                relative=v["target_in_head_elevation_delta_deg"],
                world=world,
                camera=camera,
                close=max(abs(world), abs(camera)) <= 1,
                steady=v["camera_shift_mm"] <= 1 and v["camera_rotation_deg"] <= 1,
            )
        check(
            abs(sum(block[k]["gap"] * (1 if k in ("25", "52") else -1) for k in EDGES)) < 1e-8,
            "Delay sums",
        )
        blocks[g, pair] = block
    return blocks


def candidates(blocks):
    # Keep the cheapest directed assignment for an unordered pair of people.
    options = {}
    for a, b, p in product(GROUPS, GROUPS, PAIRS):
        if a == b:
            continue
        x, y = blocks[a, p]["25"], blocks[b, p]["52"]
        gap = abs(x["gap"] - y["gap"])
        # Reverse the second pitch to H5 minus H2 before differencing.
        if gap > 5 or abs(x["rotation"] - y["rotation"]) > 5 or abs(x["pitch"] + y["pitch"]) > 2:
            continue
        key = tuple(sorted((a, b)))
        item = (round(gap * 1e6), (p, a, b))
        options[key] = min(item, options.get(key, item))
    return options


def optimal(options):
    """Exact matching for this small sparse graph, no third-party solver.

    Given remaining edges, a person is either free or matched once. Branch on
    the person with the most eligible neighbors. Memoize by remaining edges.
    Sort by negative cardinality, delay cost, then lexicographic assignments.
    """

    @cache
    def solve(edges):
        if not edges:
            return 0, 0, ()
        incidence = {}
        for edge in edges:
            for g in edge:
                incidence.setdefault(g, set()).add(edge)
        pivot = max(sorted(incidence), key=lambda g: len(incidence[g]))
        available = edges - incidence[pivot]
        best = solve(available)
        for a, b in sorted(incidence[pivot]):
            other = a if pivot == b else b
            cost, label = options[a, b]
            n, total, pairs = solve(available - incidence[other])
            best = min(best, (n - 1, total + cost, tuple(sorted((*pairs, label)))))
        return best

    answer = solve(frozenset(options))[2]
    solve.cache_clear()
    return answer


def limits(seq):
    items = list(seq)
    return [round(f(items), 6) for f in (min, statistics.median, max)]


def flags(block):
    def direction(v):
        return "A" if v < 0 else "B" if v > 0 else "U"

    earlier = block["52"]
    return dict(
        head="".join(direction(block[t]["pitch"]) for t in EDGES),
        cameraHead="".join(direction(block[t]["cameraPitch"]) for t in EDGES),
        earlierBothOverOne=min(earlier["pitch"], earlier["cameraPitch"]) > 1,
        headRelativeFlip=earlier["relative"] > 0,
        longer=block["25"]["gap"] > earlier["gap"],
        close=[block[t]["close"] for t in EDGES],
        steady=[block[t]["steady"] for t in EDGES],
    )


def summary(blocks):
    options = candidates(blocks)
    check(optimal(options) == MATCHED and len(options) == 41, "Different time matches")
    selected = [(blocks[a, p]["25"], blocks[b, p]["52"]) for p, a, b in MATCHED]
    check(all(b["25"]["relative"] > 0 for b in blocks.values()), "Extra relative reversal")
    return dict(
        gapEarlier=limits(b["52"]["gap"] for b in blocks.values()),
        gapLater=limits(b["25"]["gap"] for b in blocks.values()),
        delayDifference=limits(b["25"]["gap"] - b["52"]["gap"] for b in blocks.values()),
        worldChange=limits(abs(b[t]["world"]) for b in blocks.values() for t in ("25", "52")),
        cameraChange=limits(abs(b[t]["camera"]) for b in blocks.values() for t in ("25", "52")),
        absoluteDelayResidual=limits(abs(x["gap"] - y["gap"]) for x, y in selected),
        absolutePitchResidual=limits(abs(x["pitch"] + y["pitch"]) for x, y in selected),
        absoluteRotationResidual=limits(abs(x["rotation"] - y["rotation"]) for x, y in selected),
        signedPitchResidual=round(statistics.mean(x["pitch"] + y["pitch"] for x, y in selected), 6),
        steadyLaterMinusEarlier=sum(x["steady"] - y["steady"] for x, y in selected),
    )


if __name__ == "__main__":
    print(summary(timing(load(WORK / "scales.json"))))
