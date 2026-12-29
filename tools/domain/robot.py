"""Compare the deployed Auki WASM with robot-encoder rotation changes on METRIC."""

from __future__ import annotations

import argparse
import json
import subprocess
from collections import Counter
from hashlib import sha256
from itertools import combinations

import cv2 as cv
import numpy as np

from tools.domain import audit
from tools.domain.audit import ROOT, apply, require
from tools.domain.exposures import encode
from tools.metric import challenge
from tools.metric.geometry import BOARD, centre, rotation_angle
from tools.metric.plan import PANELS, RIGS, VISIBLE, pairs, read_text_bytes

PROTOCOL = "eb662ee309ada7a2b438b528e9ed1606c49a4130088d133aaed9b294bf520734"
LOCK = "caa8ece21873431b67d3b4897a27f306a92bd050701db3dd7eb3bfcff50da85a"
LEDGER = "tools/domain/robot-poses.json"
RESULT = "docs/robot-results.json"
METRICS = "tools/metric/"
RULES = ("single", "fixed", "rectangle")
PANELS_BY_SET = {"scheduled": PANELS, "followup": VISIBLE}
DEMO = ("scheduled", "small_workcell/camera1", "LiDARL515")
EXAMPLES = (12, 157)
FIXED = (0, 2, 7, 5)


def rectangles():
    names = {tuple(xy): i for i, xy in enumerate(BOARD)}
    result = []
    for (x, y), (u, v) in combinations(names, 2):
        if x >= u or y >= v or (x, v) not in names or (u, y) not in names:
            continue
        ids = tuple(names[p] for p in ((x, y), (u, y), (u, v), (x, v)))
        result.append((-int((u - x) * (v - y)), ids))
    return tuple(ids for _, ids in sorted(result))


RECTANGLES = rectangles()


def observations(camera, tags):
    fx, fy, cx, cy = camera["fx_fy_cx_cy"]
    intr = np.array([[fx, 0, cx], [0, fy, cy], [0, 0, 1.0]])
    distortion = np.array(camera["distortion"])
    areas = {}
    raw = {}
    points = {}
    for i, *values in tags:
        if not 0 <= i < len(BOARD):
            continue
        quad = np.array(values, dtype=np.float64).reshape(4, 2)
        contour = quad.astype(np.float32)
        area = cv.contourArea(contour, oriented=True)
        if (
            i in points
            or not np.all((quad >= 0) & (quad < camera["size"]))
            or not cv.isContourConvex(contour)
            or area <= 0
        ):
            return {}
        pixels = cv.undistortPoints(quad, intr, distortion, P=intr).reshape(4, 2)
        if not np.isfinite(pixels).all():
            return {}
        areas[i] = area
        raw[i] = quad
        points[i] = pixels
    if not areas:
        return {}
    best = min(areas, key=lambda i: (-areas[i], i))

    def case(ids):
        if len(ids) == 1:
            xy = points[ids[0]]
            w, h = 1, 1
        else:
            xy = np.stack([centre(points[i]) for i in ids])
            w, h = map(int, BOARD[ids[2]] - BOARD[ids[0]])
        require(np.isfinite(xy).all(), "Undefined marker centre")
        data = dict(width=w, height=h, fx=fx, fy=fy, cx=cx, cy=cy, pixels=xy.tolist())
        return {"ids": list(ids), "input": data, "quads_px": [raw[i].tolist() for i in ids]}

    cases = {"single": case((best,))}
    if set(FIXED) <= points.keys():
        cases["fixed"] = case(FIXED)
    available = next((ids for ids in RECTANGLES if set(ids) <= points.keys()), None)
    if available:
        cases["rectangle"] = case(available)
    return cases


def collect(root):
    require(
        sha256(read_text_bytes(root / "docs/robot-protocol.md")).hexdigest() == PROTOCOL,
        "Changed robot plan",
    )
    rows = {}
    for dataset, panels in PANELS_BY_SET.items():
        raw = read_text_bytes(
            root / METRICS / (("visible-" if dataset == "followup" else "") + "observations.json")
        )
        expected = challenge.OBSERVATIONS if dataset == "scheduled" else challenge.VISIBLE_OBSERVATIONS
        require(sha256(raw).hexdigest() == expected, "Changed METRIC data")
        data = json.loads(raw)
        for panel in panels:
            for rig in RIGS:
                run = data["panels"][panel][rig]
                require([p["frame"] for p in run["photos"]] == list(panels[panel]), "Wrong schedule")
                for f in run["photos"]:
                    key = (dataset, panel, rig, f["frame"])
                    rows[key] = (observations(run["camera"], f["tags"]), f)
    require(len(rows) == 588, "Missing robot photos")
    return rows


def inputs(rows):
    return [item["input"] for obs, _ in rows.values() for item in obs.values()]


def run(root, requests):
    proc = subprocess.run(
        ["node", "tools/domain/robot.mjs"],
        cwd=root,
        input=encode(requests),
        capture_output=True,
        timeout=120,
        check=True,
    )
    return json.loads(proc.stdout)


def rotations(case, pose):
    """Independently project the four points to catch camera-basis or ordering mistakes."""
    inp = case["input"]
    w, h = inp["width"], inp["height"]
    camera = audit.camera_in_shelf({"rotation_xyzw": pose["rotation"], "position_m": pose["position"]})
    xyz = np.array([[0, h, 0], [w, h, 0], [w, 0, 0], [0, 0, 0]], dtype=float)
    cv_points = apply(audit.CV_FROM_GL @ np.linalg.inv(camera), xyz)
    require(cv_points[:, 2].min() > 0 and camera[2, 3] > 0, "Unexpected depth")
    xy = cv_points[:, :2] / cv_points[:, 2:]
    residual = xy * [inp["fx"], inp["fy"]] + [inp["cx"], inp["cy"]] - inp["pixels"]
    measured = np.sqrt(np.mean(np.sum(residual**2, axis=1)))
    require(abs(measured - pose["rms"]) < 1e-6, "Camera pixel mismatch")
    return camera[:3, :3]


