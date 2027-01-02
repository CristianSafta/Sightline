"""Optional mesh audit. Needs only the exported bind rigs, not Blender or a GPU."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from .director import CACHE, CAST, FPS, STORIES, Visit
from .rig import Actor


def measure(person):
    actor = Actor(CAST[person])
    distances = defaultdict(list)
    eyes = list(actor.pupils)
    indices = list(actor.pupils.values())
    for story in STORIES:
        v = Visit(person, story)
        previous = None
        for f in range(v.frames):
            pose = v.pose(f)
            actor.solve(v, f, pose)
            wrist = actor.pos["R Hand"]
            distances["wrist_error_mm"].append(1000 * np.linalg.norm(wrist - pose["wrist"]))
            distances["arm_fraction"].append(actor.reach)
            if previous is not None:
                distances["wrist_speed_m_s"].append(FPS * np.linalg.norm(wrist - previous))
            previous = wrist
            # Apply the same four bone weights as the vertex shader to the actual
            # pupil tips. Measure the miss at the scripted target's physical range.
            pupils = actor.skin(indices)
            origins = np.stack([actor.pos[eye] for eye in eyes])
            rays = pupils - origins
            aim = pose["point"] - origins
            scale = np.linalg.norm(aim, axis=1) / np.linalg.norm(rays, axis=1)
            distances["ray_error_mm"].append(
                1000 * np.linalg.norm(rays * scale[:, None] - aim, axis=1).max()
            )
            action = next(
                (
                    a
                    for a in v.actions
                    if a.start <= f <= a.end or (a.kind in ("hold", "study") and f >= a.start)
                ),
                None,
            )
            if not action:
                continue
            if action.kind != "short" and not action.close <= f <= action.release:
                continue
            # Distance to a conservative 61 mm x 163 mm bounding cylinder.
            # The body narrows near the cap. Closed grips are below this taper.
            offset = actor.skin(actor.hand_idx) - pose["objects"][action.row][0]
            radial = np.linalg.norm(offset[:, :2], axis=1) - 0.0305
            gap = np.maximum.reduce((radial, -offset[:, 2], offset[:, 2] - 0.163))
            label = "attempt_clearance_mm" if action.kind == "short" else "grip_gap_mm"
            distances[label].append(1000 * gap.min())
    return {
        key: [round(float(min(vals)), 5), round(float(max(vals)), 5)] for key, vals in distances.items()
    }


def audit():
    stats = {}
    for person, name in enumerate(CAST):
        row = stats[name] = measure(person)
        print(name, row, flush=True)
    results = {
        key: [min(r[key][0] for r in stats.values()), max(r[key][1] for r in stats.values())]
        for key in stats[CAST[0]]
    }
    print("Overall", results, flush=True)
    return dict(overall=results, actors=stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=CACHE / "geometry.json")
    args = parser.parse_args()
    report = audit()
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    bounds = report["overall"]
    if (
        bounds["wrist_error_mm"][1] > 0.01
        or bounds["arm_fraction"][1] >= 1
        or bounds["ray_error_mm"][1] > 0.1
        or bounds["attempt_clearance_mm"][0] < 15
        or max(map(abs, bounds["grip_gap_mm"])) > 3
    ):
        raise SystemExit("Geometry out of tolerance")
