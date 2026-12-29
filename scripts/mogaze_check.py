"""Reconcile aggregate counts and replay the MoGaze shuffle without recordings or NumPy."""

import hashlib
import json
import math
from collections import Counter
from fractions import Fraction
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "e262918fd1adc7e41e11daf664f8e1143331089a58fb6b61e5fb0c5ce933c7d9"
TABLES = "b1bd49f66839fe39f29ee116f06be93742e8da60e971187e4881bd4647bee2fa"
RESULT = "053e2d2ad592896287df7a271223e9cc9256a5b296ace03b25b578272174efa6"
SOURCE = (
    "https://github.com/humans-to-robots-motion/mogaze/tree/31f390670021b6520d8ada830ec6f5e81c008fd3"
)
METHODS = ("gaze", "forward", "nearest")
UNCLEAR = ("overlap", "insufficient", "no_votes", "tie", "no_majority")
FRAME_KEYS = {
    "invalid_depth",
    "low_confidence",
    "usable",
    "gaze_outside",
    "gaze_ambiguous",
    "forward_outside",
    "forward_ambiguous",
    "nearest_tied",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path, digest):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == digest, f"Changed {path.name}")
    return raw


def assignments(margins):
    """Count matches under all n! assignments of distinct movement slots, including repeats."""
    moves = [i for i, (m, _) in enumerate(margins) for _ in range(m)]
    calls = [i for i, (_, c) in enumerate(margins) for _ in range(c)]
    n = len(moves)
    require(1 <= n <= 10 and len(calls) <= n, "Impossible instruction")
    # Calls for absent objects and abstentions are both guaranteed misses.
    calls.extend([-1] * (n - len(calls)))

    @cache
    def count(mask):
        i = mask.bit_count()
        if i == n:
            return (1,)
        out = [0] * (n - i + 1)
        for j, obj in enumerate(moves):
            bit = 1 << j
            if not mask & bit:
                hit = int(calls[i] == obj)
                for k, ways in enumerate(count(mask | bit)):
                    out[k + hit] += ways
        return tuple(out)

    return count(0)


def shuffle(histogram):
    """Reconstruct the exact discrete distribution from anonymous instruction margins."""
    dist = [1]
    expected = Fraction()
    for margins, groups in sorted(histogram.items()):
        n = sum(m for m, _ in margins)
        weights = assignments(margins)
        require(sum(weights) == math.factorial(n), "Missing permutations")
        expected += Fraction(groups * sum(m * c for m, c in margins), n)
        for _ in range(groups):
            out = [0] * (len(dist) + n)
            for shift, weight in enumerate(weights):
                if weight:
                    for i, value in enumerate(dist):
                        out[i + shift] += value * weight
            dist = out
    total = sum(dist)
    require(sum(i * v for i, v in enumerate(dist)) == expected * total, "Shuffle mean")

    def quantile(k):
        mass = 0
        for i, ways in enumerate(dist):
            mass += ways
            if 40 * mass >= k * total:
                return i

    return {"expected": round(float(expected), 6), "central_95": [quantile(1), quantile(39)]}


def expected_matches(row):
    return sum(Fraction(value, size) for size, value in enumerate(row["products"]) if size)


def counts(values):
    return all(type(v) is int and v >= 0 for v in values)


def check_row(row, events):
    sizes, products = row["instructions"], row["products"]
    require(
        row["events"] == events
        and len(sizes) == len(products) == 11
        and counts([*sizes, *products, row["repeated"]])
        and sum(n * count for n, count in enumerate(sizes)) == events
        and all(value <= n * n * sizes[n] for n, value in enumerate(products))
        and row["repeated"] <= sum(sizes[2:])
        and row["expected"] == round(float(expected_matches(row)), 6),
        "Instruction accounting",
    )
    gaze = row["gaze"]
    for method in METHODS:
        a = row[method]
        require(
            set(a) == {"called", "matches", "matches_on_gaze_calls", *UNCLEAR}
            and counts(a.values())
            and a["overlap"] == gaze["overlap"]
            and a["called"] + sum(a[k] for k in UNCLEAR) == events
            and a["matches_on_gaze_calls"] <= min(a["matches"], gaze["called"])
            and a["matches"] <= a["called"]
            and a["matches"] - a["matches_on_gaze_calls"] <= events - gaze["called"],
            "Motion accounting",
        )
    require(
        gaze["matches"] == gaze["matches_on_gaze_calls"]
        and gaze["insufficient"] == row["forward"]["insufficient"]
        and row["nearest"]["insufficient"] == 0,
        "Inconsistent controls",
    )
    f = row["frames"]
    slots = 60 * (events - gaze["overlap"])
    require(
        set(f) == FRAME_KEYS
        and counts(f.values())
        and f["usable"] + f["low_confidence"] + f["invalid_depth"] == slots
        and f["nearest_tied"] <= slots
        and all(f[k + "_outside"] + f[k + "_ambiguous"] <= f["usable"] for k in ("gaze", "forward")),
        "Frame accounting",
    )


def check(data):
    people, total = data["participants"], data["total"]
    sizes = {"p1": 173, "p2": 216, "p4": 254, "p5": 210, "p6": 261, "p7": 321}
    require(
        data["schema"] == "sightline-mogaze/1"
        and data["protocol"] == PROTOCOL
        and data["tables"] == TABLES
        and data["source"] == SOURCE
        and data["missing_gaze_events"] == 192
        and people.keys() == sizes.keys(),
        "Different study",
    )
    for name, n in sizes.items():
        check_row(people[name], n)
    check_row(total, sum(sizes.values()))
    require(
        sum(total["instructions"]) == 390
        and total["instructions"][0:2] == [3, 30]
        and total["gaze"]["overlap"] == 28
        and sum(p["repeated"] for p in people.values()) == total["repeated"],
        "Recording counts",
    )
    for key in ("instructions", "products", "frames", *METHODS):
        fields = range(11) if isinstance(total[key], list) else total[key]
        require(
            all(sum(p[key][k] for p in people.values()) == total[key][k] for k in fields),
            "Participant totals",
        )

    hist = Counter()
    blocks, products, repeats = [0] * 11, [0] * 11, 0
    for count, entries in data["margins"]:
        require(
            counts([count])
            and count > 0
            and entries
            and list(entries) == sorted(entries)
            and all(counts([m, c]) and m > 0 for m, c in entries),
            "Invalid margins",
        )
        n = sum(m for m, _ in entries)
        require(n <= 10 and sum(c for _, c in entries) <= n, "Instruction size")
        blocks[n] += count
        products[n] += count * sum(m * c for m, c in entries)
        repeats += count * int(len(entries) < n)
        hist[tuple(map(tuple, entries))] += count
    require(
        blocks[1:] == total["instructions"][1:]
        and products == total["products"]
        and repeats == total["repeated"]
        and shuffle(hist) == data["shuffle"],
        "Shuffle reconstruction",
    )


def verify(root=ROOT):
    read(root / "docs/mogaze-protocol.md", PROTOCOL)
    data = json.loads(read(root / "docs/mogaze.json", RESULT))
    check(data)
    total, people = data["total"], list(data["participants"].values())

    def difference(row):
        return 100 * (row["gaze"]["matches"] - expected_matches(row)) / row["events"]

    return {
        "events": total["events"],
        "gaze_calls": total["gaze"]["called"],
        "matches": {k: total[k]["matches"] for k in METHODS},
        "shuffle": data["shuffle"],
        "difference_pp": round(float(difference(total)), 2),
        "participant_mean_pp": round(float(sum(map(difference, people)) / len(people)), 2),
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
