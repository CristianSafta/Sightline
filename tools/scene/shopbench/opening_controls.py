"""Re-render the development openings with controlled changes in arm or gaze.

For the same gaze, camera, body and stock, compare the resting arm with a grip
on the target drink and a grip on the other drink. With the arm at rest,
redirect the eyes alone or both the head and eyes. Outputs are separate
diagnostic stills, never replacements for a benchmark frame.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from .director import CACHE, DATA, SIZE, Visit, visits
from .rig import Actor

CONTROL = CACHE / "arm-check"


def arm_pose(v, row):
    base = v.pose(0)
    if row is None:
        return base
    grip = Visit(v.person, "seated_grip")
    action = grip.actions[0]
    action.row = row
    seated = grip.pose(action.close)
    # Keep the effort value at rest so that the clavicle, torso, neck and
    # ocular pose remain exactly at their original transforms.
    return base | {key: seated[key] for key in ("wrist", "angle", "pole", "params")}


def project(points, matrix):
    h = np.column_stack((points, np.ones(len(points)))) @ matrix.T
    return 0.5 + 0.5 * h[:, :2] / h[:, 3:] * [1, -1]


def controls(work=CONTROL):
    from .render import Renderer

    rows = [r for r in json.loads((DATA / "manifest.json").read_bytes())["cases"] if r["split"] == "dev"]
    unique = {}
    for row in rows:
        unique.setdefault(row["pair"] or row["id"], row["id"])
    keys = set(unique.values())
    work.mkdir(parents=True, exist_ok=True)
    renderer = Renderer()
    actor = None
    summary = {}
    for v in visits():
        if v.id not in keys:
            continue
        if v.split != "dev":
            raise ValueError("Development controls only.")
        if actor is None or v.rig != actor.name:
            actor = Actor(v.rig)
        renderer.setup(actor, v)
        truth = json.loads((DATA / "truth" / (v.id + ".json")).read_bytes())
        if not np.allclose(renderer.camera.matrix, truth["camera"]["matrix"]):
            raise ValueError("Camera changed.")
        head_ids = np.flatnonzero(
            np.isin(actor.mesh["ids"][:, 0], [actor.names.index(k) for k in ("Head", "LEye", "REye")])
        )
        arm = {"R UpperArm", "R Forearm", "R Hand", *actor.fingers}
        eyes = {"LEye", "REye"}
        face = {"Head"}
        for child, parent in actor.order:
            if parent in face:
                face.add(child)
        views = {"rest": None, "same": v.opening}
        if len(v.products) == 2:
            views["other"] = 1 - v.opening
            views["eyes"] = views["turn"] = None
        frames = {}
        meta = {}
        for name, row in views.items():
            pose = arm_pose(v, row)
            allowed = arm
            if name in {"eyes", "turn"}:
                # Same aim offset as Visit.target, on the opposite shelf.
                point = pose["objects"][1 - v.opening][0] + [0.021, 0.021, 0.096]
                meta["alternate"] = project([point], renderer.camera.matrix)[0].round(6).tolist()
                pose["point"] = point
                allowed = eyes
                if name == "turn":
                    pose["head"] = point
                    allowed = face | {"Neck"}
            actor.solve(v, 0, pose)
            if name == "rest":
                fixed = actor.transforms.copy()
                pts = project(actor.skin(head_ids), renderer.camera.matrix)
                box = np.clip(np.concatenate([pts.min(0), pts.max(0)]), 0, 1)
                if not np.allclose(pose["point"], truth["tracks"][0]["aim"], atol=1e-5):
                    raise ValueError("Scripted aim changed.")
            else:
                changed = {
                    k
                    for i, k in enumerate(actor.names)
                    if not np.array_equal(fixed[i], actor.transforms[i])
                }
                if not changed <= allowed:
                    raise ValueError(f"Unexpected joint motion in {name}: {changed - allowed}.")
            rgb = renderer.draw(pose)
            frames[name] = np.ascontiguousarray(rgb[:, :, :3])
            if name != "rest":
                x1, y1, x2, y2 = np.rint(box * (*SIZE, *SIZE)).astype(int)
                delta = frames[name][y1:y2, x1:x2] != frames["rest"][y1:y2, x1:x2]
                meta[name + "_head_diff"] = int(delta.any(axis=-1).sum())
            meta[name + "_pixels"] = {
                v.key(i): int(np.count_nonzero(rgb[:, :, 3] == [79, 179][i])) for i in v.products
            }
        meta["head"] = box.round(6).tolist()
        np.savez(work / (v.id + ".npz"), **frames)
        summary[v.id] = meta
        print(len(summary), v.id, v.shopper, box.round(3), flush=True)
    if set(summary) != keys or len(keys) != 120:
        raise ValueError("Incomplete opening controls.")
    (work / "geometry.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=CONTROL)
    controls(cli.parse_args().output)
