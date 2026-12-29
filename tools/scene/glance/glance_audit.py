"""Replay the eye-only counterfactuals with no rendering or model calls."""

from __future__ import annotations

import json
import math
import re
import sys

if __package__:
    from . import glance_plan as plan
else:
    import glance_plan as plan

sys.path.insert(0, str(plan.ROOT))
from tools.scene.customer import audit as controls  # noqa: E402

need = controls.require


def read(path):
    return json.loads(path.read_bytes())


def hashed(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def close(a, b, tol=1e-6):
    return len(a) == len(b) and math.dist(a, b) < tol


def project(matrix, point):
    v = (*point, 1)
    x, y, _, w = [sum(a * b for a, b in zip(row, v, strict=True)) for row in matrix]
    need(w > 0, "Projection behind the camera")
    return [640 * (1 + x / w), 360 * (1 - y / w)]


def unit(v):
    length = math.hypot(*v)
    need(length > 0, "Zero vector")
    return [x / length for x in v]


def angle(a, b):
    dot = sum(x * y for x, y in zip(unit(a), unit(b), strict=True))
    return math.degrees(math.acos(min(1, max(-1, dot))))


def verify_camera(name, camera):
    pos, aim, lens = plan.VIEWS[name]
    m = camera["camera_matrix"]
    need(close(pos, camera["camera_m"]) and camera["lens_mm"] == lens, "Changed camera")
    need(close(project(m, aim), [640, 360], 0.002), "Camera aim")
    need(
        len(m) == 4 and len(m[0]) == 4 and all(math.isfinite(x) for row in m for x in row),
        "Camera matrix",
    )
    for slot, height in (("A", 1.432), ("B", 1.242)):
        points = ((0.551, height + 0.161), (0.247, height + 0.161), (0.247, height), (0.551, height))
        for pair, (x, z) in zip(camera["openings"][slot], points, strict=True):
            need(close(pair, project(m, [x, 0.008, z]), 0.001), "Bay projection")


def in_frame(box):
    x, y, x2, y2 = box
    return 0 < x < x2 < 1280 and 0 < y < y2 < 720


def verify_eyes(row, matrix, camera):
    forward = row["head_forward"]
    need(abs(math.hypot(*forward) - 1) < 1e-6, "Head axis")
    need(close(project(matrix, row["target"]), row["target_px"], 0.001), "Projected target")
    for name, eye in row["eyes"].items():
        point = eye["pupil_m"]
        origin = eye["origin_m"]
        radius = math.dist(point, origin)
        need(0.012 < radius < 0.017, "Pupil position")
        direct = unit([x - y for x, y in zip(point, origin, strict=True)])
        need(
            close(direct, eye["ray"], 1e-6) and abs(math.hypot(*eye["bone_ray"]) - 1) < 1e-6,
            "Ray inconsistent with pupil apex",
        )
        need(close(project(matrix, point), eye["pupil_px"], 0.008), "Projected pupil")
        movement = eye["target_from_head_deg"]
        need(0 <= movement < 20 and abs(movement - angle(forward, direct)) < 0.002, "Eye rotation")
        if camera == "side" or name == "REye":
            need(eye["camera_front"] == name and 0 <= eye["front_gap_mm"] < 0.01, "Occluded pupil")
        else:
            need(eye["camera_front"] != name and eye["front_gap_mm"] > 20, "Expected a profile")


def compare_wrist(row, reference, hand):
    need(close(row["wrist"], reference["wrist"]) and 0 <= row["link_mm"] < 0.003, "Wrist trajectory")
    for slot, drink in row["drinks"].items():
        baseline = reference["drinks"][slot]
        need(close(drink["gap_mm"], baseline["gap_mm"], 0.01), "Unmatched finger distances")
        need(drink["spin"] == baseline["spin"] and not drink["grip"], "Can moved")
        near = drink["gap_mm"][0]
        if hand == "N":
            need(near > 200, "Unexpected reach")
        elif hand == slot:
            need(2.5 < near < 3, "Finger clearance")
        else:
            need(near > 50, "Other drink too near")
        sampled, total = drink["visible"]
        band, all_band = drink["band"]
        need(
            0 < band == all_band <= sampled <= total and sampled / total > 0.40, "Hidden drink or label"
        )
        need(in_frame(drink["box"]), "Can cropped")
    need(in_frame(row["head_box"]) and in_frame(row["hand_box"]), "Head or hand cropped")


def verify_head(a, b, bias):
    """Solve the expected head orientation from the two physical sightlines."""
    origins = [x["origin_m"] for x in a["eyes"].values()]
    centre = [sum(axis) / 2 for axis in zip(*origins, strict=True)]
    upper, lower = [unit([p - q for p, q in zip(row["target"], centre, strict=True)]) for row in (a, b)]
    t = (1 + plan.WEIGHT * plan.BIASES[bias]) / 2
    x, y, z = [(1 - t) * p + t * q for p, q in zip(upper, lower, strict=True)]
    yaw = math.atan2(x, -y) + math.radians(plan.YAW_DEG)
    pitch = -math.atan2(z, math.hypot(x, y)) + math.radians(plan.PITCH_DEG)
    expected = [math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), -math.sin(pitch)]
    need(close(a["head_forward"], expected, 1e-5), "Head target changed")
    return math.degrees(pitch)


