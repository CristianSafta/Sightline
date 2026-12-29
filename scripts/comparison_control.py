"""An equal-target control for the change between two photo surveys."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

import numpy as np

from scripts.archives import MATCHED_GROUPS, digest

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "comparison-control.json"
SEED = 260126
DRAWS = 10_000
LABELS = ["A1", "A2", "A3", "B1", "B2", "B3", "off", "unknown"]
MODELS = ("astra", "gaze")


def match(rows):
    """Group on references without access to decisions. Use original shard order for the shuffle."""
    buckets = defaultdict(list)
    for i, (camera, subject, truth) in enumerate(rows):
        buckets[camera, subject, truth].append(i)
    by_view = defaultdict(list)
    rng = np.random.default_rng(SEED)
    for key, indices in sorted(buckets.items()):
        rng.shuffle(indices)
        for left, right in zip(indices[::2], indices[1::2], strict=False):
            by_view[key[0]].append((left, right))
    return by_view


def leader(counts):
    shelf = counts[..., :6]
    peak = shelf.max(axis=-1)
    tied = (shelf == peak[..., None]).sum(axis=-1) > 1
    return np.where(peak == 0, -2, np.where(tied, -1, shelf.argmax(axis=-1)))


def bay_distribution(discordant: int, sampled):
    """Exact counts by absolute gap, with a separate column for the simulated splits."""
    # Pairs with two shelf estimates or neither add the same count on both sides.
    # Of the remaining n pairs, k shelf calls on the left gives |2k − n| difference.
    frequencies = Counter()
    for k in range(discordant + 1):
        frequencies[abs(2 * k - discordant)] += comb(discordant, k)
    draws = Counter(int(x) for x in sampled)
    if not draws.keys() <= frequencies.keys():
        raise ValueError("A sampled bay gap is impossible for this set of pairs.")
    return dict(
        discordant_pairs=discordant,
        assignments=2**discordant,
        bins=[dict(gap=gap, ways=frequencies[gap], draws=draws[gap]) for gap in sorted(frequencies)],
    )


def replay(transitions, seed):
    table = np.asarray(transitions)
    if (
        table.shape != (8, 8)
        or table.dtype.kind not in "iu"
        or np.any(table < 0)
        or table.sum() <= 0
        or table.sum() > 100
    ):
        raise ValueError("Expected between one and 100 pairs.")
    left = table.sum(axis=1)
    right = table.sum(axis=0)
    first, second = np.nonzero(table)
    a = np.repeat(first, table[first, second])
    b = np.repeat(second, table[first, second])
    rng = np.random.default_rng(seed)
    swap = rng.integers(2, size=(DRAWS, len(a)), dtype=np.int8)
    # Every swap preserves both the number of opportunities and the true target mix.
    one_hot = np.eye(8, dtype=np.int32)
    alt = left[None, :] + swap @ (one_hot[b] - one_hot[a])
    other = (left + right)[None, :] - alt
    change = np.abs((alt - other)[:, :6]).max(axis=1)
    bay = np.abs((alt - other)[:, :6].sum(axis=1))
    discordant = int(table[:6, 6:].sum() + table[6:, :6].sum())
    winner_a, winner_b = leader(alt), leader(other)
    defined = (winner_a >= 0) & (winner_b >= 0)
    missing = (winner_a == -2) | (winner_b == -2)
    return dict(
        a=left.tolist(),
        b=right.tolist(),
        pair_counts=transitions,
        examples=[dict(a=x.tolist(), b=y.tolist()) for x, y in zip(alt[:10], other[:10], strict=True)],
        max_cell_gap=int(np.abs((left - right)[:6]).max()),
        swaps=dict(
            whole_bay=bay_distribution(discordant, bay),
            seed=seed,
            draws=DRAWS,
            median_max_gap=float(np.median(change)),
            p95_max_gap=int(np.quantile(change, 0.95, method="higher")),
            different=int(((winner_a != winner_b) & defined).sum()),
            same=int(((winner_a == winner_b) & defined).sum()),
            tied=int((~defined & ~missing).sum()),
            empty=int(missing.sum()),
        ),
    )


def checksums(path):
    import cv2

    from scripts.benchmark_gaze import examples

    cv2.setNumThreads(2)
    file_hashes = set()
    pixel_hashes = set()
    for _, buf in examples(path, "testdense", images=True):
        file_hashes.add(hashlib.sha256(buf).digest())
        pixels = cv2.imdecode(np.frombuffer(buf, np.uint8), cv2.IMREAD_COLOR)
        pixel_hashes.add(hashlib.sha256(pixels).digest())
    return dict(distinct_files=len(file_hashes), distinct_pixels=len(pixel_hashes))


def build():
    from scripts import diagnostics as diag
    from scripts import extension, paired

    path = diag.CACHE / "test.parquet"
    if not paired.TEST.verified(path):
        raise ValueError("Provide the verified GOO-Real evaluation subset.")
    distinct = checksums(path)
    if set(distinct.values()) != {512}:
        raise ValueError("Check for repeated photos.")
    rows = diag.read_results(diag.CACHE / "test.jsonl")
    examples = [r.example for r in rows]
    paired.verify_order(examples)
    panel, _ = diag.align(
        rows, json.loads(paired.PICKS.read_bytes()), json.loads(extension.EXTRA.read_bytes())
    )
    order = [*paired.select(examples), *(ix for group in extension.blocks(examples) for ix in group)]
    ordered = [p for i, p in sorted(zip(order, panel, strict=True))]
    grouped = match([(row.camera, row.subject, row.truth) for row in ordered])
    cameras = []
    for view, pairs in sorted(grouped.items()):
        labels = Counter(ordered[a].truth for a, b in pairs)
        section = dict(
            camera=view,
            pairs=len(pairs),
            people=len({ordered[a].subject for a, b in pairs}),
            reference=[labels[x] for x in LABELS],
            models={},
        )
        for i, method in enumerate(MODELS):
            counts = np.zeros((8, 8), dtype=np.int64)
            for a, b in pairs:
                left, right = getattr(ordered[a], method), getattr(ordered[b], method)
                counts[LABELS.index(left), LABELS.index(right)] += 1
            section["models"][method] = replay(counts.tolist(), SEED + 1 + view * 2 + i)
        cameras.append(section)
    return dict(**distinct, labels=LABELS, seed=SEED, cameras=cameras)


def verify(root: Path = ROOT):
    data = json.loads((root / "docs" / OUTPUT.name).read_bytes())
    if (
        data["labels"] != LABELS
        or data["seed"] != SEED
        or data["distinct_pixels"] != 512
        or data["distinct_files"] != 512
    ):
        raise ValueError("The comparison inputs changed.")
    expected = [[6, 6, 6, 4, 3, 4, 45, 0], [13, 20, 4, 3, 17, 0, 38, 0]]
    for v, (view, reference) in enumerate(zip(data["cameras"], expected, strict=True)):
        if (
            view["camera"] != v
            or view["people"] != [27, 30][v]
            or view["pairs"] != sum(reference)
            or view["reference"] != reference
        ):
            raise ValueError("Incorrect matched counts.")
        for i, method in enumerate(MODELS):
            arm = view["models"][method]
            if arm != replay(arm["pair_counts"], SEED + 1 + v * 2 + i) or sum(arm["a"]) != view["pairs"]:
                raise ValueError("Swap counts changed.")
    if digest(data) != MATCHED_GROUPS:
        raise ValueError("Matched groups differ from the frozen study.")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--build", action="store_true", help="Recompute from verified benchmark files.")
    if cli.parse_args().build:
        OUTPUT.write_text(json.dumps(build(), indent=2) + "\n", encoding="utf-8", newline="\n")
    for camera in verify()["cameras"]:
        print(camera["camera"], camera["people"], camera["pairs"])
        for label, arm in camera["models"].items():
            print(
                label,
                arm["a"],
                arm["b"],
                arm["max_cell_gap"],
                {k: v for k, v in arm["swaps"].items() if k != "whole_bay"},
            )