def contrast(first, last, rule):
    a = first[0].get(rule)
    b = last[0].get(rule)
    if not a or not b or not a["pose"] or not b["pose"]:
        return None
    left, right = a["pose"], b["pose"]
    qa = np.asarray(left["rotation"])
    qb = np.asarray(right["rotation"])
    dot = abs(qa @ qb) / (np.linalg.norm(qa) * np.linalg.norm(qb))
    angular = float(2 * np.degrees(np.arccos(np.clip(dot, 0, 1))))
    check = rotation_angle(rotations(a, left), rotations(b, right))
    require(abs(angular - check) < 0.00001, "Rotation calculations disagree")
    return dict(visual_deg=angular, max_rms_px=max(left["rms"], right["rms"]))


def trial(rows, group, i, j):
    left, right = rows[(*group, i)], rows[(*group, j)]
    truth = rotation_angle(challenge.encoder(left[1]), challenge.encoder(right[1]))
    methods = {}
    for rule in RULES:
        estimate = contrast(left, right, rule)
        if estimate:
            estimate["error_deg"] = abs(estimate["visual_deg"] - truth)
        methods[rule] = estimate
    return dict(frames=[i, j], encoder_deg=truth, rig=group[-1], methods=methods)


def stats(rows, *, screen=False):
    def accepted(row, key):
        est = row["methods"][key]
        return est is not None and (not screen or est["max_rms_px"] <= 1)

    def correct(row, key):
        return row["methods"][key]["error_deg"] <= 5

    metrics = {}
    for key in RULES:
        usable = [r for r in rows if accepted(r, key)]
        errors = [r["methods"][key]["error_deg"] for r in usable]
        metrics[key] = dict(
            within_5=sum(x <= 5 for x in errors),
            through_10=sum(5 < x <= 10 for x in errors),
            over_10=sum(x > 10 for x in errors),
            missing=len(rows) - len(usable),
        )
        if key != "single":
            common = [r for r in usable if accepted(r, "single")]
            metrics[key]["paired"] = {
                "n": len(common),
                "single": sum(correct(r, "single") for r in common),
                "other": sum(correct(r, key) for r in common),
            }
    return metrics


def aggregate(attempts):
    return dict(attempts=len(attempts), all=stats(attempts), within_one_px=stats(attempts, screen=True))


def score(root, rows, replies):
    iterator = iter(replies)
    methods = Counter()
    for cases, _ in rows.values():
        for c in cases.values():
            pose = next(iterator)
            c["pose"] = pose
            if pose:
                rotations(c, pose)
            methods[pose["variant"] if pose else "missing"] += 1
    require(next(iterator, "end") == "end", "Unused pose")
    panels = {}
    for dataset, groups in PANELS_BY_SET.items():
        panels[dataset] = {}
        for panel, seq in groups.items():
            by_rig = {
                rig: [trial(rows, (dataset, panel, rig), i, j) for i, j in pairs(seq)] for rig in RIGS
            }
            all_rows = [r for group in by_rig.values() for r in group]
            panels[dataset][panel] = dict(
                overall=aggregate(all_rows), sensors={k: aggregate(v) for k, v in by_rig.items()}
            )
    example = trial(rows, DEMO, *EXAMPLES)
    example["images"] = []
    for i in EXAMPLES:
        observations_, frame = rows[(*DEMO, i)]
        filename = f"L515-{i:04d}.png"
        raw = (root / "demo/robot" / filename).read_bytes()
        require(sha256(raw).hexdigest() == frame["image_sha256"], "Different robot photo")
        example["images"].append(
            dict(file=filename, sha256=frame["image_sha256"], observations=observations_)
        )
    ippe = json.loads(read_text_bytes(root / "docs/metric-results.json"))["panels"][DEMO[1]][
        "largest_single_disagreement_under_one_pixel"
    ]
    require(
        ippe["frames"] == list(EXAMPLES) and abs(ippe["encoder_deg"] - example["encoder_deg"]) < 0.001,
        "Wrong example",
    )
    return dict(
        schema="sightline-robot-pose/1",
        protocol_sha256=PROTOCOL,
        pnp=audit.PNP,
        photos=len(rows),
        solves=dict(methods),
        panels=panels,
        example=example,
        ippe=ippe,
    )


def verify(root=ROOT, *, rerun=False):
    rows = collect(root)
    raw = read_text_bytes(root / LEDGER)
    require(sha256(raw).hexdigest() == LOCK, "Robot poses changed")
    stored = json.loads(raw)
    requests = inputs(rows)
    require(len(stored) == len(requests), "Expected one result per attempted pose")
    if rerun:
        require(audit.equivalent(run(root, requests), stored), "WASM poses changed")
    output = score(root, rows, stored)
    expected = json.loads(read_text_bytes(root / RESULT))
    require(audit.equivalent(output, expected), "Robot report changed")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    data = verify(rerun=args.rerun)
    print(data["photos"], data["solves"])
    for series, panels in data["panels"].items():
        for name, results in panels.items():
            print(series, name, results["overall"]["attempts"], results["overall"]["all"])
    print("illustration", data["example"]["encoder_deg"], data["example"]["methods"])


if __name__ == "__main__":
    main()
