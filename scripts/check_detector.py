"""Test a candidate local detector on the original Retail Gaze sequences.

Run 'detect' to make an ignored cache of spatial proposals. 'score' follows
the original task: only the first box is revealed to the tracker.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from scripts.retail_sequences import FPS, INDEX_SHA, Score, aggregate, iou, sessions
from sightline.gaze.detector import MIN_DETECTION, MODEL, VERSION, SpatialTrack, get_detector

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".local/detection"
REPORT = ROOT / "docs/detector-results.json"
PROFILE = {"model": MODEL.sha256, "min_score": MIN_DETECTION, "heads": INDEX_SHA}


def cache_path(s, device):
    return CACHE / ("" if device == "cpu" else "intel-gpu") / f"{s.index}.json"


def detect(device="cpu"):
    """Cache detections on every source frame including annotation gaps."""
    model = get_detector(device)
    for s in sessions():
        path = cache_path(s, device)
        path.parent.mkdir(exist_ok=True, parents=True)
        if path.is_file():
            read_cache(s, device)
            continue
        rows = []
        ms = []
        for frame in s.frames:
            rgb = frame.rgb()
            tick = time.perf_counter()
            rows.append(model.predict(rgb))
            ms.append(round((time.perf_counter() - tick) * 1000, 3))
        record = {"device": device, "profile": PROFILE, "view": s.index, "boxes": rows, "ms": ms}
        scratch = path.with_suffix(".tmp")
        scratch.write_text(json.dumps(record, separators=(",", ":")))
        scratch.replace(path)
        print(f"{s.index}: {len(rows)} frames, {np.median(ms):.1f} ms median", flush=True)


def read_cache(session, device="cpu"):
    record = json.loads(cache_path(session, device).read_bytes())
    if (
        record.get("device", "cpu") != device
        or record["profile"] != PROFILE
        or record["view"] != session.index
        or len(record["boxes"]) != len(session.frames)
    ):
        raise ValueError("Detection cache does not belong to this model and session.")
    return record


def replay(session, device="cpu"):
    record = read_cache(session, device)
    frames = session.frames
    start = next(i for i, f in enumerate(frames) if f.head is not None)
    seed = frames[start].head
    tracker = SpatialTrack(seed, FPS)
    for i, frame in enumerate(frames[start:], start):
        boxes = [tuple(box) for box in record["boxes"][i]]
        selected = tracker.advance(boxes) if i > start else seed
        yield frame, selected, boxes


def evaluation(sequences, device="cpu"):
    scores = []
    ms = []
    available = 0
    cc = Counter()
    for s in sequences:
        ms.extend(read_cache(s, device)["ms"])
        labels = [f for f in s.frames if f.head is not None]
        first, last = labels[0], labels[-1]
        for frame, selected, proposals in replay(s, device):
            if frame.head is None or frame is first:
                continue
            early = 2 * (frame.number - first.number) <= last.number - first.number
            scores.append(
                Score(
                    s.subject,
                    early,
                    iou(frame.head, selected) if selected else None,
                    iou(frame.head, first.head),
                )
            )
            available += any(iou(frame.head, p) > 0.5 for p in proposals)
            cc[min(2, len(proposals))] += 1
    return {
        "subjects": len({s.subject for s in sequences}),
        "sessions": len(sequences),
        "overall": aggregate(scores),
        "early": aggregate([s for s in scores if s.early]),
        "late": aggregate([s for s in scores if not s.early]),
        "any_box_gt_0_5": available,
        "detection_count": {"none": cc[0], "one": cc[1], "multiple": cc[2]},
        "measured_frames": len(ms),
        "median_compute_ms": round(float(np.median(ms)), 2),
        "p95_compute_ms": round(float(np.percentile(ms, 95)), 2),
    }


def score():
    source = sessions()
    result = {"profile": PROFILE, "tracker": VERSION, "fps": FPS, "all": evaluation(source)}
    print(result["all"]["overall"])
    REPORT.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    cv2.setNumThreads(1)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["detect", "score", "intel"])
    {"detect": detect, "score": score, "intel": lambda: detect("intel-gpu")}[parser.parse_args().step]()
