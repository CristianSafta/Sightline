"""Reconstruct the blinded reach prompts and both image inputs from the release alone."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import random
from pathlib import Path

import cv2

from sightline.contracts import Layout
from sightline.interactions import REACH_FILES
from sightline.photos import _check, _digest, _gaze, _guide, review

ROOT = Path(__file__).resolve().parents[1]
PLAN = "8cdcda00cbc3dafc58402a1b3544b5d8fefa28669cf2829aaeb143bd05da6098"
RESULT = "c7680c43dc1b48a999d6c2012605ffd136bee56906cfc3b5f0772c2565022e6d"
KEY = "942ddc99915f9d1346d79cecfe70e15c493d7426c5df47083a1112130e3a4b99"
GEOMETRY = "959f7e70e895bf636a7883c7642d569556042461f9072fd1fdf51389a0f1b191"
VISIBILITY = "b6d7491390864d54f4502b355f5d8e9fa177de6e4c0f9eae86c7104bdeef9dea"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def sealed(path, expected):
    data = path.read_bytes().replace(b"\r\n", b"\n")
    require(sha(data) == expected, "Changed reach record " + path.name)
    return data


def frame(root, name, record, layout):
    raw = (root / "demo" / "reach" / name).read_bytes()
    require(sha(raw) == record["sha256"], "Changed reach image")
    rgb = cv2.cvtColor(cv2.imread(str(root / "demo" / "reach" / name)), cv2.COLOR_BGR2RGB)
    require(rgb.shape == (720, 1280, 3) and sha(rgb.tobytes()) == record["rgb"], "Changed reach pixels")
    guide = base64.b64decode(_guide(rgb, layout), validate=True)
    require(sha(guide) == record["guide"], "Changed presentation")
    return rgb, guide


def verify(root: Path = ROOT, *, local=False):
    source = sealed(root / "docs/reach-protocol.md", PLAN).decode()
    joint = "\n".join(
        s.removeprefix("> ").removeprefix(">") for s in source.splitlines() if s.startswith(">")
    )
    results = json.loads(sealed(root / "docs/reach.json", RESULT))
    measurements = sealed(root / "tools/scene/reach/measurements.json", GEOMETRY)
    geometry = json.loads(measurements)
    previews = json.loads(sealed(root / "tools/scene/reach/previews.json", VISIBILITY))
    require(
        sha(measurements.replace(b"\n", b"\r\n")) == previews["measurements_sha256"], "Wrong Blender log"
    )
    require(
        geometry["summary"] == results["geometry"] and geometry["camera"] == results["camera"],
        "Wrong camera or rig",
    )
    require(
        results["plan"] == PLAN and results["presentations"] == 12 and not results["invalid"],
        "Wrong design",
    )
    rng = random.Random(647018)
    key = {}
    cases = results["cases"]
    require([r["file"] for r in cases.values()] == list(REACH_FILES), "Reach manifest differs")
    for pose in geometry["poses"]:
        look, arm = pose["pose"], pose["arm"]
        name = look + "_" + arm
        r = cases[name]
        require(r["file"] == name + ".webp" and r["look"] == look and r["aim"] == arm, "Pose mismatch")
        require(r["head"] == pose["head_box_uv"] and r["target"] == pose["gaze_cell"], "Head mismatch")
        require(
            r["hand"] == (pose.get("reach_cell") or "none") and r["fingertip"] == pose["index_tip_px"],
            "Hand mismatch",
        )
        require(r["index"] == geometry["index_landmark"], "Finger marker changed")
        ray = pose["rays"]["REye"]
        require(r["target_px"] == ray["plane_px"] and r["eye"] == ray["pupil_px"], "Wrong eye line")
        require(r["cell"] == ray["cell_xy"] and r["error"] == ray["surface_error_mm"], "Wrong target")
        neutral = cases[look + "_rest"]
        require(
            all(r[k] == neutral[k] for k in ("head", "eye", "target_px", "target")), "Different control"
        )
        if arm != "rest":
            check = pose["empty_hand"]
            require(
                r["gap"] == check["index_to_front_along_y_mm"]
                and abs(r["gap"] - 80) < 0.01
                and check["nearest_fixture"]["vertex_to_mesh_mm"] > 0,
                "Wrong separation",
            )
        else:
            require(r["gap"] is None and r["hand"] == "none", "Wrong control")

        layout = Layout(corners=geometry["camera"]["shelf_corners_uv"], head=r["head"], rows=2, cols=1)
        rgb, guide = frame(root, r["file"], r, layout)
        binding = _check(layout, _digest(rgb))
        for mode, instructions in (("original", review.prompt(layout, binding)), ("joint", joint)):
            code = bytes(rng.getrandbits(8) for _ in range(6)).hex()
            key[code] = dict(
                name=name,
                mode=mode,
                check=binding,
                guide=sha(guide),
                prompt=sha((instructions + "\n").encode()),
            )
        answer = json.dumps(dict(check=binding, choice=r["choice"]))
        require(
            review.parse(layout, binding, answer)[0] == r["original"] == r["target"], "Wrong gaze choice"
        )
        require(
            r["joint"]
            == dict(look=r["target"], hand=r["hand"], contact="clear" if arm == "rest" else "unknown"),
            "Wrong joint summary",
        )
        require((r["local"] == "unknown") == (r["point"] is None), "Unreported point")
        if local:
            run = _gaze(rgb, layout).model_dump(mode="json")
            require(run["version"] == results["local_version"], "Use the recorded Intel configuration")
            require(
                run["zone"] == r["local"]
                and run["point"] == r["point"]
                and abs(run["score"] - r["score"]) <= 0.00001,
                "Local estimate changed",
            )
    require(
        sha(json.dumps(key, indent=2, ensure_ascii=False).encode() + b"\n") == KEY,
        "Presentation binding changed",
    )

    def px(r):
        x, y = r["point"]
        return x * 1280, y * 720

    rest = px(cases["upper_rest"])
    estimate = px(cases["upper_upper"])
    shift = math.dist(rest, estimate)
    offset = math.dist(estimate, cases["upper_upper"]["fingertip"])
    require(
        round(shift) == 144 and round(offset, 1) == 3.6 and px(cases["upper_lower"]) == rest,
        "Pair measurement changed",
    )
    rows = list(cases.values())
    summary = dict(
        local_hits=sum(r["local"] == r["target"] for r in rows),
        local_unknown=sum(r["local"] == "unknown" for r in rows),
        gaze_hits=sum(r["original"] == r["target"] for r in rows),
        joint_hits=sum(r["joint"]["look"] == r["target"] for r in rows),
        hand_hits=sum(r["joint"]["hand"] == r["hand"] for r in rows),
        uncertain_contact=sum(r["joint"]["contact"] == "unknown" for r in rows),
        conflict=sum(r["hand"] not in ("none", r["target"]) for r in rows),
        shift_px=shift,
        tip_distance_px=offset,
    )
    require(summary["local_hits"] == 4 and summary["local_unknown"] == 2, "Wrong local summary")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local", action="store_true", help="Rerun the pinned local model on the Intel device"
    )
    print(json.dumps(verify(local=parser.parse_args().local), indent=2))
