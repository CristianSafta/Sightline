"""Locate a product in an RGB query using one marked reference image.

All coordinates are in source pixels. The two finders are independent stateless
baselines for the YCBMultiTrack experiment. Neither infers motion or persistence.
"""

from __future__ import annotations

from typing import NamedTuple

import cv2
import numpy as np


class Prediction(NamedTuple):
    """The point is absent on abstention. Scores are specific to each method."""

    point: tuple[int, int] | None
    score: float


def _check(rgb):
    if not (
        isinstance(rgb, np.ndarray)
        and rgb.ndim == 3
        and rgb.shape[2] == 3
        and rgb.dtype == np.uint8
        and min(rgb.shape[:2]) >= 8
    ):
        raise ValueError("Expected uint8 RGB with both dimensions at least 8 pixels")
    return rgb.shape[:2]


def _box(rgb, patch):
    height, width = _check(rgb)
    if not isinstance(patch, dict) or not all(
        type(patch.get(k)) is int for k in ("left", "top", "w", "h")
    ):
        raise ValueError("Expected a box with integer left, top, w and h")
    x, y, w, h = (patch[k] for k in ("left", "top", "w", "h"))
    if not (x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= width and y + h <= height):
        raise ValueError("Select a non-empty rectangle within the reference")
    return x, y, x + w, y + h


def _overlap(n, size, lo, hi):
    edges = np.linspace(0, size, n + 1)
    return np.maximum(0, np.minimum(hi, edges[1:]) - np.maximum(lo, edges[:-1]))


class ColorFinder:
    """Locate a dominant, saturated print colour with a hue and component-size test.

    Score is the largest cleaned component area divided by the reference
    rectangle area, adjusted for image dimensions. It may exceed one.
    A second object of the same colour can be mistaken for the target.
    """

    radius = 3
    cutoff = 0.20

    def __init__(self, reference_rgb, patch):
        x0, y0, x1, y1 = _box(reference_rgb, patch)
        height, width = reference_rgb.shape[:2]
        self.fraction = (x1 - x0) * (y1 - y0) / (height * width)
        crop = cv2.cvtColor(reference_rgb[y0:y1, x0:x1], cv2.COLOR_RGB2HSV)
        sat, val = np.median(crop[..., 1:], axis=(0, 1))
        self.sat = max(40, round(float(sat) * 0.60))
        self.val = max(20, round(float(val) * 0.50))
        selected = crop[..., 0][(crop[..., 1] >= self.sat) & (crop[..., 2] >= self.val)]
        if selected.size < crop.shape[0] * crop.shape[1] * 0.2:
            raise ValueError("Select a more saturated print")
        hue = int(np.argmax(np.bincount(selected, minlength=180)))
        lo, hi = hue - self.radius, hue + self.radius
        self.bands = [(max(0, lo), min(179, hi))]
        if lo < 0:
            self.bands.append((lo + 180, 179))
        if hi > 179:
            self.bands.append((0, hi - 180))
        self.kernel = np.ones((3, 3), np.uint8)

    def predict(self, rgb):
        height, width = _check(rgb)
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        mask = np.zeros((height, width), dtype=np.uint8)
        for lo, hi in self.bands:
            mask |= cv2.inRange(hsv, (lo, self.sat, self.val), (hi, 255, 255))
        joined = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.kernel)
        clean = cv2.morphologyEx(joined, cv2.MORPH_OPEN, self.kernel)
        count, labels, boxes, _ = cv2.connectedComponentsWithStats(
            clean, connectivity=8, ltype=cv2.CV_32S
        )
        if count == 1:
            return Prediction(None, 0.0)
        index = int(np.argmax(boxes[1:, cv2.CC_STAT_AREA])) + 1
        x, y, w, h, size = map(int, boxes[index])
        score = size / (self.fraction * height * width)
        if score < self.cutoff:
            return Prediction(None, score)
        # A centroid may be outside a curved region. Use a point deep in
        # the component, treating every image edge as an additional boundary.
        component = np.asarray(labels[y : y + h, x : x + w] == index, dtype=np.uint8)
        padded = cv2.copyMakeBorder(component, 1, 1, 1, 1, cv2.BORDER_CONSTANT)
        distance = cv2.distanceTransform(padded, cv2.DIST_L2, 3)[1:-1, 1:-1]
        row, col = divmod(int(np.argmax(distance)), w)
        return Prediction((x + col, y + row), score)


