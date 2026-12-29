"""Regenerate private paired stimuli and optionally run the independent CPU comparator."""

import argparse
import math
from pathlib import Path

import numpy as np

from tools.customer.trial import ROOT, check, dump, load, sha, write
from tools.elevation.archives import iter_trials, source_digest
from tools.elevation.crop import band_boxes, encode, frame
from tools.elevation.design import MODES, OPPOSITE, design, sequence
from tools.elevation.geometry import compare
from tools.elevation.measure import decode, measure
from tools.glance.packets import code_for

WORK = ROOT / ".local/elevation14"
PROTOCOL = ROOT / "docs/elevation-protocol.md"
LOCK = "44c0f1e243126caa1ef54ef2640e303347f766c24747458161da0b79afd9e3e3"
MASKS = Path(__file__).with_name("masks.json")
MASK_LOCK = "5c6b43e79dbfe23e8615d5e8ea4057bcc611f24d6e8d1f074b49429015d24f3c"
SOURCE_LOCK = "8c4a39eb2ecd90bfdd2736dc52720e0fb819d500f7eefe7488d68255d961180d"


def instructions(protocol=PROTOCOL):
    plan = protocol.read_bytes().replace(b"\r\n", b"\n")
    check(sha(plan) == LOCK, "Changed elevation study protocol")
    (question,) = [line[2:] + "\n" for line in plan.decode().splitlines() if line.startswith("> ")]
    return question


def _camera_down(sample):
    ray = np.subtract(sample["target_world_m"], sample["eye_world_m"])
    x, y, z = np.asarray(sample["camera_rotation"]).T @ ray
    return math.degrees(math.atan2(-z, math.hypot(x, y)))


def angles(first, second):
    return compare(first, second) | dict(
        camera_elevation_delta_deg=_camera_down(second) - _camera_down(first),
        elapsed_ms=second["timestamp_ms"] - first["timestamp_ms"],
        max_sync_ms=max(first["max_sync_error_ms"], second["max_sync_error_ms"]),
        frame_indices=[s["frame_index"] for s in (first, second)],
        offsets_ms=[s["midpoint_offset_ms"] for s in (first, second)],
    )


def _packet(work, records, question, name, mode, png):
    digest = sha(png)
    code = code_for(digest, question)
    check(code not in records, "Duplicate stimulus")
    output = work / "images" / code
    write(output / "read.txt", question.encode("ascii"))
    write(output / "1.png", png)
    records[code] = dict(name=name, mode=mode, png=digest, text=sha(question.encode("ascii")))


def _pair(row, folders, same):
    if same:
        source = folders[row["control"]["marker"]]
        paths = [source, source]
        offsets = [-750, 750]
    else:
        paths = [folders["h2"], folders["h5"]]
        offsets = [0, 0]
    samples = [measure(p, anchor_ms=t) for p, t in zip(paths, offsets, strict=True)]
    images = [decode(p, s) for p, s in zip(paths, samples, strict=True)]
    return images, [sample["bbox"] for sample in samples], angles(*samples)


def _method(estimator, images, heads, side):
    # Local input A is always the left panel, using the original full frames.
    if side == "A":
        images, heads = images[::-1], heads[::-1]
    return estimator.compare(*images, *heads)


def prepare(work=WORK, *, protocol=PROTOCOL, weights=None):
    question = instructions(protocol)
    check(sha(MASKS.read_bytes().replace(b"\r\n", b"\n")) == MASK_LOCK, "Changed eye bands")
    masks = load(MASKS)
    check(source_digest(work / "source") == SOURCE_LOCK, "Input bytes do not match")
    paths = {}
    for subject, pose, target, path in iter_trials(work / "source"):
        paths.setdefault((subject, pose), {})[target] = path
    cases = design()
    check(set(paths) == set(cases), "Incomplete pose panel")
    estimator = None
    if weights is not None:
        import cv2

        from tools.elevation.ov_gaze import Elevation

        cv2.setNumThreads(1)
        estimator = Elevation(weights)

    records, measures, estimates = {}, {}, {}
    for i, (key, row) in enumerate(cases.items(), start=1):
        name = row["group"] + "-" + row["pose"]
        images, heads, direction = _pair(row, paths[key], False)
        check(direction["target_elevation_delta_deg"] > 0, "Unexpected marker order")
        area = frame(*heads)
        bands = band_boxes(area, masks[name])
        measures[name] = dict(changed=direction, side=area[2] - area[0])
        answer = row["answer"]
        for mode in MODES:
            png = encode(images, area, answer, bands.get(mode))
            _packet(work, records, question, name, mode, png)
        if estimator is not None:
            estimates[name] = {"changed": _method(estimator, images, heads, answer)}
        if control := row.get("control"):
            png = encode(images, area, OPPOSITE[answer])
            _packet(work, records, question, name, "swapped", png)
            images, heads, stable = _pair(row, paths[key], True)
            check(stable["elapsed_ms"] >= 500, "Reused time in a control")
            measures[name]["same"] = stable
            later = control["later"]
            png = encode(images, frame(*heads), later)
            _packet(work, records, question, name, "same", png)
            if estimator is not None:
                estimates[name]["same"] = _method(estimator, images, heads, later)
        if i % 10 == 0:
            print(f"{i} pairs checked, {len(records)} presentations", flush=True)

    order = sequence(records)
    dump(work / "records.json", records)
    dump(work / "geometry.json", measures)
    dump(work / "order.json", order)
    if estimator is not None:
        dump(work / "local.json", estimates)
    return {
        file: sha((work / file).read_bytes()) for file in ("order.json", "records.json", "geometry.json")
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK)
    parser.add_argument("--weights", type=Path, help="Also compute the FP32 comparisons locally.")
    args = parser.parse_args()
    print(prepare(args.work, weights=args.weights))
