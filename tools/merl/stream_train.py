"""Rebuild the private CPU reach model and aggregate development sweep from native videos.

Run with python -m tools.merl.stream_train. The only additional dependency
is SciPy for the original MATLAB annotations. No descriptor cache is used.
"""

import argparse
import json
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

import cv2
import numpy as np

from tools.merl import stream_trigger as st
from tools.merl.prepare import BASE, open_data

DEVELOPMENT = tuple(range(1, 9))
OUTPUT = BASE / "continuous" / "dev"
MODEL_SHA256 = "9326b383c8f16c2fea450ea01fce9fee5b0138de694a74dc0de59102105e0979"


class Session(NamedTuple):
    frames: int
    events: tuple[tuple[int, int], ...]
    features: np.ndarray
    targets: np.ndarray


def extract(path: Path, reaches) -> Session:
    """Read native frames sequentially. Reset the detector descriptor for each recording."""
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        if not cap.isOpened() or (cap.get(3), cap.get(4), cap.get(5)) != (920, 680, 30):
            raise ValueError("Expected a native 920 x 680, 30 Hz development video")
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        events = tuple(sorted((int(a), int(b)) for a, b in reaches))
        if n < 18 or any(not 1 <= a <= b <= n for a, b in events):
            raise ValueError("Check development video length and label clock")
        descriptor = st.Descriptor()
        rows = []
        for frame in range(1, n + 1):
            if not cap.grab():
                raise ValueError("Truncated development video")
            if frame % 3 == 0:
                ok, bgr = cap.retrieve()
                if not ok:
                    raise ValueError("Development frame decode failed")
                rows.append(descriptor.push(bgr))
        if cap.grab():
            raise ValueError("Unexpected extra development frames")
    finally:
        cap.release()
    return Session(n, events, np.stack(rows), st.targets(np.arange(3, n + 1, 3), events))


def training_set(source: Path):
    """Only first sessions in the fixed development partition are opened."""
    sessions = []
    for subject, labels in open_data(source, subjects=DEVELOPMENT):
        sessions.append(extract(source / f"{subject}_1_crop.mp4", labels[0]))
    if len(sessions) != len(DEVELOPMENT):
        raise ValueError("Incomplete development set")
    return sessions


def train(sessions):
    x = np.vstack([s.features for s in sessions])
    y = np.concatenate([s.targets for s in sessions])
    return st.fit(x, y)


def held_out_votes(sessions):
    """Every development candidate comes from a fit excluding that recording's person."""
    for i, session in enumerate(sessions):
        model = train(sessions[:i] + sessions[i + 1 :])
        yield st.votes(model, session.features)


def match(events, alerts, threshold):
    """Return the delay for each credited event. Every extra alert is a false alarm."""
    delays = {}
    emitted = 0
    for alert in alerts:
        if alert.score < threshold:
            continue
        emitted += 1
        choices = (
            (end, start, k)
            for k, (start, end) in enumerate(events)
            if start <= alert.frame <= end and k not in delays
        )
        best = min(choices, default=None)
        if best is not None:
            _, start, k = best
            delays[k] = alert.frame - start
    return delays, emitted - len(delays)


def summarize(groups, threshold):
    tp = fp = fn = short = short_tp = 0
    delays = []
    for events, alerts in groups:
        hits, false = match(events, alerts, threshold)
        tp += len(hits)
        fp += false
        fn += len(events) - len(hits)
        delays.extend(hits.values())
        for i, (start, end) in enumerate(events):
            if end - start + 1 < 21:
                short += 1
                short_tp += i in hits
    return dict(
        threshold=threshold,
        tp=tp,
        fp=fp,
        fn=fn,
        alerts=tp + fp,
        short=short,
        short_tp=short_tp,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / (tp + fn) if tp + fn else None,
        f1=2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
        median_delay_s=float(np.median(delays)) / 30 if delays else None,
        p90_delay_s=float(np.percentile(delays, 90)) / 30 if delays else None,
    )


def sweep(sessions, predictions, horizon=None):
    """Generate candidates once per recording. Re-match after each CPU veto."""
    groups = []
    frames = dropped = 0
    for session, counts in zip(sessions, predictions, strict=True):
        if len(counts) != session.frames // 3:
            raise ValueError("Wrong number of development ticks")
        n = session.frames if horizon is None else min(session.frames, horizon)
        events = [(a, min(b, a + 29, n)) for a, b in session.events if a <= n]
        trigger = st.Trigger()
        alerts = [v for count in counts[: n // 3] if (v := trigger.push(count)) is not None]
        groups.append((events, alerts))
        frames += n
        dropped += trigger.dropped
    return dict(
        frames=frames,
        dropped=dropped,
        frontier=[summarize(groups, threshold) for threshold in st.THRESHOLDS],
    )


def rank(row):
    """Use exact fractions so the tie breaks never depend on floating-point rounding."""
    tp, fp, fn = row["tp"], row["fp"], row["fn"]
    return Fraction(2 * tp, 2 * tp + fp + fn), Fraction(tp, tp + fn), row["threshold"]


def development(sessions, predictions):
    full = sweep(sessions, predictions)
    winner = max(full["frontier"], key=rank)
    if winner["threshold"] != st.STRICT_VOTES:
        raise ValueError("Development optimum differs from the fixed strict threshold")
    return dict(
        schema="sightline-stream-development/1",
        model_sha256=MODEL_SHA256,
        sessions=len(sessions),
        ticks=sum(s.frames // 3 for s in sessions),
        training="leave-one-person-out development, first session",
        gate_votes=st.GATE_VOTES,
        strict_votes=st.STRICT_VOTES,
        strict_rule="Maximize pooled full-session F1, then recall, then higher inclusive threshold",
        full=full,
        first_minute=sweep(sessions, predictions, horizon=1800),
    )


def save(output: Path, model_bytes: bytes, report: dict):
    """Accept byte-identical repeats. Check both destinations before creating either."""
    payloads = {
        output / "model.xml": model_bytes,
        output / "development.json": json.dumps(report, indent=2, allow_nan=False).encode() + b"\n",
    }
    for path, content in payloads.items():
        if path.exists() and path.read_bytes() != content:
            raise FileExistsError(f"Refusing to replace a different {path.name}")
    for path, content in payloads.items():
        if not path.exists():
            with path.open("xb") as f:
                f.write(content)


def rebuild(source=BASE, output=OUTPUT):
    cv2.setNumThreads(1)
    sessions = training_set(source)
    predictions = list(held_out_votes(sessions))
    report = development(sessions, predictions)
    final = train(sessions)
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        path = Path(temp) / "model.xml"
        final.save(str(path))
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != MODEL_SHA256:
            raise ValueError("Unexpected forest SHA-256. Check source, OpenCV and NumPy versions.")
        loaded = cv2.ml.RTrees_load(str(path))
        for s in sessions:
            if not np.array_equal(st.votes(final, s.features), st.votes(loaded, s.features)):
                raise ValueError("Reloaded model differs")
    save(output, raw, report)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=BASE)
    p.add_argument("--output", type=Path, default=OUTPUT)
    args = p.parse_args()
    report = rebuild(args.source, args.output)
    rows = report["full"]["frontier"]
    best = max(rows, key=rank)
    ties = sum(rank(r)[0] == rank(best)[0] for r in rows)
    print("Model SHA-256", report["model_sha256"])
    print(f"Best threshold {best['threshold']}/96, F1 {best['f1']:.6f}, thresholds at maximum {ties}")
    print(f"True {best['tp']}, false {best['fp']}, missed {best['fn']}")


if __name__ == "__main__":
    main()