class DinoFinder:
    """Cosine similarity to the DINOv2 patches under a selected print.

    The frozen backbone sees the whole reference. Select its patch features
    by rectangle overlap. The score is the peak cosine in a new image.
    """

    rows = 24
    cols = 32
    cutoff = 0.40
    temperature = 0.08

    def __init__(self, reference_rgb, patch):
        x0, y0, x1, y1 = _box(reference_rgb, patch)
        height, width = reference_rgb.shape[:2]
        import torch
        import torch.nn.functional as F

        from sightline.gaze.model import _weights
        from sightline.gaze.weights import BACKBONE, model_dir

        torch.set_num_threads(min(4, torch.get_num_threads()))
        self.w = _weights(BACKBONE, model_dir())
        pos = self.w["pos_embed"]
        orig = pos[:, 1:].reshape(1, 37, 37, 768).permute(0, 3, 1, 2)
        scaled = F.interpolate(
            orig,
            scale_factor=((self.rows + 0.1) / 37, (self.cols + 0.1) / 37),
            mode="bicubic",
            align_corners=False,
        )
        self.pos = torch.cat((pos[:, :1], scaled.flatten(2).transpose(1, 2)), dim=1)
        # Area weights keep small selections meaningful between patch centres.
        area = np.outer(_overlap(self.rows, height, y0, y1), _overlap(self.cols, width, x0, x1))
        weight = torch.as_tensor(area.ravel() / area.sum(), dtype=torch.float32)
        self.reference = F.normalize(weight @ self._tokens(reference_rgb), dim=0)

    def _tokens(self, rgb):
        import torch
        import torch.nn.functional as F

        from sightline.gaze.model import MEAN, STD, _block, _norm

        w = self.w
        with torch.inference_mode():
            x = torch.from_numpy(np.ascontiguousarray(rgb)).permute(2, 0, 1).float() / 255
            image = F.interpolate(
                ((x - MEAN) / STD).unsqueeze(0),
                size=(self.rows * 14, self.cols * 14),
                mode="bilinear",
                align_corners=False,
                antialias=True,
            )
            patches = F.conv2d(
                image, w["patch_embed.proj.weight"], w["patch_embed.proj.bias"], stride=14
            )
            tokens = torch.cat((w["cls_token"], patches.flatten(2).transpose(1, 2)), dim=1) + self.pos
            for b in range(12):
                tokens = _block(tokens, w, f"blocks.{b}.", heads=12, epsilon=1e-6)
            tokens = _norm(tokens, w, "norm", 1e-6)
            return F.normalize(tokens[0, 1:], dim=1)

    def _scores(self, rgb):
        return (self._tokens(rgb) @ self.reference).numpy().reshape(self.rows, self.cols)

    @classmethod
    def _locate(cls, scores, height, width):
        # Refine a coarse 20-pixel cell on the 640 by 480 source. A local
        # window avoids averaging over separate objects at opposite ends.
        row, col = divmod(int(np.argmax(scores)), cls.cols)
        score = float(scores[row, col])
        if score < cls.cutoff:
            return Prediction(None, score)
        top, left = max(0, row - 1), max(0, col - 1)
        window = scores[top : row + 2, left : col + 2]
        weights = np.exp((window - score) / cls.temperature)
        y, x = np.indices(weights.shape)
        u = left + 0.5 + float((weights * x).sum() / weights.sum())
        v = top + 0.5 + float((weights * y).sum() / weights.sum())
        return Prediction((int(u * width / cls.cols), int(v * height / cls.rows)), score)

    def predict(self, rgb):
        height, width = _check(rgb)
        return self._locate(self._scores(rgb), height, width)
