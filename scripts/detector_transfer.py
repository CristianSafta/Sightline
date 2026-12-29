"""Re-evaluate local gaze with only the tracking component replaced.

Use the cached detections from scripts.check_detector. Reuse the same Gaze-LLE
control on annotated heads, the locked Astra labels and the same sampling plan.
No gaze references are opened by 'predict'.
"""

from __future__ import annotations

import argparse
import json

import cv2
import numpy as np

from scripts.check_detector import PROFILE, replay
from scripts.cross_store import (
    CACHE,
    PICKS,
    ROOT,
    fingerprint,
    layout,
    observations,
    ordered,
    positions,
    read_runs,
    summary,
)
from scripts.paired import SEED
from scripts.retail_sequences import sessions
from sightline.gaze.detector import VERSION
from sightline.gaze.estimate import classify, peak_from

RESULTS = CACHE / "detector.jsonl"
REPORT = ROOT / "docs/detected-gaze.json"
CONDITION = {**PROFILE, "tracker": VERSION}


ACCELERATED = CACHE / "detector-intel.jsonl"
GPU_PROFILE = {**CONDITION, "runtime": "OpenVINO FP16"}


def predict(device="cpu"):
    from sightline.gaze.intel import get_gpu_model

    groups = ordered()
    baseline = read_runs(groups, CACHE / "local.jsonl")
    model = get_gpu_model()
    stamp = fingerprint()
    dest = RESULTS if device == "cpu" else ACCELERATED
    profile = CONDITION if device == "cpu" else GPU_PROFILE
    scratch = dest.with_suffix(".tmp")
    with scratch.open("w", encoding="utf-8") as f:
        for session in sessions():
            sid = session.index
            frames = groups[sid][1]
            grid = layout(sid, frames[0].head)
            selected = positions(len(frames))
            answers = []
            for i, (frame, box, _) in enumerate(replay(session, device)):
                if frame.key != frames[i].key:
                    raise ValueError("Detector replay is out of order.")
                if i not in selected:
                    continue
                index, _, control, _ = baseline[sid][len(answers)]
                if i != index:
                    raise ValueError("Study samples are out of order.")
                prediction = "unknown"
                if box is not None:
                    heat = peak_from(*model.predict(frame.rgb(), box))
                    prediction = classify(heat, box, grid)[0]
                answers.append([i, prediction, control, box is not None])
            if len(answers) != len(selected):
                raise ValueError("Missing samples in the detection stream.")
            result = {"view": sid, "input": stamp, "detector": profile, "samples": answers}
            f.write(json.dumps(result) + "\n")
            f.flush()
            print(f"Analysed view {sid} ({len(answers)} samples)", flush=True)
    scratch.replace(dest)


def change(rows, baseline):
    """Count new answers, losses and net correct change on identical labelled examples."""
    by_person = {}
    new = new_right = lost = lost_right = both = improved = worsened = 0
    for r in rows:
        _, old, control, _ = baseline[r["view"]][r["ordinal"]]
        if r["control"] != control:
            raise ValueError("Control predictions changed.")
        pred = r["tracked"]
        before, after = old == r["target"], pred == r["target"]
        if old == "unknown" and pred != "unknown":
            new += 1
            new_right += after
        if pred == "unknown" and old != "unknown":
            lost += 1
            lost_right += before
        if "unknown" not in (old, pred):
            both += 1
            improved += after and not before
            worsened += before and not after
        d = by_person.setdefault(r["subject"], [0, 0])
        d[0] += int(after) - int(before)
        d[1] += 1
    totals = np.array([by_person[k] for k in sorted(by_person)])
    n = len(totals)
    rng = np.random.default_rng(SEED)
    boot = totals[rng.integers(0, n, size=(10000, n))].sum(axis=1)
    return {
        "new_answers": new,
        "new_correct": new_right,
        "lost_answers": lost,
        "lost_correct": lost_right,
        "joint": both,
        "joint_gains": improved,
        "joint_losses": worsened,
        "net_correct": int(totals[:, 0].sum()),
        "net_rate_ci": np.quantile(boot[:, 0] / boot[:, 1], [0.025, 0.975]).tolist(),
        "subjects_positive": int((totals[:, 0] > 0).sum()),
        "subjects_negative": int((totals[:, 0] < 0).sum()),
    }


def agreement(cpu, gpu):
    if set(cpu) != set(gpu):
        raise ValueError("Mismatch in sessions.")
    total = equal = same_presence = 0
    for sid, values in cpu.items():
        for a, b in zip(values, gpu[sid], strict=True):
            if a[0] != b[0] or a[2] != b[2]:
                raise ValueError("Cpu and GPU sequences are not comparable.")
            total += 1
            equal += a[1] == b[1]
            same_presence += a[3] == b[3]
    return {"total": total, "equal_decision": equal, "same_box_availability": same_presence}


def compare_devices():
    from scripts.check_detector import evaluation
    from scripts.retail_sequences import iou, targets

    groups = ordered()
    cpu = read_runs(groups, RESULTS, CONDITION)
    gpu = read_runs(groups, ACCELERATED, GPU_PROFILE)
    paired = agreement(cpu, gpu)
    source = sessions()
    overlaps = []
    missing = 0
    for session in source:
        for i, (left, right) in enumerate(
            zip(replay(session), replay(session, "intel-gpu"), strict=True)
        ):
            f, box, _ = left
            if not i:
                continue
            if f.key != right[0].key:
                raise ValueError("Head tracking results are out of order.")
            other = right[1]
            if box and other:
                overlaps.append(iou(box, other))
            else:
                missing += (box is None) != (other is None)
    record = json.loads(PICKS.read_bytes())
    count, rows = observations(groups, record, gpu, targets())
    paired["scored"] = len(rows)
    paired["equal_on_scored"] = sum(cpu[r["view"]][r["ordinal"]][1] == r["tracked"] for r in rows)
    result = {
        "profile": GPU_PROFILE,
        "matched_boxes": len(overlaps),
        "median_iou_between_devices": float(np.median(overlaps)),
        "one_device_only": missing,
        "head_tracking": evaluation(source, "intel-gpu"),
        "decision_agreement": paired,
        "gaze": summary(count, rows)["gaze"],
    }
    (ROOT / "docs" / "detector-intel.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(paired)


def score():
    from scripts.retail_sequences import targets

    groups = ordered()
    original = read_runs(groups, CACHE / "local.jsonl")
    detected = read_runs(groups, RESULTS, CONDITION)
    record = json.loads(PICKS.read_bytes())
    count, rows = observations(groups, record, detected, targets())
    result = {**summary(count, rows), "detector": CONDITION, "change": change(rows, original)}
    REPORT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(result["change"])


if __name__ == "__main__":
    cv2.setNumThreads(1)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["predict", "score", "intel", "compare-devices"])
    {
        "predict": predict,
        "score": score,
        "intel": lambda: predict("intel-gpu"),
        "compare-devices": compare_devices,
    }[parser.parse_args().step]()
