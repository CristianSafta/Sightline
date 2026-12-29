"""Two-reference cosine matching at one query location. No model calibration on queries."""

from __future__ import annotations

import json
from time import perf_counter_ns

import numpy as np
from PIL import Image

from tools.aisle.cases import PRIVATE, cue, schedule
from tools.packs.cases import dump, keep, need, sha
from tools.packs.classify import _features
from tools.packs.embed import BATCH, DIM, dino

ORDER = "9c37860f5e3eca021c0d9cb9910ff23a01fd65a8a93d28a5e643f43895402a4d"
METHODS = ("colour", "plain")


def queue():
    raw = (PRIVATE / "order.json").read_bytes()
    need(sha(raw) == ORDER, "Different queue")
    order = json.loads(raw)
    need(schedule(order["plan"], order["photos"], cue()) == order["requests"], "Order changed")
    return order


def matrix(tiles, features, colour):
    x = _features(tiles, features, colour)
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def similarity(five):
    q, a1, a2, b1, b2 = five
    return [[float(q @ i), float(q @ j), float(i @ j)] for i, j in ((a1, a2), (b1, b2))]


def decision(scores):
    need(len(scores) == 2 and all(len(s) == 3 for s in scores), "Expected two pairs")
    need(
        all(type(x) in (int, float) and -1.000001 <= x <= 1.000001 for s in scores for x in s),
        "Cosine similarity outside range",
    )
    a, b = [(s[0] + s[1]) / 2 for s in scores]
    first = a >= b
    winner, loser = scores if first else scores[::-1]
    accept = winner[0] > loser[0] and winner[1] > loser[1] and max(a, b) > winner[2]
    return 0 if first else 1, accept, abs(a - b)


def evaluate(deck, folder):
    hashes = sorted({h for item in deck for h in item["pictures"]})
    tiles = [folder / "tiles" / (h + ".png") for h in hashes]
    need(len(tiles) == 120 and [sha(p.read_bytes()) for p in tiles] == hashes, "Tile mismatch")
    start = perf_counter_ns()
    encode = dino()
    ready = perf_counter_ns()
    blocks = []
    for i in range(0, len(tiles), BATCH):
        batch = []
        for path in tiles[i : i + BATCH]:
            with Image.open(path) as image:
                batch.append(
                    np.asarray(image.convert("RGB").resize((DIM, DIM), Image.Resampling.BICUBIC))
                )
        blocks.append(encode(batch))
    vectors = np.concatenate(blocks)
    lookup = {h: i for i, h in enumerate(hashes)}
    done = perf_counter_ns()
    methods = {m: matrix(tiles, vectors, m == "colour") for m in METHODS}
    prepared = perf_counter_ns()
    answers = {}
    for row in deck:
        ids = [lookup[h] for h in row["pictures"]]
        scores = {method: similarity(feat[ids]) for method, feat in methods.items()}
        for x in scores.values():
            decision(x)
        answers[row["key"]] = scores
    stop = perf_counter_ns()
    blob = dump(dict(features=sha(vectors.tobytes()), order=ORDER, scores=answers))
    times = dict(init=ready - start, encode=done - ready, format=prepared - done, score=stop - prepared)
    return blob, times


def run():
    deck = queue()["requests"]
    blob, times = evaluate(deck, PRIVATE)
    keep(PRIVATE / "predictions.json", blob)
    if not (PRIVATE / "timing-ns.json").exists():
        keep(PRIVATE / "timing-ns.json", dump(times))
    print("Matching", len(deck), sha(blob))
    print("Elapsed ns", times)


if __name__ == "__main__":
    run()
