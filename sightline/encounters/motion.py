"""Check whether two sample positions are likely to mean the same thing.

Look for a shared transform across widely separated image features. This is
a warning about comparing positions, never a basis for moving a gaze point.
"""

import cv2
import numpy as np


class CameraCheck:
    def __init__(self) -> None:
        self._extractor = cv2.ORB_create(nfeatures=900, fastThreshold=12, edgeThreshold=15)
        self._reference: tuple[np.ndarray, np.ndarray] | None = None
        self._shifts = 0
        self._stable = 0
        self._misses = 0
        self._longest_gap = 0

    @property
    def moved(self) -> bool | None:
        # A single frame can match a moving product or a row of similar packages.
        if self._shifts >= 2:
            return True
        # Three consecutive samples lost after the first reference can mask a cut.
        # Matches elsewhere cannot establish that the whole view stayed fixed.
        if self._shifts == 0 and self._stable >= 6 and self._longest_gap < 3:
            return False
        return None

    def observe(self, rgb: np.ndarray) -> None:
        if self.moved:
            return
        had_reference = self._reference is not None
        shift = self._register(rgb)
        if not had_reference:
            return
        if shift is None:
            self._misses += 1
            self._longest_gap = max(self._longest_gap, self._misses)
            return
        self._misses = 0
        if shift:
            self._shifts += 1
        else:
            self._stable += 1

    def _register(self, rgb: np.ndarray) -> bool | None:
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        scale = min(1.0, 480 / max(gray.shape))
        if scale < 1:
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        keypoints, descriptors = self._extractor.detectAndCompute(gray, None)
        if len(keypoints) < 28:
            return
        points = np.float32([p.pt for p in keypoints])
        if self._reference is None:
            self._reference = (points, descriptors)
            return

        before, original = self._reference
        pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(original, descriptors, k=2)
        good = [m for m, n in pairs if m.distance < 0.78 * n.distance]
        if len(good) < 28:
            return
        src = before[[m.queryIdx for m in good]]
        dst = points[[m.trainIdx for m in good]]
        transform, mask = cv2.estimateAffinePartial2D(src, dst, ransacReprojThreshold=2.5)
        if transform is None:
            return
        inliers = src[mask.ravel().astype(bool)]
        if len(inliers) < max(28, 0.40 * len(good)):
            return
        height, width = gray.shape
        span = np.ptp(inliers, axis=0) / (width, height)
        if span.min() < 0.15 or span.max() < 0.40:
            return
        corners = np.float32([(0, 0), (width, 0), (0, height), (width, height)])
        offset = corners @ transform[:, :2].T + transform[:, 2] - corners
        return bool(np.linalg.norm(offset / (width, height), axis=1).max() > 0.04)
