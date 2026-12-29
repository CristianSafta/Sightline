"""Replay a timing aid on the same four MERL edits, without decoding images.

Requires the publisher annotations for reproduction. Only summary counts and
the predeclared simulation choices leave memory.
"""

import argparse
import json
import subprocess
from collections import Counter, defaultdict
from itertools import product

import numpy as np

from tools.merl.prepare import DOCS, LABELS, ROOT, require, save, sha
from tools.merl.windows import EDITS, MEASURES, Action, coverage, edits, phases

PROTOCOL = "5ec5c4a44fc738559b5885bd8a9e098693524148394c880cff2b3d50e556afff"
PICKER = "dd74eca975b394b97dbea2edd2b23e447191bbdd3c746a0c5e811f77de44f1bf"
ERRORS = (-9, -6, 0, 6, 9)
METHODS = ("two", "one", "pause", "middle", "even")
SEED = 26122751
DRAWS = 20000
OUT = DOCS / "hand-timing.json"


def sources(root=ROOT):
    stamps = {
        k: sha((root / k).read_bytes().replace(b"\r\n", b"\n"))
        for k in ("docs/hand-timing-protocol.md", "ui/handPictures.ts", "tools/merl/hand_timing.mjs")
    }
    require(stamps["docs/hand-timing-protocol.md"] == PROTOCOL, "Timing plan changed")
    require(stamps["ui/handPictures.ts"] == PICKER, "Browser selector changed")
    return stamps


def nearest(grid, twice, lo, hi):
    """Nearest source frame to a half-step time, earlier on ties."""
    require(0 <= lo <= hi < len(grid), "Invalid interval")
    return min(range(lo, hi + 1), key=lambda i: (abs(2 * grid[i] - twice), i))


def snap(grid, begin, end):
    # All targets expressed in half-frame units.
    require(5 <= len(grid) <= 241 and grid == sorted(set(grid)), "Invalid samples")
    a = nearest(grid, begin, 2, len(grid) - 3)
    b = nearest(grid, end, a, len(grid) - 3)
    return (a, b)


def expected(grid, marks):
    """The reference uses only integer source frames. 0.4 s = 12 frames."""
    a, b = marks
    before = nearest(grid, 2 * (grid[a] - 12), 1, a - 1)
    after = nearest(grid, 2 * (grid[b] + 12), b + 1, len(grid) - 2)
    middle = nearest(grid, grid[a] + grid[b], a, b)
    return [0, before, middle, after, len(grid) - 1]


def cues(grid, arrive, leave):
    marks = {}
    for i, j in product(ERRORS, repeat=2):
        marks[i, j] = snap(grid, 2 * (arrive + i), 2 * (leave + j))
    for i in ERRORS:
        center = arrive + leave + 2 * i
        marks[i] = snap(grid, center, center)
    middle = grid[0] + grid[-1]
    marks["middle"] = snap(grid, middle, middle)
    return marks


def replay(packets):
    raw = json.dumps(packets, separators=(",", ":"))
    response = subprocess.run(
        ["node", "tools/merl/hand_timing.mjs"],
        input=raw,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=90,
    )
    return json.loads(response.stdout)


def records():
    from tools.merl.after import annotated

    counts = Counter()
    items = []
    for person, session, annotations in annotated():
        events = sorted(Action(a, b, k) for k, g in enumerate(annotations, 1) for a, b in g.tolist())
        require(
            len(events) == len(set(events)) and all(1 <= e.start <= e.end for e in events), "Annotation"
        )
        # The prior film audit established zero edge clamps on these edits.
        limit = max(t.end for t in events) + 76
        for window in edits(limit, events, counts):
            target = window["target"]
            grid = window["frames"]
            require(not window["clipped"], "Unexpected clipped edit")
            marks = cues(grid, target.reach.end, target.withdraw.start)
            items.append(
                dict(
                    person=person,
                    session=session,
                    slots=phases(events, target, grid),
                    marks=marks,
                    **window,
                )
            )
    return items, counts


