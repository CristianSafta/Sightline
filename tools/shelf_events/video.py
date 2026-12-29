"""Decode complete, fixed-camera recordings. This module never opens any labels."""

from contextlib import contextmanager
from pathlib import Path

import cv2
import numpy as np

from tools.merl.prepare import require


@contextmanager
def source(path: Path):
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        require(
            cap.isOpened() and [cap.get(i) for i in (3, 4, 5)] == [920, 680, 30],
            "Unexpected video format",
        )
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        require(n > 60, "Video too short")
        yield cap, n
    finally:
        cap.release()


def frames(cap, n, wanted):
    for i in range(1, n + 1):
        require(cap.grab(), "Truncated video")
        if not wanted(i):
            continue
        ok, bgr = cap.retrieve()
        require(ok and bgr.shape == (680, 920, 3) and bgr.dtype == np.uint8, "Invalid frame")
        yield i, bgr
    require(not cap.grab(), "Unexpected extra frames")


def visit_grid(n):
    """12 Hz starting on the first frame. Always include the end. Half-up ties."""
    steps = ((n - 1) * 12 + 15) // 30
    return [1 + (j * (n - 1) + steps // 2) // steps for j in range(steps + 1)]


def luma(bgr):
    """Match the browser's 2x2 block average of an RGB preview, ignoring a partial bottom row."""
    preview = cv2.resize(bgr, (320, 237), interpolation=cv2.INTER_AREA)
    pix = preview[:236].astype(np.uint16)
    sums = pix[0::2, 0::2] + pix[0::2, 1::2] + pix[1::2, 0::2] + pix[1::2, 1::2]
    return ((sums[:, :, 2] + 2 * sums[:, :, 1] + sums[:, :, 0] + 8) // 16).astype(np.uint8)
