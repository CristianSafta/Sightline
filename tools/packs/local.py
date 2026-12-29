"""Train the two offline baselines for the locked catalogue queues."""

from __future__ import annotations

import json
from time import perf_counter

import numpy as np

from tools.packs.cases import FOLDER, draw, dump, keep, need, terms, verify_order
from tools.packs.classify import build
from tools.packs.embed import DATA, OUT, read, sha

ORDER = "ed444dd2a6d811f0692e78d3910b1e694f20fd501c580ae37be32f176a1325f1"
FEATURES = {
    "train": "efde6ea6757a85a74df4498a87b149bb98c2890ae54c6f23805e5cc3db8b6f44",
    "test": "55d33e3bdc90eff2005a165d5c790f4c86c606b3fe075cbe2299e416ded97c41",
}


def cache(split):
    rows = read(DATA, split)
    paths = [DATA / f for f, _, _ in rows]
    labels = [k for _, k, _ in rows]
    with np.load(OUT / "features" / (split + ".npz"), allow_pickle=False) as fp:
        features = fp["features"]
        need(fp["indices"].tolist() == labels, "Class order differs")
        hashes = fp["photos"].tolist()
        need(hashes == [sha(p.read_bytes()) for p in paths], "Photo order differs")
        need(features.shape == (len(rows), 2, 768) and np.isfinite(features).all(), "Invalid features")
    return paths, features, labels, hashes


def queue():
    terms()
    raw = (FOLDER / "order.json").read_bytes()
    need(sha(raw) == ORDER, "Changed sample")
    rows = json.loads(raw)
    verify_order(rows["cases"])
    for expected, case in zip(draw(rows["test_labels"]), rows["cases"], strict=True):
        need(all(case[k] == v for k, v in expected.items()), "Wrong assignment")
    return rows


def run():
    start = perf_counter()
    trial = queue()
    cases = trial["cases"]
    train, train_x, labels, hashes = cache("train")
    test, test_x, targets, sources = cache("test")
    need(not set(sources) & set(hashes), "Split overlap")
    need(trial["test_labels"] == targets, "Test labels changed")
    for row in cases:
        need(sources[row["index"]] == row["source"], "Input digest mismatch")
    rows = [x["index"] for x in cases]
    use = [test[i] for i in rows]
    hidden = [x["omitted"] for x in cases]
    signals = {c["key"]: {} for c in cases}
    for method in ("colour", "plain"):
        reader = build(train, train_x, labels, color=method == "colour")
        replies = reader.predict(use, test_x[rows], hidden)
        for row, value in zip(cases, replies, strict=True):
            need(sorted(row["options"]) == list(value.candidates), "Wrong shortlist")
            signals[row["key"]][method] = list(value.scores)
    payload = dump(
        dict(
            features=dict(train=sha(train_x.tobytes()), test=sha(test_x.tobytes())), predictions=signals
        )
    )
    keep(FOLDER / "local.json", payload)
    print(len(signals), sha(payload), round(perf_counter() - start, 2), "seconds")


if __name__ == "__main__":
    run()
