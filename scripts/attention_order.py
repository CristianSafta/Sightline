"""How much information about ordered targets survives a trip through an aggregate?

These are adjacent retained samples. The clocks, people and photographs stay private.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ART = "docs/attention-order.json"
NAMES = ("A1", "A2", "A3", "B1", "B2", "B3", "off", "unknown", None)
ENC = "123456x?-"
METHODS = ("astra", "local")
CELLS = set(ENC[:6])
GAPS = {"changed": "!", "consistent": "=", "missing": "?"}
MAX = 16
SEED = 262026


def require(value, note):
    if not value:
        raise ValueError(note)


def compact(labels):
    return "".join(ENC[NAMES.index(k)] for k in labels)


def between(cell, labels):
    if cell not in CELLS:
        return "."
    if any(c not in (cell, "-") for c in labels):
        return GAPS["changed"]
    return GAPS["missing" if "-" in labels else "consistent"]


def from_cache():
    from scripts import cross_store as source
    from scripts.detector_transfer import CONDITION, RESULTS
    from scripts.retail_sequences import targets
    from sightline.geometry import zone_at

    groups = source.ordered()
    reference = targets()
    frozen = json.loads(source.PICKS.read_bytes())
    local = source.read_runs(groups, RESULTS, CONDITION)
    size, checked = source.observations(groups, frozen, local, reference)
    require(size == 672 and len(checked) == 579, "Different test sample")
    actual = {(r["view"], r["ordinal"]): (r["target"], r["astra"], r["tracked"]) for r in checked}
    rows = []
    owners = []
    for ids, readings in zip(source.panels(groups), frozen["blocks"], strict=True):
        for sid, astra in zip(ids, readings, strict=True):
            person, frames = groups[sid]
            grid = source.layout(sid, frames[0].head)
            expected = [zone_at(grid, *reference[f.key]) if f.key in reference else None for f in frames]
            indices = source.positions(len(frames))
            known = [expected[i] for i in indices]
            guesses = [v[1] for v in local[sid]]
            for i, point in enumerate(zip(known, astra, guesses, strict=True)):
                require((point if point[0] else None) == actual.get((sid, i)), "Misaligned answer")
            labels = compact(known)
            intervals = "".join(
                between(labels[j], compact(expected[a + 1 : b])) if labels[j] == labels[j + 1] else "."
                for j, (a, b) in enumerate(pairwise(indices))
            )
            rows.append(
                dict(target=labels, astra=compact(astra), local=compact(guesses), between=intervals)
            )
            owners.append(person)
    return rows, owners


def on_shelf(s):
    return all(v in CELLS for v in s)


def group(s, level):
    if level == "cell":
        return s
    return s.translate(str.maketrans("123456", "AAABBB"))


def changed(s):
    return s[0] != s[1]


def revisit(s):
    return s[0] == s[2] and s[0] != s[1]


def exchangeable(answers, guess, truth):
    """Probability of this exact ordered pair from shuffling just shelf readings."""
    if not on_shelf(guess):
        return Fraction()
    n = sum(v in CELLS for v in answers)
    first, second = truth
    return Fraction(answers.count(first) * (answers.count(second) - int(first == second)), n * (n - 1))


def moments(row, size):
    for i in range(MAX + 1 - size):
        yield {k: row[k][i : i + size] for k in ("target", *METHODS)}


def count(rows, level="cell", n=2):
    is_event = changed if n == 2 else revisit
    total = Counter()
    tally = {m: Counter() for m in METHODS}
    expected = {m: Fraction() for m in METHODS}
    for row in rows:
        for part in moments(row, n):
            target = group(part["target"], level)
            valid = "-" not in target
            eligible = on_shelf(part["target"])
            truth = eligible and is_event(target)
            total["candidates"] += 1
            total["labelled"] += valid
            total["on"] += eligible
            total["event"] += truth
            shared = eligible and all(on_shelf(part[m]) for m in METHODS)
            total["shared"] += shared
            total["shared_event"] += shared and truth
            for m, c in tally.items():
                guess = group(part[m], level)
                known = on_shelf(part[m])
                correct = eligible and guess == target
                call = known and is_event(guess)
                c["supplied"] += eligible and known
                c["exact"] += correct
                c["shared_exact"] += correct and shared
                c["shared_event_exact"] += correct and shared and truth
                c["event_exact"] += correct and truth
                c["same_exact"] += correct and not truth
                c["type_match"] += eligible and known and call == truth
                c["calls"] += call
                c["missing"] += call and not valid
                c["off"] += call and valid and not eligible
                c["extra"] += call and eligible and not truth
                c["hit"] += call and truth
                c["withheld"] += eligible and "?" in guess
                c["elsewhere"] += eligible and not known and "?" not in guess
                if n == 2 and level == "cell" and truth:
                    expected[m] += exchangeable(row[m], part[m], target)
    for m, c in tally.items():
        require(c["calls"] == c["hit"] + c["extra"] + c["missing"] + c["off"], "Dropped claim")
        require(c["exact"] == c["event_exact"] + c["same_exact"], "Dropped exact target")
        require(c["supplied"] + c["withheld"] + c["elsewhere"] == total["on"], "Dropped shelf pair")
        if n == 2 and level == "cell":
            c["shuffle_mean"] = round(float(expected[m]), 6)
    return dict(**total, **tally)


def summaries(rows):
    links = Counter(k for s in rows for k in s["between"] if k != ".")
    return dict(
        cell=count(rows),
        row=count(rows, "row"),
        triples=count(rows, n=3),
        repeated={name: links[code] for name, code in GAPS.items()},
    )


def bootstrap(rows, owners):
    people = defaultdict(list)
    for owner, s in zip(owners, rows, strict=True):
        people[owner].append(s)
    require(len(people) == 11, "Participant coverage")
    draws = np.random.default_rng(SEED).integers(0, len(people), size=(20000, len(people)))
    intervals = {}
    for level in ("row", "cell"):
        groups = [count(people[p], level) for p in sorted(people)]
        measures = {}
        for den, num in (
            ("on", "exact"),
            ("shared", "shared_exact"),
            ("event", "event_exact"),
            ("shared_event", "shared_event_exact"),
        ):
            table = np.asarray([[g[den], g["astra"][num] - g["local"][num]] for g in groups])
            d, m = table[draws].sum(axis=1).T
            quantiles = np.quantile(m[d > 0] / d[d > 0], [0.025, 0.975])
            measures[num] = {
                "limits": [round(float(x), 6) for x in quantiles],
                "draws": int((d > 0).sum()),
                "contributors": int((table[:, 0] > 0).sum()),
            }
        intervals[level] = measures
    return intervals


def verify(root=ROOT):
    data = (root / ART).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(data).hexdigest() == PIN, "Different attention sequence log")
    record = json.loads(data)
    readings = json.loads((root / "docs/sequence-choices.json").read_bytes())
    rows = record["runs"]
    frozen = [compact(session) for block in readings["blocks"] for session in block]
    require(len(rows) == 42 and [s["astra"] for s in rows] == frozen, "Different Astra readings")
    for s in rows:
        require(set(s) == {"target", "astra", "local", "between"}, "Unexpected fields")
        for k in ("target", *METHODS):
            require(
                len(s[k]) == MAX and set(s[k]) <= set(ENC.replace("?" if k == "target" else "-", "")),
                "Different sample schema",
            )
        for mark, (a, b) in zip(s["between"], pairwise(s["target"]), strict=True):
            require(
                mark in (tuple(GAPS.values()) if a in CELLS and a == b else (".",)), "Interval mismatch"
            )
    require(record["summary"] == summaries(rows), "Unreconciled sequence counts")
    require(sum(r["target"].count("-") for r in rows) == 93, "Missing reference count changed")
    for m, total in zip(METHODS, (320, 173), strict=True):
        require(
            sum(a == b for s in rows for a, b in zip(s["target"], s[m], strict=True)) == total,
            "Does not match earlier point test",
        )
    return record


def rebuild():
    rows, owners = from_cache()
    return {"runs": rows, "summary": summaries(rows), "intervals": bootstrap(rows, owners)}


PIN = "107a558500665de7a3bda064eed3fb5dd112ac93d4820b1abd0fa051890c347f"

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-cache", action="store_true")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.write:
        snapshot = (json.dumps(rebuild(), indent=2) + "\n").encode()
        output = ROOT / ART
        if output.exists():
            require(output.read_bytes().replace(b"\r\n", b"\n") == snapshot, "Different output")
        else:
            with output.open("xb") as f:
                f.write(snapshot)
        print(hashlib.sha256(snapshot).hexdigest())
    else:
        result = verify()
        if args.from_cache:
            require(result == rebuild(), "Source data does not reproduce this comparison")
        print(result["summary"])
