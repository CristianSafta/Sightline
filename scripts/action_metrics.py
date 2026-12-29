"""Paired analysis of labelled instants. No media, viewer IDs or raw labels are exported.

The three classifications of a moment are separate observations of the same
underlying event. Keep those together and resample participants, not frames.
"""

from __future__ import annotations

from collections import Counter
from itertools import groupby

import numpy as np

CLASSES = ("other", "reach", "withdraw", "inside", "product", "shelf")
OUTPUTS = (*CLASSES, "unknown")
HAND = frozenset(("reach", "withdraw", "inside"))
ARMS = ("still", "ends", "forward", "replay")
CONTRASTS = (("ends", "forward"), ("still", "forward"), ("still", "ends"), ("replay", "forward"))
DRAW_COUNT = 20000
SEED = 731226


def fraction(n, d):
    return None if not d else round(n / d, 8)


def confusion(rows, arm):
    counts = Counter((r["target"], r[arm]) for r in rows)
    if any(a not in CLASSES or b not in OUTPUTS for a, b in counts):
        raise ValueError("Unexpected action code")
    return [[counts[t, p] for p in OUTPUTS] for t in CLASSES]


def summarize(matrix):
    """All rates include abstentions in their denominator except conditional accuracy."""
    x = np.asarray(matrix)
    if x.shape != (6, 7) or x.dtype.kind not in "ui" or (x < 0).any():
        raise ValueError("Expected a non-negative integer 6 x 7 score table")
    n, correct, unknown = int(x.sum()), int(x.trace()), int(x[:, -1].sum())
    recall = [fraction(int(row[i]), int(row.sum())) for i, row in enumerate(x)]
    macro = float(np.mean(recall)) if None not in recall else None
    hand_hit = int(x[1:4, 1:4].sum())
    hand_n = int(x[1:4].sum())
    false = int(x[:, 1:4].sum()) - hand_hit
    pooled_correct = hand_hit + int(x[0, 0] + x[4, 4] + x[5, 5])
    return dict(
        n=n,
        correct=correct,
        wrong=n - unknown - correct,
        unknown=unknown,
        accuracy=fraction(correct, n),
        coverage=fraction(n - unknown, n),
        conditional=fraction(correct, n - unknown),
        recall=recall,
        macro_recall=round(macro, 8) if macro is not None else None,
        pooled_correct=pooled_correct,
        hand=dict(
            hit=hand_hit,
            n=hand_n,
            false=false,
            other=n - hand_n,
            sensitivity=fraction(hand_hit, hand_n),
            false_rate=fraction(false, n - hand_n),
        ),
        shelf_as_product=int(x[5, 4]),
        product_as_shelf=int(x[4, 5]),
        direction=dict(
            correct=int(x[1, 1] + x[2, 2]), n=int(x[1:3].sum()), unknown=int(x[1:3, -1].sum())
        ),
        matrix=matrix,
    )


def scores(rows, arms=ARMS):
    return {arm: summarize(confusion(rows, arm)) for arm in arms}


def replay(row):
    """The recorded endpoint answer replaces the still even if it abstained."""
    return row["ends"] if row["still"] in HAND else row["still"]


def paired_counts(rows, start, end):
    counts = Counter((r[start] == r["target"], r[end] == r["target"]) for r in rows)
    return dict(
        both=counts[True, True],
        gained=counts[False, True],
        lost=counts[True, False],
        neither=counts[False, False],
    )


def grouped_counts(rows):
    groups = []
    for _, members in groupby(sorted(rows, key=lambda r: r["group"]), key=lambda r: r["group"]):
        group = list(members)
        groups.append(
            dict(n=len(group), **{arm: sum(r[arm] == r["target"] for r in group) for arm in ARMS})
        )
    return groups


def resample(groups):
    """Deterministic cluster bootstrap of the paired change, in percentage points."""
    if not groups or any(g["n"] < 1 or any(not 0 <= g[a] <= g["n"] for a in ARMS) for g in groups):
        raise ValueError("Invalid participant counts")
    n = len(groups)
    draws = np.random.default_rng(SEED).integers(0, n, size=(DRAW_COUNT, n))
    size = np.array([g["n"] for g in groups])
    denominators = size[draws].sum(axis=1)
    results = {}
    for start, end in CONTRASTS:
        delta = np.array([g[end] - g[start] for g in groups])
        distribution = 100 * delta[draws].sum(axis=1) / denominators
        lo, hi = np.percentile(distribution, [2.5, 97.5])
        results[start + "_to_" + end] = dict(
            delta_pp=round(float(100 * delta.sum() / size.sum()), 6),
            low_pp=round(float(lo), 6),
            high_pp=round(float(hi), 6),
            participants=dict(
                up=int((delta > 0).sum()), same=int((delta == 0).sum()), down=int((delta < 0).sum())
            ),
        )
    return results


def compare(rows):
    if not rows:
        raise ValueError("Empty trial")
    trials = [{**row, "replay": replay(row)} for row in rows]
    groups = grouped_counts(trials)
    paired = resample(groups)
    for start, end in CONTRASTS:
        paired[start + "_to_" + end].update(paired_counts(trials, start, end))
    referrals = sum(r["still"] in HAND for r in trials)
    n = len(trials)
    return dict(
        classes=list(CLASSES),
        choices=list(OUTPUTS),
        n=n,
        arms=scores(trials),
        clusters=groups,
        draws=DRAW_COUNT,
        seed=SEED,
        contrasts=paired,
        workload={
            "still": [n, n],
            "ends": [2 * n, n],
            "forward": [5 * n, n],
            "replay": [n + 2 * referrals, n + referrals],
        },
        referrals=referrals,
    )


def audit_summary(data):
    """Verify published rates, paired margins, bootstrap and costs using only counts."""
    n = data["n"]
    groups = data["clusters"]
    if sum(g["n"] for g in groups) != n or data["draws"] != DRAW_COUNT or data["seed"] != SEED:
        raise ValueError("Resampling mismatch")
    if data["classes"] != list(CLASSES) or data["choices"] != list(OUTPUTS):
        raise ValueError("Class order mismatch")
    for a in ARMS:
        record = data["arms"][a]
        if record != summarize(record["matrix"]) or record["n"] != n:
            raise ValueError("Summary disagrees with confusion table")
        if sum(g[a] for g in groups) != record["correct"]:
            raise ValueError("Participant totals disagree with score table")
        if [sum(row) for row in record["matrix"]] != [
            sum(row) for row in data["arms"]["still"]["matrix"]
        ]:
            raise ValueError("Arms do not have the same target counts")
    expected = resample(groups)
    for start, end in CONTRASTS:
        name = start + "_to_" + end
        info = data["contrasts"][name]
        if any(info[k] != value for k, value in expected[name].items()):
            raise ValueError("Bootstrap interval mismatch")
        if (
            info["both"] + info["gained"] != data["arms"][end]["correct"]
            or info["both"] + info["lost"] != data["arms"][start]["correct"]
        ):
            raise ValueError("Paired gains or losses mismatch")
        cells = [info[k] for k in ("both", "lost", "gained", "neither")]
        if min(cells) < 0 or sum(cells) != n:
            raise ValueError("Paired counts mismatch")
    referrals = sum(sum(row[1:4]) for row in data["arms"]["still"]["matrix"])
    if data["referrals"] != referrals or data["workload"] != {
        "still": [n, n],
        "ends": [2 * n, n],
        "forward": [5 * n, n],
        "replay": [n + 2 * referrals, n + referrals],
    }:
        raise ValueError("Invalid workload")
