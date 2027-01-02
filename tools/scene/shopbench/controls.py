"""Matched transfers for checking the v1.2 inspection definition, separate from the original study."""

import argparse
import hashlib
import json
from pathlib import Path

from .director import FPS, Action, Visit, identifier, seat
from .inspection import RULE, events
from .verify import check_pair, check_video, require, verify_motion

VERSION = "transfer-controls-1"
# Six upper-to-lower transfers with an empty destination and no scripted turn.
PEOPLE = (1, 2, 5, 6, 9, 10)


class Transfer(Action):
    lateral_m = 0.0

    def movement(self, f):
        xyz, yaw = super().movement(f)
        origin = seat(self.row)
        # Keep the original ease, lift height and timing. Both routes clear the
        # front rail. The lateral route moves away from the shopper's face.
        travel = (xyz[1] - origin[1]) / 0.164
        xyz[1] = origin[1] + 0.144 * travel
        xyz[0] -= self.lateral_m * travel
        return xyz, yaw


def transfer(person: int, *, close: bool) -> Visit:
    v = Visit(person, "change_shelf")
    action = Transfer(**vars(v.actions[0]))
    require(action.row == 0 and action.destination == 1, "wrong transfer direction")
    action.lateral_m = 0.0 if close else 0.106
    v.actions = [action]
    v.id = identifier(VERSION, person, close)
    v.pair = identifier(VERSION, person)
    v.split = "control"
    v.fork = action.pull + 1
    return v


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_transfer(v: Visit, truth: dict, *, close: bool):
    verify_motion(truth, v)
    require(truth["inspection_rule"] == RULE, "wrong inspection definition")
    action = v.actions[0]
    key = v.key(action.row)
    tracks = truth["tracks"]
    # A lift-only control must be a visible transfer, never a hidden product.
    visible = 0
    for i in range(action.pull, action.seat + 1):
        unit = tracks[i]["units"][key]
        xyz, yaw = action.movement(i)
        require(
            max(abs(x - y) for x, y in zip(unit["xyz"], xyz, strict=True)) < 0.00001
            and abs(unit["yaw"] - (40 - yaw)) < 0.001,
            "transfer trajectory changed",
        )
        if action.out <= i <= action.back and unit["pixels"] >= 80:
            visible += 1
    require(visible >= 3, "transfer hidden")
    labels = [e["kind"] for e in truth["events"]]
    require(
        labels == ["reach", "touch", "lift", *(["inspect"] if close else []), "misplaced"],
        "inspection control failed",
    )


def verify(root: Path):
    manifest = json.loads((root / "manifest.json").read_bytes())
    require(
        (manifest["version"], manifest["rule"], manifest["fps"]) == (VERSION, RULE, FPS),
        "wrong control version",
    )
    cases = manifest["cases"]
    require(len(cases) == len(PEOPLE) * 2, "incomplete transfer controls")
    require(len({row["sha256"] for row in cases}) == len(cases), "duplicate video")
    by_id = {row["id"]: row for row in cases}
    for person in PEOPLE:
        group = []
        for close in (False, True):
            v = transfer(person, close=close)
            row = by_id[v.id]
            require(
                row["pair"] == v.pair
                and row["shared_frames"] == v.fork
                and row["shopper"] == v.shopper
                and row["split"] == v.split
                and row["frames"] == v.frames
                and row["duration_ms"] == round(v.frames * 1000 / FPS)
                and row["video"] == f"videos/{v.id}.mp4"
                and row["truth"] == f"truth/{v.id}.json",
                "wrong control metadata",
            )
            for kind in ("video", "truth"):
                require(
                    digest(root / row[kind]) == row["sha256" if kind == "video" else "truth_sha256"],
                    "control digest mismatch",
                )
            check_video(root / row["video"], v, decode=True)
            truth = json.loads((root / row["truth"]).read_bytes())
            require(truth["id"] == v.id, "wrong control reference")
            check_transfer(v, truth, close=close)
            group.append(row)
        check_pair(root, group)
    print(
        f"Verified {len(PEOPLE)} matched pairs with {len(PEOPLE)} lift-only transfers and {len(PEOPLE)} inspections."
    )


def build(root: Path):
    # Keep graphics drivers, model weights and rig exports out of normal installs.
    from .build import Actor, Renderer, inputs, shoot, write

    root.mkdir(parents=True, exist_ok=False)
    (root / "videos").mkdir()
    (root / "truth").mkdir()
    renderer = Renderer()
    cases = []
    for person in PEOPLE:
        actor = Actor(transfer(person, close=False).rig)
        for close in (False, True):
            v = transfer(person, close=close)
            case = shoot(renderer, actor, v, root)
            path = root / case["truth"]
            truth = json.loads(path.read_bytes())
            truth.update(inspection_rule=RULE, events=events(v, truth["tracks"]))
            check_transfer(v, truth, close=close)
            write(path, truth)
            cases.append({**case, "truth_sha256": digest(path)})
    source = inputs()
    for name in ("controls.py", "inspection.py"):
        source["tools/scene/shopbench/" + name] = digest(Path(__file__).with_name(name))
    write(
        root / "manifest.json",
        dict(
            version=VERSION,
            rule=RULE,
            fps=FPS,
            source=source,
            cases=sorted(cases, key=lambda row: row["id"]),
        ),
        pretty=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--build", action="store_true", help="Render into a new directory before verification."
    )
    args = parser.parse_args()
    if args.build:
        build(args.root)
    verify(args.root)