def geometry_checks(document):
    controls.verify(plan.ROOT)
    reference = read(plan.CONTROLS / "audit.json")
    spec = document["spec"]
    need(document["schema"] == plan.SCHEMA, "Wrong study")
    need(
        spec["source"] == plan.source_hashes() and spec["assets"] == reference["spec"]["assets"],
        "Different rig or assets",
    )
    need(
        spec["size"] == [1280, 720]
        and spec["engine"] == "CYCLES"
        and spec["device"] == "CPU"
        and spec["seed"] == 417
        and spec["blender"].startswith("5.2.")
        and spec["samples"] == plan.SAMPLES
        and spec["denoiser"] == "OPENIMAGEDENOISE"
        and spec["threads"] == 3,
        "Different render settings",
    )
    rows = document["rows"]
    need(set(rows) == {plan.key(c) for c in plan.CASES}, "Incomplete factorial")
    cameras = document["cameras"]
    need(set(cameras) == set(plan.VIEWS), "Camera missing")
    for name, view in cameras.items():
        verify_camera(name, view)
    need(cameras["aisle"] == reference["camera"], "Original camera changed")
    locked = {}

    def once(name, key, value):
        prev = locked.setdefault((name, key), value)
        need(prev == value, f"Changed {name} with fixed {key}")

    errors = []
    hand_gaps = {}
    for case in plan.CASES:
        camera, bias, hand, look = case
        row = rows[plan.key(case)]
        errors.extend(controls.check_pose(row, "look" + look, 12))
        verify_eyes(row, cameras[camera]["camera_matrix"], camera)
        baseline = reference["order"]["reach" + ("A" if hand == "N" else hand)][plan.HANDS[hand]]
        compare_wrist(row, reference["poses"][baseline], hand)
        hand_gaps[hand] = {k: round(v["gap_mm"][0], 4) for k, v in row["drinks"].items()}
        sig = row["signature"]
        need(
            row["vertex_counts"] == [27279, 794]
            and set(sig) == {"body", "A", "B"}
            and all(hashed(v) for v in [*sig.values(), row["fixed"], row["face"], row["hand"]]),
            "Mesh signature",
        )
        once("cans", "all", [sig["A"], sig["B"]])
        once("mesh", (bias, hand, look), sig["body"])
        once("non-eye geometry", (bias, hand), row["fixed"])
        once(
            "head",
            bias,
            [
                row["face"],
                row["head_m"],
                row["head_forward"],
                *[e["origin_m"] for e in row["eyes"].values()],
            ],
        )
        once("clearance", hand, [row["drinks"][k]["gap_mm"] for k in plan.EYES])
        once("hand", hand, [row["hand"], row["wrist"], row["skin"], row["link_mm"]])
        once(
            "sightlines",
            (bias, look),
            [
                row["target"],
                [
                    [e[k] for k in ("pupil_m", "origin_m", "ray", "bone_ray")]
                    for e in row["eyes"].values()
                ],
            ],
        )
        once("eyes", (camera, bias, look), [row["eyes"], row["target"], row["target_px"]])
        once("shelf and hand projections", (camera, hand), [row["drinks"], row["hand_box"]])
        once("head projection", (camera, bias), row["head_box"])
    for name, count in (("mesh", 18), ("non-eye geometry", 9), ("head", 3), ("hand", 3)):
        need(
            len({str(v) for (label, _), v in locked.items() if label == name}) == count,
            "Non-unique " + name,
        )
    f = [rows[plan.key(("aisle", b, "N", "A"))]["head_forward"] for b in plan.BIASES]
    need(f[0][2] > f[1][2] > f[2][2] and 3 < angle(f[0], f[2]) < 5, "Head orientations")
    separations = []
    cameras = {}
    for camera in plan.VIEWS:
        shifts = []
        for view, bias, hand in plan.BLOCKS:
            if view != camera:
                continue
            a, b = [rows[plan.key((camera, bias, hand, k))] for k in plan.EYES]
            verify_head(a, b, bias)
            separations.append(controls.separation(a, b))
            for name, x in a["eyes"].items():
                if x["camera_front"] == name:
                    shifts.append(math.dist(x["pupil_px"], b["eyes"][name]["pupil_px"]))
        need(min(shifts) > 6 and min(separations) > 20, "Eye motion absent")
        cameras[camera] = dict(
            visible_pupils_per_image=len(shifts) // 9,
            pupil_delta_px=[round(min(shifts), 3), round(max(shifts), 3)],
        )
    return dict(
        unique_poses=18,
        single_images=len(rows),
        matched_pairs=len(rows) // 2,
        non_eye_vertices=26485,
        eye_vertices=794,
        measured_rays=len(errors),
        max_pupil_error_mm=round(max(errors), 6),
        min_ray_separation_deg=round(min(separations), 3),
        max_eye_rotation_deg=round(
            max(e["target_from_head_deg"] for q in rows.values() for e in q["eyes"].values()), 3
        ),
        head_span_deg=round(angle(f[0], f[2]), 3),
        closest_skin_mm=hand_gaps,
        views=cameras,
    )
