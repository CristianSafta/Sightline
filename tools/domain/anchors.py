"""Frozen pose-policy comparison. No customer images, API credentials or remote calls."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from hashlib import sha256
from itertools import product
from statistics import median

import cv2 as cv
import numpy as np

from tools.domain import audit, exposures
from tools.domain.audit import ROOT, apply, require, transform
from tools.domain.exposures import EYES, SHIFTS, SIDES, A, B
from tools.domain.portal import ordered, square

OBS = "tools/domain/anchor-observations.json"
OBS_SHA = "b3ef8fccec96f9a0c83b836383ecdfbcbcdacb904ddf44d3028616782a9bf85f"
REPORT = "docs/anchor-results.json"
LOCK = "92c7f7a329bd48cce2a45dd73de31a81e87c207182a87124dc07472054e6f2e3"
METHODS = ("single", "residual", "ratio", "parallel", "point", "pair", "mount")
DOMAIN_A = audit.DOMAIN_FROM_SHELF @ transform(np.eye(3), A)
RELATIVE_B = np.subtract(B, A)
DELTA = np.array([0.0, 0.0, 0.08])
LIMIT = 0.5


def read_locked(root, name, digest):
    raw = (root / name).read_bytes().replace(b"\r\n", b"\n")
    require(sha256(raw).hexdigest() == digest, "Changed " + name)
    return json.loads(raw)


def visible(pose, xyz):
    return (
        np.isfinite(pose).all()
        and np.min(apply(pose, xyz)[:, 2]) > 0
        and (pose[:3, 2] @ pose[:3, 3]) < 0
    )


def project(pose, xyz, k):
    points = apply(pose, xyz) @ k.T
    return points[:, :2] / points[:, 2:]


def rms(pose, xyz, pixels, k):
    if not visible(pose, xyz):
        return np.inf
    diff = project(pose, xyz, k) - pixels
    return float(np.sqrt(np.mean(np.sum(diff * diff, axis=1))))


def centre(pixels):
    """Intersection of opposite diagonals in a perspective image."""
    tl, tr, br, bl = np.column_stack((pixels, np.ones(4)))
    p = np.cross(np.cross(tl, br), np.cross(tr, bl))
    if abs(p[2]) < 1e-9:
        return None
    return p[:2] / p[2]


def ippe(corners, pixels, k):
    try:
        n, rv, t, _ = cv.solvePnPGeneric(
            corners.astype(np.float32), pixels.astype(np.float32), k, None, flags=cv.SOLVEPNP_IPPE_SQUARE
        )
    except cv.error:
        return []
    return [transform(cv.Rodrigues(rv[i])[0], t[i].ravel()) for i in range(n)]


def joint(corners, pixels, k):
    try:
        ok, r, t = cv.solvePnP(corners, pixels, k, None, flags=cv.SOLVEPNP_SQPNP)
        if not ok:
            return None
        r, t = cv.solvePnPRefineLM(corners, pixels, k, None, r, t)
        return transform(cv.Rodrigues(r)[0], t.ravel())
    except cv.error:
        return None


def constrained(corners, pixels, k, cv_from_shelf, offset):
    """Only an externally measured standoff and parallelism. No known X, Y or yaw."""
    shelf_from_cv = np.linalg.inv(cv_from_shelf)
    origin = shelf_from_cv[:3, 3]
    rays = np.column_stack((pixels, np.ones(4))) @ np.linalg.inv(k).T @ shelf_from_cv[:3, :3].T
    if np.any(np.abs(rays[:, 2]) < 1e-9):
        return None
    distances = (offset - origin[2]) / rays[:, 2]
    if np.min(distances) <= 0:
        return None
    hit = origin + rays * distances[:, None]
    mean = np.mean(hit, axis=0)
    centred = hit - mean
    u, _, vh = np.linalg.svd(centred[:, :2].T @ corners[:, :2])
    rot = np.eye(3)
    rot[:2, :2] = u @ np.diag([1.0, np.linalg.det(u @ vh)]) @ vh
    return cv_from_shelf @ transform(rot, mean)


def observation(pixels, label, record):
    if pixels is None or label in record["clipped"]:
        return None
    quad = np.array(pixels, dtype=float)
    return quad if ordered(quad.astype(np.float32)) else None


def register(shelf, pair, side, k, *, relative=RELATIVE_B, offset=0.04, anchor=DOMAIN_A):
    """Infer store_from_shelf. The five answer points enter only after this returns."""
    out = {}
    pose = shelf["pose"]
    if shelf["clipped"] or shelf["duplicates"] or not pose or not (0 <= pose["rms_px"] <= LIMIT):
        return out
    cv_from_shelf = audit.CV_FROM_GL @ np.linalg.inv(audit.camera_in_shelf(pose))
    if not visible(cv_from_shelf, np.array(list(exposures.SHELF_MARKS.values()))):
        return out
    tl, tr, br, bl = pair["quads"]
    if tr is not None or bl is not None or pair["duplicates"]:
        return out
    pa = observation(tl, "TL", pair)
    pb = observation(br, "BR", pair)
    if pa is None:
        return out
    ca = square(side)

    def store(obs):
        return anchor @ np.linalg.inv(obs) @ cv_from_shelf

    choices = ippe(ca, pa, k)
    if choices and visible(choices[0], ca):
        first = choices[0]
        fit = store(first)
        out["single"] = fit
        err = rms(first, ca, pa, k)
        if err <= LIMIT:
            out["residual"] = fit
            if len(choices) == 2 and visible(choices[1], ca):
                other = rms(choices[1], ca, pa, k)
                if np.isfinite(other) and other > 0 and err / other <= 0.2:
                    out["ratio"] = fit
            if first[:3, 2] @ cv_from_shelf[:3, 2] >= np.cos(np.deg2rad(5)):
                out["parallel"] = fit
            if pb is not None and visible(first, relative[None, :]):
                p = centre(pb)
                if p is not None and np.linalg.norm(project(first, relative[None, :], k)[0] - p) <= 2:
                    out["point"] = fit
    if pb is not None:
        corners = np.vstack((ca, square(160) + relative))
        pixels = np.vstack((pa, pb))
        candidate = joint(corners, pixels, k)
        if candidate is not None and rms(candidate, corners, pixels, k) <= LIMIT:
            out["pair"] = store(candidate)
    mounted = constrained(ca, pa, k, cv_from_shelf, offset)
    if mounted is not None and rms(mounted, ca, pa, k) <= LIMIT:
        out["mount"] = store(mounted)
    return out


def errors(poses):
    result = {}
    for method, matrix in poses.items():
        delta = apply(matrix, audit.SHELF) - audit.DOMAIN
        mm = 1000 * float(np.linalg.norm(delta, axis=1).max())
        require(np.isfinite(mm), "Nonfinite result")
        result[method] = mm
    return result


def trials(data):
    require(data["protocol"] == exposures.PROTOCOL and data["sides_mm"] == list(SIDES), "Wrong trial")
    for j, ((eye, phase), capture) in enumerate(
        zip(product(EYES, SHIFTS), data["observations"], strict=True)
    ):
        require(capture["phase_px"] == list(phase) and capture["eye_m"] == list(eye), "Wrong camera")
        k = audit.K.copy()
        k[:2, 2] += phase
        for side, pair in zip(SIDES, capture["pairs"], strict=True):
            args = (capture["shelf"], pair, side, k)
            normal = register(*args)
            shifted = register(*args, relative=RELATIVE_B + DELTA)
            common = register(*args, anchor=DOMAIN_A @ transform(np.eye(3), DELTA))
            wrong = register(*args, offset=0.08)
            require(normal.keys() == common.keys(), "Common shift affected acceptance")
            yield dict(
                camera=j // len(SHIFTS),
                size_mm=side,
                nominal=errors(normal),
                b_only=errors(shifted),
                both=errors(common),
                bad_offset=errors(wrong),
            )


def summary(rows, scenario, method):
    values = [(row["camera"], row[scenario][method]) for row in rows if method in row[scenario]]
    mm = [score for _, score in values]
    ans = {
        "attempted": len(rows),
        "accepted": len(values),
        "withheld": len(rows) - len(values),
        "useful": sum(x <= 15 for x in mm),
        "miss": sum(x > 15 for x in mm),
        "over_50": sum(x > 50 for x in mm),
        "over_1000": sum(x > 1000 for x in mm),
        "cameras_over_50": len({cam for cam, err in values if err > 50}),
        "median_mm": round(median(mm), 5) if values else None,
        "max_mm": round(max(mm), 5) if values else None,
    }
    ans["pass"] = ans["useful"] >= 0.8 * len(rows) and ans["over_50"] == 0
    return ans


def compile_report(data):
    rows = list(trials(data))
    scans = data["observations"]

    def summarize(view, scenario="nominal"):
        return {key: summary(view, scenario, key) for key in METHODS}

    count = Counter("ok" if x["shelf"]["pose"] else x["shelf"]["reason"] for x in scans)
    by_size = {str(size): summarize([row for row in rows if row["size_mm"] == size]) for size in SIDES}
    base = summarize(rows)
    a, b = base["residual"], base["pair"]
    return dict(
        schema="sightline-anchor/1",
        synthetic=True,
        protocol=exposures.PROTOCOL,
        observations_sha256=OBS_SHA,
        cameras=len(EYES),
        trials=len(rows),
        shelf_scans=dict(count),
        shelf_clipped=sum(bool(s["shelf"]["clipped"]) for s in scans),
        shelf_rms_over_limit=sum(
            s["shelf"]["pose"] is not None and s["shelf"]["pose"]["rms_px"] > LIMIT for s in scans
        ),
        missing_a=sum(not p["quads"][0] for s in scans for p in s["pairs"]),
        missing_b=sum(not p["quads"][2] for s in scans for p in s["pairs"]),
        clipped_pair=sum(bool(p["clipped"]) for s in scans for p in s["pairs"]),
        direction_met=b["useful"] > a["useful"] and b["over_50"] < a["over_50"],
        nominal=base,
        by_size=by_size,
        b_only=summarize(rows, "b_only"),
        both=summarize(rows, "both"),
        bad_offset=summary(rows, "bad_offset", "mount"),
    )


def verify(root=ROOT, *, rerun=False):
    exposures.protocol(root)
    data = read_locked(root, OBS, OBS_SHA)
    if rerun:
        require(audit.equivalent(exposures.capture(root), data), "Marker observations changed")
    saved = read_locked(root, REPORT, LOCK)
    require(audit.equivalent(compile_report(data), saved), "Anchor replay mismatch")
    return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    s = verify(rerun=args.rerun)
    for method, d in s["nominal"].items():
        print(method, d)


if __name__ == "__main__":
    main()
