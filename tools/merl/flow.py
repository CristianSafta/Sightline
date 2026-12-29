"""Two-way direction check on preselected reach and withdrawal windows only."""

from pathlib import Path

import cv2
import numpy as np


def votes(first, second):
    h, w = first.shape
    mask = np.zeros_like(first)
    mask[round(h * 0.25) : round(h * 0.65), round(w * 0.20) : round(w * 0.95)] = 255
    points = cv2.goodFeaturesToTrack(first, 250, 0.01, 6, mask=mask)
    if points is None:
        return []
    settings = dict(
        winSize=(21, 21),
        maxLevel=3,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01),
    )
    end, status, _ = cv2.calcOpticalFlowPyrLK(first, second, points, None, **settings)
    reverse, status2, _ = cv2.calcOpticalFlowPyrLK(second, first, end, None, **settings)
    consistent = np.linalg.norm(reverse - points, axis=-1) <= 1.5
    dy = end[:, :, 1] - points[:, :, 1]
    keep = (status == 1) & (status2 == 1) & consistent & (np.abs(dy) >= 2)
    return dy[keep].tolist()


def direction(vectors):
    movements = [v for pair in vectors for v in pair]
    velocity = float(np.median(movements)) if movements else None
    if len(movements) < 6 or abs(velocity) < 2:
        label = "unknown"
    else:
        label = "reach" if velocity < 0 else "withdraw"
    return dict(label=label, valid=len(movements), median=velocity, tracks=vectors)


def evaluate(path: Path, n=5):
    if n not in (2, 5):
        raise ValueError("Use two or five frames")
    frames = [
        cv2.cvtColor(cv2.imread(str(path / f"{i}.png")), cv2.COLOR_BGR2GRAY) for i in range(1, n + 1)
    ]
    return direction([votes(a, b) for a, b in zip(frames[:-1], frames[1:], strict=True)])
