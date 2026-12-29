"""Person-level uncertainty and paired differences for both turn panels."""

import argparse
import json

import numpy as np

from scripts.turn_check import ROOT, read_rows
from tools.customer.trial import dump
from tools.turn_pairs.score import BASE, SUBSET, require, vector

OUTPUT = "docs/turn-pairs-intervals.json"
SEEDS = (718553, 718554)
DRAWS = 20_000
TWICE = {"correct", "opposite", "direction", "gap", "signed"}


def weights(n, seed, repeats=DRAWS):
    draws = np.random.Generator(np.random.PCG64(seed)).integers(n, size=(repeats, n))
    result = np.zeros((repeats, n), dtype=np.int16)
    np.add.at(result, (np.arange(repeats)[:, None], draws), 1)
    return result


def totals(rows, keys):
    people = sorted({r["group"] for r in rows})
    m = len(rows) // len(people)
    require(len(rows) == m * len(people), "Unbalanced group size")
    fields = tuple(vector("AABX"))
    out = np.zeros((len(people), len(keys), len(fields)), dtype=np.int16)
    for i, g in enumerate(people):
        chosen = [r for r in rows if r["group"] == g]
        require(len(chosen) == m and len({r["poses"] for r in chosen}) == m, "Person weight")
        for r in chosen:
            for j, key in enumerate(keys):
                values = vector(r["methods"][key])
                out[i, j] += np.array([values[k] for k in fields], dtype=np.int16)
    return fields, out


def interval(series, w, denominator):
    require(series.ndim == 1 and len(series) == w.shape[1], "Participant shape")
    estimates = (w @ series) / denominator
    a, b = np.quantile(estimates, (0.025, 0.975), method="linear")
    return dict(
        count=int(series.sum()),
        denominator=denominator,
        lower=round(float(a), 8),
        upper=round(float(b), 8),
    )


def group_intervals(rows, keys, paired, seed):
    fields, values = totals(rows, keys)
    w = weights(values.shape[0], seed)
    tables = {k: values[:, j, :] for j, k in enumerate(keys)}
    for first, second in paired:
        tables[first + "-" + second] = tables[first] - tables[second]
    return {
        k: {
            metric: interval(counts[:, i], w, len(rows) * (2 if metric in TWICE else 1))
            for i, metric in enumerate(fields)
        }
        for k, counts in tables.items()
    }


def report(rows):
    subset = [r for r in rows if "eyes" in r["answers"]]
    require(len(rows) == 150 and len({r["group"] for r in rows}) == 50, "Wrong main comparison")
    require(len(subset) == len({r["group"] for r in subset}) == 24, "Wrong detail comparison")
    return dict(
        schema="sightline-turn-pairs-intervals/1",
        source="Derived from Gaze4HRI, Sezer et al., https://gazeforhri.github.io/, CC BY 4.0",
        seeds=list(SEEDS),
        draws=DRAWS,
        legend=(
            "Counts and paired count differences (first minus second). Bounds are rates. Signed is right minus opposite, gap is directional calls on changes minus those on controls, resolved requires two available directional answers on changes. Draw whole people with replacement, NumPy PCG64, 2.5 and 97.5 percentiles, linear interpolation."
        ),
        all=group_intervals(rows, BASE, [("visible", "intel2"), ("visible", "head")], SEEDS[0]),
        detail=group_intervals(
            subset,
            SUBSET,
            [
                ("lower", "eyes"),
                ("visible", "quarter"),
                ("visible", "eighth"),
                ("intel2", "quarter2"),
                ("intel2", "eighth2"),
            ],
            SEEDS[1],
        ),
    )


def verify(root=ROOT):
    results = report(read_rows(root))
    require(json.loads((root / OUTPUT).read_bytes()) == results, "Interval replay")
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--publish", action="store_true")
    if p.parse_args().publish:
        dump(ROOT / OUTPUT, report(read_rows()))
    data = verify()
    for sample in ("all", "detail"):
        for key, values in data[sample].items():
            print(
                sample,
                key,
                *(
                    f"{name} {cell['count']}/{cell['denominator']} [{cell['lower']:.1%}, {cell['upper']:.1%}]"
                    for name, cell in values.items()
                    if name in ("both", "strict", "direction")
                ),
            )
