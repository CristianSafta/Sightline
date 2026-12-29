"""Track one transient operator-selected region within a fixed-camera clip."""

from __future__ import annotations

import cv2
import numpy as np

from sightline.contracts import Box


def grayscale(rgb: np.ndarray) -> np.ndarray:
    """Bound optical-flow work independently of the original camera resolution."""
    h, w = rgb.shape[:2]
    if max(h, w) > 720:
        scale = 720 / max(h, w)
        rgb = cv2.resize(rgb, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def _points(image: np.ndarray, center: np.ndarray, size: np.ndarray) -> np.ndarray | None:
    # Favor internal texture instead of shelf edges at the boundary of the box.
    mask = np.zeros_like(image)
    cv2.ellipse(
        mask, tuple(center.round().astype(int)), tuple((size * 0.39).astype(int)), 0, 0, 360, 255, -1
    )
    return cv2.goodFeaturesToTrack(
        image, maxCorners=50, qualityLevel=0.01, minDistance=max(2, size.min() * 0.055), mask=mask
    )


class HeadTrack:
    """Forward/backward Lucas-Kanade tracking with explicit loss of evidence.

    Fixed size works for a person standing at roughly the same distance from a
    static camera. Do not extrapolate through a missed observation. Try local
    alignment against the last good frame briefly before giving up.
    """

    def __init__(self, first: np.ndarray, head: Box, fps: float):
        self.frame = first
        self.shape = np.array([first.shape[1], first.shape[0]], dtype=np.float32)
        self.size = self.shape * np.subtract(head[2:], head[:2])
        self.center = self.shape * np.array(head[:2]) + self.size * 0.5
        self.max_missed = max(1, round(fps * 1.5))
        self.missed = 0
        self.side = float(self.size.min())

    def _translation(self, current: np.ndarray) -> np.ndarray | None:
        if self.side < 12 or current.shape != self.frame.shape:
            return None
        points = _points(self.frame, self.center, self.size)
        if points is None or len(points) < 4:
            return None
        # A small patch reduces influence from the background on distant heads.
        window = min(25, max(9, int(self.side * 0.27) | 1))
        options = {"winSize": (window, window), "maxLevel": 2}
        tracked, ok1, error = cv2.calcOpticalFlowPyrLK(self.frame, current, points, None, **options)
        back, ok2, _ = cv2.calcOpticalFlowPyrLK(current, self.frame, tracked, None, **options)
        roundtrip = np.linalg.norm((back - points).reshape(-1, 2), axis=1)
        valid = ok1.ravel().astype(bool) & ok2.ravel().astype(bool)
        valid &= (roundtrip < 1.5) & (error.ravel() < 24)
        minimum = max(4, int(np.ceil(len(points) * 0.30)))
        if valid.sum() < minimum:
            return None
        # A turning head moves its visible features by different amounts. Fit a
        # robust similarity transform, then project only the center. Updating
        # the box dimensions on every frame would compound small scale errors.
        motion, inliers = cv2.estimateAffinePartial2D(
            points[valid],
            tracked[valid],
            method=cv2.RANSAC,
            ransacReprojThreshold=max(1.5, self.side * 0.045),
            maxIters=100,
            confidence=0.98,
            refineIters=5,
        )
        if motion is None or inliers.sum() < minimum:
            return None
        rotation_scale = motion[:, :2]
        if not 0.8 <= np.linalg.norm(rotation_scale[:, 0]) <= 1.25:
            return None
        offset = rotation_scale @ self.center + motion[:, 2] - self.center
        if np.linalg.norm(offset / self.size) > 0.65:
            return None
        return offset

    def advance(self, current: np.ndarray) -> Box | None:
        if self.missed >= self.max_missed:
            return None
        shift = self._translation(current)
        if shift is None:
            self.missed += 1
            return None
        center = self.center + shift
        # An exit from view invalidates the track. Do not pick a new subject.
        if (center - self.size * 0.4 < 0).any() or (center + self.size * 0.4 > self.shape).any():
            self.missed = self.max_missed
            return None

        self.frame = current
        self.center = center
        self.missed = 0
        low = np.clip((center - self.size * 0.5) / self.shape, 0, 1)
        high = np.clip((center + self.size * 0.5) / self.shape, 0, 1)
        return float(low[0]), float(low[1]), float(high[0]), float(high[1])
