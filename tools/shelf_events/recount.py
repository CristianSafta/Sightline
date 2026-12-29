"""Independent frame masks and subject weights for the two MERL shelf-motion tables.

Run only on a private research copy. Deliberately avoid all selection, matching,
score, chain and bootstrap helpers from either experiment.
"""

import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / ".local/merl"
HOME = DATA / "shelf-events"
LABELS = "Labels_MERL_Shopping_Dataset"


def equal(measured, target):
    if measured != target:
        raise ValueError(f"Independent count differs: {measured} vs {target}")


def load(p):
    return json.loads(p.read_bytes())


def timeline(matrix, length):
    intervals = sorted(
        (int(a) - 1, int(b) - 1, k) for k, x in enumerate(matrix.flatten(), 1) for a, b in x
    )
    covered = np.zeros((len(intervals), length), dtype=bool)
    interior = np.zeros_like(covered)
    keys = []
    for i, (a, b, k) in enumerate(intervals):
        covered[i, a : b + 1] = True
        if b - a >= 4:
            interior[i, a + 2 : b - 1] = True
        if k != 1 or i == 0 or intervals[i - 1][2] != 5 or i == len(intervals) - 1:
            continue
        j = i + 2 if intervals[i + 1][2] == 3 else i + 1
        if j >= len(intervals) or intervals[j][2] != 2 or intervals[j][1] - a > 450:
            continue
        if all(intervals[r][1] <= intervals[r + 1][0] <= intervals[r][1] + 30 for r in range(i - 1, j)):
            keys.append((i, j))
    interior[:, covered.sum(axis=0) != 1] = False
    return intervals, covered, interior, dict(keys)


def marks(events, suggestions, subsets, cost, base):
    actions, active, core, cases = events
    reached = {i for i, (_, _, k) in enumerate(actions) if k == 1}
    used = set()
    hits = set()
    for cue, photos in sorted(suggestions):
        cost["offers"] += 1
        active_reaches = [i for i in reached if active[i, cue - 1]]
        available = [i for i in active_reaches if i not in used]
        if not available:
            cost["duplicate" if active_reaches else "inactive"] += 1
            continue
        i = min(available, key=lambda slot: actions[slot][1::-1])
        used.add(i)
        cost["matches"] += 1
        cost["timely" if cue - actions[i][0] <= 30 else "late"] += 1
        if i not in cases:
            continue
        j = cases[i]
        p = np.array(photos) - 1
        r = bool(core[i, p[1:]].any())
        w = bool(core[j, p[1:]].any())
        seen = bool(core[i - 1, p[0]])
        complete = seen and r and w
        precise = bool(seen and core[i, p[1]] and core[j, p[3]])
        if complete:
            hits.add(base + (i,))
        for keys, stats in subsets:
            if keys is None or i in keys:
                stats.update(
                    found=1,
                    reach=int(r),
                    withdraw=int(w),
                    both=int(r and w),
                    prior=int(seen),
                    prior_both=int(complete),
                    exact=int(precise),
                )
    return hits


def contrasts(report, pairs, outcomes, n):
    # Reuse one common 20,000-draw matrix, weighting contributions per participant.
    people = sorted(n)
    draws = np.random.default_rng(report["seed"]).integers(0, len(people), (20000, len(people)))
    weights = np.stack([(draws == i).sum(axis=1) for i in range(len(people))], axis=1)
    denominator = weights @ np.array([n[j] for j in people])
    equal(int((denominator == 0).sum()), 0)
    for key, expected in pairs.items():
        a, b = (outcomes[m] for m in key.split("-"))
        equal(
            [len(a & b), len(a - b), len(b - a), 138 - len(a | b)],
            [expected[k] for k in ("together", "gain", "loss", "neither")],
        )
        diff = Counter(r[0] for r in a)
        diff.subtract(r[0] for r in b)
        numer = weights @ np.array([diff[p] for p in people])
        interval = np.quantile(100 * numer / denominator, [0.025, 0.975])
        equal(
            [round(float(k), 4) for k in interval],
            [expected["interval"]["low"], expected["interval"]["high"]],
        )


def audit():
    from scipy.io import loadmat

    whole = load(ROOT / "docs/shelf-events.json")
    cut = load(ROOT / "docs/edge-browser.json")
    short = HOME / "short"
    full = load(HOME / "predictions.json")["recordings"]
    manifest = load(short / "manifest.json")["recordings"]
    methods = {"cuts": load(short / "replay.json"), "chrome": load(short / "verified.json")["results"]}
    budget = defaultdict(Counter)
    phases = defaultdict(Counter)
    intact = defaultdict(Counter)
    hits = defaultdict(set)
    population = Counter()
    fit = 0
    with ZipFile(DATA / (LABELS + ".zip")) as labels:
        for rec, fragments in zip(full, manifest, strict=True):
            p, s = rec["key"]
            equal([p, s], fragments["key"])
            content = io.BytesIO(labels.read(f"{LABELS}/{p}_{s}_label.mat"))
            data = timeline(loadmat(content)["tlabs"], rec["frames"])
            population[p] += len(data[3])
            clock = np.concatenate([np.full(c["count"], i) for i, c in enumerate(fragments["clips"])])
            unbroken = {
                i for i, j in data[3].items() if clock[data[0][i - 1][0]] == clock[data[0][j][1]]
            }
            fit += len(unbroken)
            inputs = {
                arm: [(q["cue"], q["picked"]) for q in entries]
                for arm, entries in rec["methods"].items()
            }
            for arm, method in methods.items():
                decoded = []
                for c in fragments["clips"]:
                    for q in method[c["file"]].get("suggestions", []):
                        photo = [f + c["start"] + 1 for f in q["picked"]]
                        decoded.append((photo[1], photo))
                inputs[arm] = decoded
            for arm, suggestions in inputs.items():
                scope = [(None, phases[arm]), (unbroken, intact[arm])]
                hits[arm].update(marks(data, suggestions, scope, budget[arm], (p, s)))
    equal((len(population), sum(population.values()), fit), (15, 138, 73))
    for report in [whole, cut]:
        for label, expected in report["arms"].items():
            arm = "edge46" if label == "full" else label
            for values, total in (
                (budget[arm], "cost"),
                (phases[arm], "score"),
                (intact[arm], "intact"),
            ):
                if total in expected:
                    for field, value in values.items():
                        equal(value, expected[total][field])
    hits["full"] = hits["edge46"]
    contrasts(whole, whole["comparisons"], hits, population)
    contrasts(cut, cut["comparison"], hits, population)
    print("Recounted 14 continuous and two cut methods, 16 paired tables and intervals")


if __name__ == "__main__":
    audit()
