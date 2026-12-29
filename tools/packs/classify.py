"""Frozen DINOv2 carton classifier for lists missing one same-family variant."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from numbers import Integral
from pathlib import Path

import numpy as np
from PIL import Image

FAMILIES = ((30, 31, 32, 33), (34, 35, 36, 37), (38, 39, 40, 41), (53, 54, 55))
MIN_GAP = 0.35
_OPTIONS = {k: tuple(i for i in family if i != k) for family in FAMILIES for k in family}


@dataclass(frozen=True, slots=True)
class Prediction:
    """A forced choice even on deferral. Scores follow the ascending candidate IDs."""

    guess: int
    gap: float
    accept: bool
    candidates: tuple[int, ...]
    scores: tuple[float, ...]


def _rank(candidates: tuple[int, ...], scores: np.ndarray) -> Prediction:
    first, second = np.argsort(-scores, kind="stable")[:2]
    gap = float(scores[first] - scores[second])
    return Prediction(candidates[first], gap, gap >= MIN_GAP, candidates, tuple(map(float, scores)))


# Fixed-point reciprocals reproduce OpenCV's 8-bit RGB-to-HSV bin boundaries.
_H_DIV = np.r_[0, np.rint((30 << 12) / np.arange(1, 256))].astype(np.int32)
_S_DIV = np.r_[0, np.rint((255 << 12) / np.arange(1, 256))].astype(np.int32)


def _color(path: str | Path) -> np.ndarray:
    with Image.open(path) as image:
        if min(image.size) < 2:
            raise ValueError("Photo too small for center crop")
        r, g, b = np.asarray(image.convert("RGB"), dtype=np.int32).transpose(2, 0, 1)
    v = np.maximum(np.maximum(r, g), b)
    delta = v - np.minimum(np.minimum(r, g), b)
    sector = np.where(v == r, g - b, np.where(v == g, b - r + 2 * delta, r - g + 4 * delta))
    hue = ((sector * _H_DIV[delta] + 2048) >> 12) % 180
    saturation = (delta * _S_DIV[v] + 2048) >> 12
    bins = (hue // 15 * 4 + saturation // 64) * 2 + v // 128
    height, width = bins.shape
    center = bins[height // 4 : 3 * height // 4, width // 4 : 3 * width // 4]
    parts = []
    for region in (center, bins):
        counts = np.bincount(region.ravel(), minlength=96).astype(np.float32)
        parts.append(np.sqrt(counts / counts.sum()))
    result = np.concatenate(parts).astype(np.float64)
    return result / np.linalg.norm(result)


def _features(paths: Sequence[str | Path], cls: np.ndarray, color: bool) -> np.ndarray:
    x = np.asarray(cls, dtype=np.float64)
    if x.ndim == 3 and x.shape[1] == 2:
        x = x[:, 0]
    if x.ndim != 2 or len(x) != len(paths) or not len(x) or not x.shape[1]:
        raise ValueError("Expected one CLS vector per photo")
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms == 0).any():
        raise ValueError("CLS vectors must be finite and nonzero")
    x = x / norms
    if color:
        x = np.column_stack((x, 0.25 * np.stack([_color(p) for p in paths])))
    return x


def _fit(x: np.ndarray, y: np.ndarray, candidates: tuple[int, ...]):
    # Independent ridge outputs let us solve only the listed columns. Other families
    # still contribute training rows with zero targets for each listed column.
    target = (y[:, None] == candidates).astype(np.float64)
    prior = target.mean(axis=0)
    if (prior == 0).any():
        raise ValueError("Missing training examples for a listed variant")
    mean = x.mean(axis=0)
    a = x - mean
    weights = a.T @ np.linalg.solve(a @ a.T + 0.1 * np.eye(len(a)), target - prior)
    return mean, weights, prior


class Classifier:
    """Cache one training-only fit per omitted ID."""

    def __init__(self, x: np.ndarray, y: np.ndarray, color: bool):
        self._x = x
        self._y = y
        self._color = color
        self._fits = {}

    def predict(
        self,
        paths: Sequence[str | Path],
        cls: np.ndarray,
        withheld: int | Iterable[int],
    ) -> list[Prediction]:
        """Use a single omitted fine ID for the batch, or one per photo in order."""
        hidden = [withheld] * len(paths) if isinstance(withheld, Integral) else list(withheld)
        if len(hidden) != len(paths) or any(
            not isinstance(k, Integral) or k not in _OPTIONS for k in hidden
        ):
            raise ValueError("Expected one eligible omitted ID per photo")
        z = _features(paths, cls, self._color)
        if z.shape[1] != self._x.shape[1]:
            raise ValueError("CLS width differs from training")
        output = []
        for row, k in zip(z, hidden, strict=True):
            options = _OPTIONS[k]
            if k not in self._fits:
                keep = self._y != k
                self._fits[k] = _fit(self._x[keep], self._y[keep], options)
            mean, weights, prior = self._fits[k]
            output.append(_rank(options, (row - mean) @ weights + prior))
        return output


def build(
    train_paths: Sequence[str | Path],
    train_cls: np.ndarray,
    labels: Sequence[int],
    *,
    color: bool = True,
) -> Classifier:
    """Use original photo paths, CLS or embed.py features, and fine IDs 28–58.

    Append 0.25 times a unit color vector to unit CLS. Compute 12×4×2 HSV
    histograms over [0,180) × [0,256) × [0,256) on the center half of each
    dimension and the full photo. Normalize each by count, take square roots,
    concatenate and L2-normalize. For each omission, remove its rows before
    centering features and one-hot targets. Ridge uses summed squared error,
    penalty 0.1, and an unpenalized intercept. No path is opened with color=False.
    """
    y = np.array(labels)
    if y.shape != (len(train_paths),) or y.dtype.kind not in "iu" or ((y < 28) | (y > 58)).any():
        raise ValueError("Expected one package fine ID per training photo")
    return Classifier(_features(train_paths, train_cls, color), y, color)
