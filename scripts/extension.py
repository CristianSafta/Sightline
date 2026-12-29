"""Expand the pilot to the full fixed 512-image shard with no repeated rows."""

import argparse
import json
import random
import sys
from pathlib import Path

import cv2

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.archives import fresh_inputs, latest_inputs, verify_record
from scripts.paired import (
    CACHE,
    ROOT,
    TASK,
    TEST,
    classify,
    draw,
    evaluate,
    examples,
    layout,
    paired_report,
    pilot_choices,
    read_results,
    select,
    verify_choices,
    verify_order,
    zone_at,
)

EXTRA = ROOT / "docs" / "extension-choices.json"
OUTPUT = ROOT / "docs" / "full-comparison.json"
SEED = 864137


def blocks(rows) -> list[list[int]]:
    used = set(select(rows))
    rest = [i for i in range(len(rows)) if i not in used]
    random.Random(SEED).shuffle(rest)
    # Eight similarly sized blocks. Seven of 57, one of 53.
    return [rest[n : n + 57] for n in range(0, len(rest), 57)]


def prepare():
    path = CACHE / "test.parquet"
    if not TEST.verified(path):
        raise SystemExit("Run scripts/benchmark_gaze.py first to obtain the verified shard.")
    rows = [e for e, _ in examples(path, "testdense")]
    chunks = blocks(rows)
    verify_order(rows)
    if sum(map(len, chunks)) != 452:
        raise ValueError("Expected 452 remaining rows.")
    root = fresh_inputs("followup")
    folders = {}
    for index, chunk in enumerate(chunks, 1):
        dest = root / f"group{index}"
        dest.mkdir(exist_ok=True, parents=True)
        (dest / "task.txt").write_text(TASK, encoding="utf-8")
        for j, item in enumerate(chunk, 1):
            folders[item] = dest / f"{j:02}.jpg"
    for i, (example, encoded) in enumerate(examples(path, "testdense", images=True)):
        if i in folders:
            if not cv2.imwrite(str(folders[i]), draw(example, encoded), [cv2.IMWRITE_JPEG_QUALITY, 94]):
                raise OSError("Image encoding failed.")
    print("Prepared blinded input counts", list(map(len, chunks)))


def collect():
    root = latest_inputs("followup")
    groups = []
    for i in range(1, 9):
        groups.append(
            json.loads((root / f"group{i}/picks.json").read_text(encoding="utf-8-sig"))["picks"]
        )
    if [len(g) for g in groups] != [57] * 7 + [53] or any(
        not set(g) <= {"off", "unknown", *layout(0, 2, 3).zones} for g in groups
    ):
        raise SystemExit("Missing or malformed choices")
    path = root / "new-choices.json"
    print("Fresh decisions saved separately", path)
    path.write_text(json.dumps({"seed": SEED, "groups": groups}, indent=2) + "\n")


def summarize(rows, order, picks):
    subjects, truth, gaze = [], [], []
    for i in order:
        r = rows[i]
        cfg = layout(r.example.camera, 2, 3)
        subjects.append(r.example.subject)
        truth.append(zone_at(cfg, *r.example.target))
        gaze.append(classify(r.peak, r.example.head, cfg)[0])
    result = paired_report(truth, picks, gaze, subjects)
    hybrid = [a if g == "unknown" else g for a, g in zip(picks, gaze, strict=True)]
    result["cascade"] = evaluate(truth, hybrid)
    result["routed"] = gaze.count("unknown")
    return result


def score():
    rows = read_results(CACHE / "test.jsonl")
    subjects = [r.example for r in rows]
    pilot = select(subjects)
    extension = blocks(subjects)
    order = [i for group in extension for i in group]
    verify_order(subjects)
    first, _ = pilot_choices()
    extra = json.loads(EXTRA.read_text())
    verify_record(EXTRA, extra)
    if extra["seed"] != SEED or sorted(pilot + order) != list(range(512)):
        raise ValueError("The follow-up must cover the exact complement of the pilot.")
    for block, labels in zip(extension, extra["groups"], strict=True):
        verify_choices(labels, len(block))
    picks = [choice for group in extra["groups"] for choice in group]
    result = {
        "extension_seed": SEED,
        "extension": summarize(rows, order, picks),
        "full": summarize(rows, pilot + order, first + picks),
    }
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["prepare", "collect", "score"])
    {"prepare": prepare, "collect": collect, "score": score}[parser.parse_args().step]()
