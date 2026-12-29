"""Summarize the five training labels in order. No videos or model outputs needed."""

from __future__ import annotations

import argparse
import io
import json
from collections import Counter
from itertools import pairwise
from zipfile import ZipFile

REACH, WITHDRAW, INSIDE, PRODUCT, SHELF = range(1, 6)
WINDOWS = ((1, 5), (1, 15), (1, 30), (1, 60), (0, 30))
OUTCOMES = {PRODUCT: "product", SHELF: "shelf"}


def training():
    """Read each of the three publisher training takes per person independently."""
    from scipy.io import loadmat

    from tools.merl.prepare import BASE, LABEL_FILE, LABELS, require, sha

    raw = (BASE / f"{LABEL_FILE}.zip").read_bytes()
    require(sha(raw) == LABELS, "Different MERL labels")
    with ZipFile(io.BytesIO(raw)) as archive:
        for person in range(1, 21):
            for take in range(1, 4):
                payload = archive.read(f"{LABEL_FILE}/{person}_{take}_label.mat")
                groups = loadmat(io.BytesIO(payload), variable_names=["tlabs"])["tlabs"]
                require(groups.shape == (5, 1), "Unexpected action vocabulary")
                events = []
                for label, group in enumerate(groups.flat, 1):
                    for start, end in group.tolist():
                        require(
                            type(start) is type(end) is int and 1 <= start <= end, "Invalid interval"
                        )
                        events.append((start, end, label))
                require(events and len(set(events)) == len(events), "Empty or duplicate annotation")
                yield sorted(events)


def window(recordings, low, high):
    """Count each reach once. Test every join separately, without skipping events."""
    counts = Counter()
    for events in recordings:
        # Each allowed edge stores the next class, with a sentinel for a missing edge.
        following = [b[2] if low <= b[0] - a[1] <= high else None for a, b in pairwise(events)]
        following.append(None)
        for i, (_, _, label) in enumerate(events):
            if label != REACH:
                continue
            j = i + 1 if following[i] == INSIDE else i
            last = following[j + 1] if following[j] == WITHDRAW else None
            outcome = OUTCOMES.get(last, "other")
            counts["all_" + outcome] += 1
            if i and events[i - 1][2] == SHELF and following[i - 1] == REACH:
                counts["linked"] += 1
                counts[outcome] += 1

    names = ("linked", "product", "shelf", "other", "all_product", "all_shelf", "all_other")
    return {"min": low, "max": high, **{k: counts[k] for k in names}}


def summarize():
    from tools.merl.prepare import LABELS

    recordings = list(training())
    labels = Counter(k for events in recordings for _, _, k in events)
    edges = [b[0] - a[1] for events in recordings for a, b in pairwise(events)]
    first = Counter()
    for events in recordings:
        for i, (_, end, label) in enumerate(events):
            if label != SHELF:
                continue
            if i + 1 == len(events) or events[i + 1][2] != REACH:
                first["other"] += 1
                continue
            delta = events[i + 1][0] - end
            if delta <= 0:
                first["shared" if delta == 0 else "overlap"] += 1
            elif delta > 30:
                first["late"] += 1

    return dict(
        schema="sightline-action-chains/1",
        labels_sha256=LABELS,
        participants=20,
        recordings=len(recordings),
        inspections=labels[SHELF],
        reaches=labels[REACH],
        shared=edges.count(0),
        overlap=sum(t < 0 for t in edges),
        excluded_1_30={k: first[k] for k in ("other", "overlap", "shared", "late")},
        windows=[window(recordings, low, high) for low, high in WINDOWS],
    )


if __name__ == "__main__":
    from tools.merl.prepare import DOCS, require, save

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create a missing report")
    args = parser.parse_args()
    result = summarize()
    target = DOCS / "action-chains.json"
    if args.write and not target.exists():
        save(target, result)
    require(json.loads(target.read_bytes()) == result, "Training label summary changed")
    print(json.dumps(result, indent=2))
