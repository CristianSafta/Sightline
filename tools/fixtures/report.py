"""Compute the anonymous HoloSelecta twelve-view alignment report offline."""

from collections import Counter, defaultdict
from itertools import combinations

import numpy as np

VIEWS = tuple(f"V{i:02}" for i in range(1, 13))
STICKER_GROUPS = ("same", "different", "unreadable")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def annotated_rows(manifest, view):
    omitted = set(manifest["never_annotated"]) | set(manifest["inputs"][view]["also_unannotated"])
    return [[s for s in row if s not in omitted] for row in manifest["rows"]]


def unpack(manifest, measurements):
    """Restore assigned selection numbers and native half-pixel centres."""
    size = manifest["size"]
    all_slots = [s for row in manifest["rows"] for s in row]
    require(len(set(all_slots)) == len(all_slots) == 53, "Wrong selection map")
    records, views, transforms = {}, {}, {}
    for view in VIEWS:
        data = measurements["views"][view]
        slots = [s for row in annotated_rows(manifest, view) for s in row]
        records[view] = {}
        boxes = []
        for slot, (x2, y2, label) in zip(slots, data["boxes2"], strict=True):
            require(label in measurements["labels"], "Unknown product alias")
            x, y = x2 / 2, y2 / 2
            require(0 < x < size[0] and 0 < y < size[1], "Off-image box")
            records[view][slot] = (x, y, label)
            boxes.append(dict(slot=slot, label=label, x=round(x / size[0], 9), y=round(y / size[1], 9)))
        views[view] = dict(
            sticker=data["sticker"],
            chassis=manifest["inputs"][view]["chassis"],
            unannotated=sorted(set(all_slots) - set(slots)),
            boxes=boxes,
        )
        transforms[view] = np.asarray(data["H"], dtype=float)
    return views, records, transforms


def annotation_summary(records, labels):
    counts = Counter(label for row in records.values() for _, _, label in row.values())
    suffixes = defaultdict(set)
    invalid = set()
    for label in counts:
        info = labels[label]
        suffixes[info["suffix"]].add(label)
        if not info["valid"]:
            invalid.add(info["suffix"])
    collisions = {suffix for suffix, names in suffixes.items() if len(names) > 1}
    shared = set.intersection(*(set(row) for row in records.values()))
    same = [s for s in shared if len({r[s][2] for r in records.values()}) == 1]

    def affected(suffix_set):
        return sum(n for label, n in counts.items() if labels[label]["suffix"] in suffix_set)

    return dict(
        boxes=sum(counts.values()),
        full_labels=len(counts),
        suffixes=len(suffixes),
        invalid_suffixes=len(invalid),
        invalid_boxes=affected(invalid),
        colliding_suffixes=len(collisions),
        boxes_with_colliding_suffixes=affected(collisions),
        selections_ever_annotated=len(set.union(*(set(row) for row in records.values()))),
        selections_always_annotated=len(shared),
        selections_always_same_label=len(same),
    )


def compare(a, b, views, records, transforms, size):
    left, right = records[a], records[b]
    common = sorted(left.keys() & right.keys())
    before = np.array([left[s][:2] for s in common])
    target = np.array([right[s][:2] for s in common])
    candidates = np.array([box[:2] for box in right.values()])
    matrix = transforms[b] @ np.linalg.inv(transforms[a])
    mapped = np.column_stack([before, np.ones(len(common))]) @ matrix.T
    require(np.all(abs(mapped[:, 2]) > 1e-9), "Projection at infinity")
    after = mapped[:, :2] / mapped[:, 2:]
    projected = np.round(after / size, 6)
    require(np.all((projected > 0) & (projected < 1)), "Off-image projection")

    def misses(points):
        # The second view can include boxes with no first-view counterpart.
        distances = np.linalg.norm(points[:, None, :] - candidates[None, :, :], axis=2)
        assigned = np.array(list(right))[distances.argmin(1)]
        return [slot for slot, match in zip(common, assigned, strict=True) if slot != match]

    def median(points):
        return round(float(np.median(np.linalg.norm(points - target, axis=1))), 1)

    raw_misses, projected_misses = misses(before), misses(after)
    require(misses(projected * size) == projected_misses, "Plot rounding changed nearest selection")
    first, second = views[a]["sticker"], views[b]["sticker"]
    group = "unreadable"
    if first and second:
        group = "same" if first == second else "different"
    return dict(
        views=[a, b],
        sticker=group,
        shared=len(common),
        only_first=sorted(left.keys() - right.keys()),
        only_second=sorted(right.keys() - left.keys()),
        different_labels=[s for s in common if left[s][2] != right[s][2]],
        raw_nearest=len(common) - len(raw_misses),
        projected_nearest=len(common) - len(projected_misses),
        raw_median_px=median(before),
        projected_median_px=median(after),
        raw_misses=raw_misses,
        projected_misses=projected_misses,
        projected=[[s, x, y] for s, (x, y) in zip(common, projected.tolist(), strict=True)],
    )


def aggregate(pairs):
    return dict(
        pairs=len(pairs),
        all_shared_labels_equal=sum(not p["different_labels"] for p in pairs),
        all_shared_slots_aligned=sum(p["projected_nearest"] == p["shared"] for p in pairs),
        shared=sum(p["shared"] for p in pairs),
        label_mismatches=sum(len(p["different_labels"]) for p in pairs),
        raw_nearest=sum(p["raw_nearest"] for p in pairs),
        projected_nearest=sum(p["projected_nearest"] for p in pairs),
    )


def report(manifest, measurements):
    views, records, transforms = unpack(manifest, measurements)
    pairs = [
        compare(a, b, views, records, transforms, manifest["size"]) for a, b in combinations(VIEWS, 2)
    ]
    return dict(
        schema="sightline-fixtures/1",
        source=dict(
            title="HoloSelecta Dataset, version 1",
            authors=["Klaus Fuchs", "Tobias Grundmann", "Mirella Haldimann", "Elgar Fleisch"],
            url="https://doi.org/10.17632/gz39ggf35n.1",
            license="https://creativecommons.org/licenses/by/4.0/",
            changes="Twelve views. Derived selection map, anonymized labels, centres, groups and alignments.",
        ),
        method=dict(
            coordinates="Top left origin, x right, y down. Fractions of native width and height.",
            registration="One rail-based homography per view relative to V01. Medians use native pixels.",
            selection="Manual row order and omissions. An unannotated selection has unknown contents.",
            label="Same alias means identical full XML text. A label may be wrong.",
            sticker="Equal decoded glass markings suggest a repeat. Null means unreadable.",
            chassis=(
                "A separate printed marking was compared visually in V06, V07, V09 and V12. "
                "V06 and V09 agree. V07 and V12 differ from that pair and each other. "
                "Null means unchecked. No fixture register was supplied."
            ),
        ),
        size=manifest["size"],
        rows=manifest["rows"],
        never_annotated=manifest["never_annotated"],
        annotation_summary=annotation_summary(records, measurements["labels"]),
        by_sticker={
            group: aggregate([p for p in pairs if p["sticker"] == group]) for group in STICKER_GROUPS
        },
        views=views,
        comparisons=pairs,
    )