def score(r, picks):
    grid = r["frames"]
    require(len(picks) == len(r["marks"]), "Missing timing perturbation")
    scores = {}
    for (key, marks), selected in zip(r["marks"].items(), picks, strict=True):
        require(
            selected == expected(grid, marks) and all(type(i) is int for i in selected),
            "Picker disagrees with integer reference",
        )
        scores[key] = coverage([r["slots"][i] for i in selected])
    even = [((len(grid) - 1) * k + 2) // 4 for k in range(5)]
    even_score = coverage([r["slots"][i] for i in even])
    require(all(v["prior"] == even_score["prior"] for v in scores.values()), "Changed first frame")
    main = dict(
        two=scores[0, 0],
        one=scores[0],
        pause=scores[0, 0] if r["inside"] else scores[0],
        middle=scores["middle"],
        even=even_score,
    )
    return dict(scores=main, grid={k: s["both"] for k, s in scores.items()})


def comparison(rows, method, people, draws, denom):
    paired = Counter()
    difference = Counter()
    for r in rows:
        a, b = (r["scores"][k]["both"] for k in (method, "even"))
        paired["both" if a and b else "method" if a else "even" if b else "neither"] += 1
        difference[r["person"]] += int(a) - int(b)
    delta = np.array([difference[p] for p in people])
    gains = 100 * delta[draws].sum(1) / denom
    return dict(
        cases={k: paired[k] for k in ("both", "method", "even", "neither")},
        pp=round(100 * int(delta.sum()) / len(rows), 4),
        ci_pp=np.percentile(gains, [2.5, 97.5], method="linear").round(4).tolist(),
    )


def summary(rows):
    return dict(
        n=len(rows),
        inside=sum(r["inside"] for r in rows),
        following=sum(r["following"] for r in rows),
        **{k: {m: sum(r["scores"][k][m] for r in rows) for m in MEASURES} for k in METHODS},
    )


def robust(rows):
    def total(keys):
        return sum(all(r["grid"][k] for k in keys) for r in rows)

    outer = list(product(ERRORS, repeat=2))
    inner = list(product(ERRORS[1:-1], repeat=2))
    return dict(
        one=[total([i]) for i in ERRORS],
        two=[[total([(i, j)]) for j in ERRORS] for i in ERRORS],
        all200=total(inner),
        all300=total(outer),
        single200=total(ERRORS[1:-1]),
        single300=total(ERRORS),
    )


def aggregate(rows, counts, hashes):
    base = json.loads((DOCS / "visit-windows.json").read_bytes())
    require(
        base["labels"] == LABELS and counts == base["selection"] and base["pooled"]["clipped"] == 0,
        "Original selection differs",
    )
    by_edit = {k: summary([r for r in rows if r["edit"] == k]) for k in EDITS}
    for k, v in by_edit.items():
        require(v["even"] == base["edits"][k]["even"], "Different original clock")
    pooled = summary(rows)
    require(pooled["even"] == base["pooled"]["even"], "Different control")
    people = sorted({r["person"] for r in rows})
    recordings = {(r["person"], r["session"]) for r in rows}
    require(len(people) == 15 and len(recordings) == 28 and len(rows) == 552, "Unexpected panel")
    events = defaultdict(list)
    for r in rows:
        events[r["person"], r["session"], r["event"]].append(r)
    require(
        len(events) == 138
        and all(
            len(group) == 4 and {r["edit"] for r in group} == set(EDITS) for group in events.values()
        ),
        "Missing gesture",
    )
    weights = np.array([sum(r["person"] == p for r in rows) for p in people])
    draws = np.random.Generator(np.random.PCG64(SEED)).integers(len(people), size=(DRAWS, len(people)))
    denom = weights[draws].sum(1)
    return dict(
        schema="sightline-hand-timing/1",
        source="MERL Shopping Dataset, Mitsubishi Electric Research Laboratories, 2016. Singh et al. CVPR 2016.",
        labels=LABELS,
        sources=hashes,
        people=len(people),
        recordings=len(recordings),
        events=len(events),
        simulated=True,
        offsetMs=400,
        draws=DRAWS,
        seed=SEED,
        pooled=pooled,
        edits=by_edit,
        contexts={
            name: summary([r for r in rows if r[field] == flag])
            for name, field, flag in (
                ("isolated", "neighbour", False),
                ("neighbour", "neighbour", True),
                ("pause", "inside", True),
                ("direct", "inside", False),
            )
        },
        every_edit={
            k: sum(all(r["scores"][k]["both"] for r in group) for group in events.values())
            for k in METHODS
        },
        comparisons={k: comparison(rows, k, people, draws, denom) for k in METHODS[:-1]},
        errorsMs=[e * 1000 // 30 for e in ERRORS],
        shifts=robust(rows),
        by_edit_shifts={k: robust([r for r in rows if r["edit"] == k]) for k in EDITS},
    )


def run():
    hashes = sources()
    rows, counts = records()
    packets = [
        dict(clock=[(f - r["frames"][0]) / 30 for f in r["frames"]], marks=list(r["marks"].values()))
        for r in rows
    ]
    picks = replay(packets)
    for row, choices in zip(rows, picks, strict=True):
        row.update(score(row, choices))
    require(hashes == sources(), "Sources changed")
    return aggregate(rows, counts, hashes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    data = run()
    if args.publish and not OUT.exists():
        save(OUT, data)
    require(data == json.loads(OUT.read_bytes()), "Published timing differs")
    print(data["pooled"])
    print(data["comparisons"])
    print(data["shifts"])


if __name__ == "__main__":
    main()
