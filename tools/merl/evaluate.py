"""Rebuild aggregate test counts from private MERL material and fresh single-use responses."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import cv2

from scripts.action_metrics import ARMS, OUTPUTS, audit_summary, compare, paired_counts, replay, scores
from tools.merl import baseline, flow
from tools.merl.prepare import (
    BASE,
    CLASSES,
    TEST_PROTOCOL,
    TEST_SEED,
    cues,
    digest,
    eligible_runs,
    open_data,
    require,
    sample,
    save,
    sha,
)

KEY = "24d605ee8af4123deee3d7b16184514785eb6875ec0dd6b630ff72b9e7d5ce4d"
ORDER = "aa6ed5161de39daa045fdcb4c1b5e0cc1f9a88d2ba59467a187f68efa2d5b900"
SUBJECTS = range(27, 42)
DIRECTION = {"reach", "withdraw"}
NAMES = {1: "still", 2: "ends", 5: "forward"}


def read(path):
    return json.loads(path.read_bytes())


def verify_sources(source, key):
    counts = {k: [] for k in CLASSES}
    frames = {}
    intervals = {}
    for group, labels in open_data(source, SUBJECTS):
        path = source / f"{group}_1_crop.mp4"
        require(sha(path.read_bytes()) == key["sources"][str(group)], "Source video changed")
        cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
        try:
            require(
                cap.isOpened() and cap.get(5) == 30 and [cap.get(i) for i in [3, 4]] == [920, 680],
                "Camera changed",
            )
            n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            frames[group] = n
        finally:
            cap.release()
        runs, _ = eligible_runs(labels, group, n)
        for k, options in runs.items():
            counts[CLASSES[k]].extend(b - a + 1 for _, a, b in options)
        for k, interval in sample(labels, group, n):
            if interval:
                intervals[group, CLASSES[k]] = list(interval)
    require(len(intervals) == 87, "Selected moments changed")
    return frames, intervals, {k: dict(n=len(v), median_frames=median(v)) for k, v in counts.items()}


def paired_trials(source, folder, receipts):
    key, queue, proof = read(folder / "key.json"), read(folder / "order.json"), read(receipts)
    plan = key["plan"]
    require(key["protocol"] == TEST_PROTOCOL and key["seed"] == TEST_SEED, "Plan changed")
    require(digest(plan) == KEY and digest(queue) == ORDER, "Selection or order changed")
    require(
        len(proof) == len(queue) == len({q["threadId"] for q in proof.values()}) == 261,
        "Expected independent contexts",
    )
    require(all(p["ok"] and p["model"] == "gpt-6.3-astra" for p in proof.values()), "Unverified reader")
    frames, intervals, eligible = verify_sources(source, key)
    tasks = cues()
    items = {}
    pixels = defaultdict(dict)
    invalid = Counter()
    for j, (code, n) in enumerate(queue, 1):
        receipt = proof[str(j)]
        truth = plan[code]
        view = NAMES[n]
        require(
            truth["view"] == view and receipt["key"] == code and len(receipt["final"]) == 1,
            "Unexpected response binding",
        )
        paths = [f"{code}/{i}.png" for i in range(1, n + 1)]
        require(receipt["paths"] == paths, "Different view sequence")
        base = folder / "images" / code
        require((base / "read.txt").read_bytes() == tasks[n], "Different prompt")
        images = [sha((folder / "images" / path).read_bytes()) for path in paths]
        require(truth["images"] == images and digest(images) == truth["check"], "Image changed")
        group, label = truth["subject"], truth["source"]
        index = (group, label)
        require(
            intervals[index] == truth["interval"] and truth["expected"] == label, "Mismatched target"
        )
        r = items.setdefault(index, dict(target=label, group=group))
        require(view not in r, "Repeated condition")
        answer = receipt["final"][0].strip()
        if answer not in OUTPUTS:
            invalid[view] += 1
            answer = "unknown"
        r[view] = answer
        pixels[index][view] = images
        if label in DIRECTION and n > 1:
            r["motion_" + view] = flow.evaluate(base, n)["label"]
    require(items.keys() == intervals.keys(), "Unbalanced arms")
    for idx, values in pixels.items():
        require(
            values["still"] == values["forward"][2:3] and values["ends"] == values["forward"][::4],
            "Different centre or endpoints",
        )
        items[idx]["replay"] = replay(items[idx])
    return (
        items,
        frames,
        intervals,
        dict(
            eligible=eligible,
            invalid={view: invalid[view] for view in NAMES.values()},
            prompts={NAMES[n]: sha(data) for n, data in tasks.items()},
        ),
    )


def reference(items, frames, intervals, archive):
    ref = baseline.load_reference(archive)
    robust = []
    aligned = []
    warnings = Counter()
    by_phase = defaultdict(list)
    uncertain = uncovered = disagreements = changed = ties = 0
    for idx, r in items.items():
        subject = r["group"]
        p = ref.predict(subject, 1, intervals[idx][1], frame_count=frames[subject])
        require(len(p.variants) == 8, "Timing phases changed")
        for v in p.variants:
            if v.covered:
                by_phase[v.phase].append({**r, "reference": v.label})
        uncovered += not p.all_covered
        uncertain += p.ambiguous
        if p.length_warning:
            warnings[p.length_warning] += 1
        disagreements += len(p.possible_rows) > 1
        changed += len({v.label for v in p.variants if v.covered}) > 1
        if p.all_covered and len(p.possible_rows) == 1:
            aligned.append({**r, "reference": p.label})
        ties += any(v.tied for v in p.variants)
        if p.robust_label is not None:
            robust.append({**r, "reference": p.robust_label})
    return dict(
        n=len(robust),
        uncovered=uncovered,
        ambiguous=uncertain,
        length_warnings=sum(warnings.values()),
        warnings=dict(warnings),
        different_chunks=disagreements,
        different_labels=changed,
        same_chunk=scores(aligned, (*ARMS, "reference")),
        paired_same_chunk={name: paired_counts(aligned, "reference", name) for name in ARMS},
        ties=ties,
        phases={
            name: dict(n=len(group), correct=sum(r["target"] == r["reference"] for r in group))
            for name, group in by_phase.items()
        },
        stable=scores(robust, (*ARMS, "reference")),
        paired={name: paired_counts(robust, "reference", name) for name in ARMS},
    )


def report(source: Path, folder: Path, receipts: Path, archive: Path):
    cv2.setNumThreads(1)
    items, frames, intervals, info = paired_trials(source, folder, receipts)
    results = compare(list(items.values()))
    audit_summary(results)
    directions = [r for r in items.values() if r["target"] in DIRECTION]
    motion = scores(directions, ("motion_ends", "motion_forward"))
    return dict(
        schema="sightline-action-test/1",
        model="gpt-6.3-astra",
        mode="Codex",
        presentations=3 * len(items),
        protocol=TEST_PROTOCOL,
        key=KEY,
        order=ORDER,
        **info,
        results=results,
        motion=motion,
        paired_motion={a: paired_counts(directions, "motion_" + a, a) for a in ("ends", "forward")},
        reference=reference(items, frames, intervals, archive),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=BASE)
    parser.add_argument("--folder", type=Path, default=BASE / "held")
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--reference", type=Path, default=baseline.ARCHIVE)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = report(
        args.source, args.folder, args.receipts or args.folder / "receipts-261.json", args.reference
    )
    dest = args.output or args.folder / "aggregates.json"
    save(dest, result)
    print("Rechecked", result["presentations"], "first answers and saved group counts", dest)


if __name__ == "__main__":
    main()
