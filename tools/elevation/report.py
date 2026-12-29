"""Paired percentile intervals across participants for the Gaze4HRI panel."""

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.elevation_check import (
    LABELS,
    METHODS,
    PAIRINGS,
    ROOT,
    check_pairs,
    read,
    require,
    result,
)

SEED = 931721
N = 20_000
OUTPUT = Path(__file__).resolve().parents[2] / "docs/elevation-intervals.json"


def participant_counts(rows):
    """Every column uses the same row per person. Each cell is a count over three head poses."""
    ids = sorted({r["group"] for r in rows})
    require(len(ids) == 50, "participant count")
    by_group = {g: [r for r in rows if r["group"] == g] for g in ids}
    require(all(len(trio) == 3 for trio in by_group.values()), "participant weights")
    values = {}
    for k in METHODS:
        responses = [[result(r["methods"][k], r["answer"]) for r in trio] for trio in by_group.values()]
        for z in LABELS:
            values[f"{k}.{z}"] = np.asarray([trio.count(z) for trio in responses], dtype=np.int16)
    for x, y in PAIRINGS:
        for z in LABELS:
            values[f"{x}-{y}.{z}"] = values[f"{x}.{z}"] - values[f"{y}.{z}"]
    return values


def resamples():
    """Each draw samples 50 whole people with replacement, once for every comparison."""
    selected = np.random.Generator(np.random.PCG64(SEED)).integers(0, 50, size=(N, 50))
    # Reuse the same counts for all outcomes, including opposite and unanswered.
    weights = np.zeros((N, 50), dtype=np.int16)
    np.add.at(weights, (np.arange(N)[:, None], selected), 1)
    return weights


def bounds(values, weights):
    estimates = (weights @ values) / 150
    lo, hi = np.quantile(estimates, (0.025, 0.975), method="linear")
    return dict(count=int(values.sum()), lower=round(float(lo), 8), upper=round(float(hi), 8))


def intervals(rows, root=ROOT):
    check_pairs(rows, root)
    values = participant_counts(rows)
    weights = resamples()
    return dict(
        schema="sightline-elevation-intervals/1",
        source="Sightline analysis of Gaze4HRI, Sezer et al., CC BY 4.0, https://gazeforhri.github.io/",
        seed=SEED,
        draws=N,
        people=50,
        denominator=150,
        measure="Count or signed count difference over all 150 pairs. Bounds are proportions. Resample whole people with replacement. NumPy PCG64, linear quantiles at 0.025 and 0.975.",
        intervals={label: bounds(series, weights) for label, series in values.items()},
    )


def verify(root=ROOT):
    data = intervals(read("elevation", root)["rows"], root)
    published = json.loads((root / "docs/elevation-intervals.json").read_bytes())
    require(data == published, "published uncertainty")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    data = intervals(read("elevation")["rows"])
    raw = (json.dumps(data, indent=2) + "\n").encode()
    if args.publish and not OUTPUT.exists():
        with OUTPUT.open("xb") as stream:
            stream.write(raw)
    require(OUTPUT.read_bytes().replace(b"\r\n", b"\n") == raw, "intervals")
    for key, info in data["intervals"].items():
        if key.endswith(".right"):
            print(
                f"{key[:-6]:>17} {info['count']:>4}/150  {info['lower']:>7.1%} to {info['upper']:>7.1%}"
            )


if __name__ == "__main__":
    main()
