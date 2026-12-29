"""Inspect both IPPE solutions for the worst low-residual single-tag example after scoring."""

from __future__ import annotations

import json

import cv2 as cv
import numpy as np

from tools.metric.challenge import verify_study
from tools.metric.plan import ROOT, read_text_bytes, require


def angle(a, b):
    # Cross-check the trace calculation by using the Rodrigues rotation vector.
    return float(np.degrees(np.linalg.norm(cv.Rodrigues(a @ b.T)[0])))


def candidates(camera, frame, tag):
    fx, fy, cx, cy = camera["fx_fy_cx_cy"]
    k = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1]], dtype=float)
    corners = next(t[1:] for t in frame["tags"] if t[0] == tag)
    xy = np.asarray(corners, dtype=float).reshape(4, 2)
    pixels = cv.undistortPoints(xy, k, np.array(camera["distortion"]), P=k).reshape(4, 2)
    square = np.array([[-0.5, -0.5, 0], [0.5, -0.5, 0], [0.5, 0.5, 0], [-0.5, 0.5, 0]])
    count, rv, tv, _ = cv.solvePnPGeneric(square, pixels, k, None, flags=cv.SOLVEPNP_IPPE)
    require(count == 2, "Expected two IPPE solutions for the selected example")
    rotations, residuals = [], []
    for r, t in zip(rv, tv, strict=True):
        rotation = cv.Rodrigues(r)[0]
        require(np.min((square @ rotation.T + t.ravel())[:, 2]) > 0, "Candidate behind camera")
        rotations.append(rotation)
        projection = cv.projectPoints(square, r, t, k, None)[0].reshape(4, 2)
        residuals.append(round(float(np.linalg.norm(projection - pixels, axis=1).max()), 3))
    details = {
        "frame": frame["frame"],
        "id": tag,
        "max_residual_px": residuals,
        "candidate_separation_deg": round(angle(*rotations), 3),
    }
    return details, rotations


def inspect(root=ROOT):
    report = verify_study(root)
    panel = "small_workcell/camera1"
    case = report["panels"][panel]["largest_single_disagreement_under_one_pixel"]
    observations = json.loads(read_text_bytes(root / "tools/metric/observations.json"))
    run = observations["panels"][panel][case["rig"]]
    details, solutions, encoders = [], [], []
    for i, ids in zip(case["frames"], case["single"]["ids"], strict=True):
        frame = next(p for p in run["photos"] if p["frame"] == i)
        entry, rotations = candidates(run["camera"], frame, ids[0])
        details.append(entry)
        solutions.append(rotations)
        encoders.append(np.array(frame["rotation"]))
    angles = [[round(angle(a, b), 3) for b in solutions[1]] for a in solutions[0]]
    require(angles[0][0] == case["single"]["visual_deg"], "IPPE first solution changed")
    require(round(angle(*encoders), 3) == case["encoder_deg"], "Encoder reference changed")
    return {
        "panel": panel,
        "rig": case["rig"],
        "encoder_deg": case["encoder_deg"],
        "frames": details,
        "rotation_deg_by_candidate": angles,
    }


if __name__ == "__main__":
    print(json.dumps(inspect(), allow_nan=False, indent=2))
