"""Image-only estimates. The robot encoder never enters point selection or pose fitting."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import cv2 as cv
import numpy as np

BOARD = np.array(
    [(0, 0), (2, 0), (4, 0), (1, 1), (3, 1), (0, 2), (2, 2), (4, 2), (1, 3), (3, 3)], dtype=np.int32
)
SQUARE = np.array([(0, 0), (1, 0), (1, 1), (0, 1)])
FIXED = (0, 2, 5, 7)
RULES = ("single", "fixed", "spread")


def spread_order():
    """Rank known target layouts without inspecting any image or encoder reading."""
    options = []
    for ids in combinations(range(len(BOARD)), 4):
        hull = cv.convexHull(BOARD[list(ids)])
        if len(hull) == 4:
            options.append((-cv.contourArea(hull), ids))
    return tuple(ids for _, ids in sorted(options))


SPREAD = spread_order()


@dataclass(frozen=True)
class Estimate:
    status: str
    ids: tuple[int, ...] = ()
    rotation: np.ndarray | None = None
    residual_px: float | None = None


def rotation_angle(a, b):
    cosine = (np.trace(a.T @ b) - 1) / 2
    return float(np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0))))


def centre(corners):
    """Diagonal intersection is invariant under a projective camera. An average is not."""
    a, b, c, d = np.column_stack((corners, np.ones(4)))
    p = np.cross(np.cross(a, c), np.cross(b, d))
    if abs(p[2]) <= 1e-15:
        return np.full(2, np.nan)
    return p[:2] / p[2]


def fit(ids, planar_points, rays, focal):
    """Same planar IPPE solver and four correspondences for all three rules."""
    points = np.zeros((4, 3))
    points[:, :2] = planar_points - planar_points.mean(axis=0)
    if not np.isfinite(rays).all():
        return Estimate("solve", ids)
    try:
        ok, rv, t = cv.solvePnP(points, rays, np.eye(3), None, flags=cv.SOLVEPNP_IPPE)
    except cv.error:
        return Estimate("solve", ids)
    if not ok or not np.isfinite(rv).all() or not np.isfinite(t).all():
        return Estimate("solve", ids)
    rotation = cv.Rodrigues(rv)[0]
    camera_points = points @ rotation.T + t.ravel()
    if not np.isfinite(camera_points).all() or np.any(camera_points[:, 2] <= 0):
        return Estimate("solve", ids)
    predicted = camera_points[:, :2] / camera_points[:, 2:]
    residual = float(np.linalg.norm((predicted - rays) * focal, axis=1).max())
    if not np.isfinite(residual):
        return Estimate("solve", ids)
    return Estimate("ok", ids, rotation, residual)


def estimate(tags, camera):
    """Use exactly the same decoded set for every method, even on empty or invalid images."""
    fx, fy, cx, cy = camera["fx_fy_cx_cy"]
    intrinsic = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1]], dtype=float)
    distortion = np.asarray(camera["distortion"], dtype=float)
    focal = np.array([fx, fy])
    areas, rays = {}, {}
    for i, *values in tags:
        if not 0 <= i < len(BOARD):
            continue
        xy = np.asarray(values, dtype=float).reshape(4, 2)
        contour = xy.astype(np.float32)
        area = cv.contourArea(contour, oriented=True)
        if (
            i in areas
            or not np.all((0 <= xy) & (xy < camera["size"]))
            or not cv.isContourConvex(contour)
            or area <= 0
        ):
            return dict.fromkeys(RULES, Estimate("invalid"))
        areas[i] = area
        rays[i] = cv.undistortPoints(xy, intrinsic, distortion).reshape(4, 2)
    result = dict.fromkeys(RULES, Estimate("missing"))
    if not areas:
        return result
    best = min(areas, key=lambda i: (-areas[i], i))
    result["single"] = fit((best,), SQUARE, rays[best], focal)
    for rule, layouts in (("fixed", (FIXED,)), ("spread", SPREAD)):
        ids = next((ids for ids in layouts if rays.keys() >= set(ids)), None)
        if ids:
            projected = np.stack([centre(rays[i]) for i in ids])
            result[rule] = fit(ids, BOARD[list(ids)], projected, focal)
    return result
