"""Render a matched correction to the v1 aborted reaches. Never replace the baseline."""

import argparse
import json
import shutil
from collections import defaultdict
from pathlib import Path

import numpy as np

from .build import digest, inputs, shoot, write
from .director import DATA, ROOT, seat
from .reach import SCENARIOS, ReachVisit
from .reach_paths import BASE, DEV, FULL
from .render import Renderer
from .rig import Actor, unit
from .verify import check_pair, check_video, require, verify_motion


def source():
    mod = Path(__file__).with_name("reach.py")
    return {**inputs(), mod.relative_to(ROOT).as_posix(): digest(mod)}


def check_attempts(v, rig, truth):
    faces = rig.mesh["faces"].reshape(-1, 3)
    idx = np.unique(faces[np.isin(faces, rig.hand_idx).any(axis=1)])
    for a in v.actions:
        if a.kind != "short":
            continue
        # Every vertex of every hand triangle stays in front of the most
        # forward plane of the package. This also bounds interpolated points.
        sample = []
        for f in range(a.start, a.end + 1):
            pose = v.pose(f)
            rig.solve(v, f, pose)
            wrist = rig.pos["R Hand"]
            track = truth["tracks"][f]
            require(np.max(abs(track["wrist"] - wrist)) < 1e-5 and not track["grip"], "Wrong reach")
            gap = rig.skin(idx)[:, 1].min() - (seat(a.row)[1] + 0.0305)
            fore = unit(wrist - rig.pos["R Forearm"])
            palm = unit(rig.pos["R Finger2"] - wrist)
            bend = np.degrees(np.arccos(np.clip(fore @ palm, -1, 1)))
            sample.append((gap, f, bend))
        gap, peak, bend = min(sample)
        _, start, stop = next(a.events())
        require(0.015 < gap < 0.095, f"{v.id}: unintended clearance {gap}")
        require(start <= peak < stop, f"{v.id}: approach outside its label")
        require(bend < 23, f"{v.id}: wrist deviates {bend} degrees")
        yield dict(
            id=v.id, peak=peak, gap_mm=round(1000 * float(gap), 2), bend_deg=round(float(bend), 2)
        )


def copy_case(row, folder, root):
    for key, checksum in (("video", "sha256"), ("truth", "truth_sha256")):
        src = folder / row[key]
        require(digest(src) == row[checksum], "Changed source")
        shutil.copyfile(src, root / row[key])
    return row


def build(full=False):
    root = FULL if full else DEV
    require(not root.exists() or not any(root.iterdir()), "Use a fresh directory")
    require(digest(DATA / "manifest.json") == BASE, "Unexpected v1 baseline")
    base = json.loads((DATA / "manifest.json").read_bytes())
    version = source()
    dev = {}
    if full:
        earlier = json.loads((DEV / "manifest.json").read_bytes())
        require(earlier["source"] == version and earlier["parent"] == BASE, "Rebuild dev first")
        dev = {c["id"]: c for c in earlier["cases"]}
        require(len(dev) == 42, "Missing dev visits")
    for folder in ("videos", "truth"):
        (root / folder).mkdir(parents=True, exist_ok=True)

    rows, checks = [], []
    pairs = defaultdict(list)
    renderer, actor = Renderer(), None
    for row in sorted(base["cases"], key=lambda c: c["shopper"]):
        if row["scenario"] not in SCENARIOS:
            if full:
                rows.append(copy_case(row, DATA, root))
            continue
        if not full and row["split"] != "dev":
            continue
        visit = ReachVisit(int(row["shopper"][1:]) - 1, row["scenario"])
        require(visit.id == row["id"], "Changed identifier")
        if actor is None or actor.name != visit.rig:
            actor = Actor(visit.rig)
        if visit.id in dev:
            result = copy_case(dev[visit.id], DEV, root)
        else:
            result = shoot(renderer, actor, visit, root)
        require(result["sha256"] != row["sha256"], "Unchanged movie")
        require(
            all(row[k] == v for k, v in result.items() if not k.endswith("sha256")), "Changed design"
        )
        old = json.loads((DATA / row["truth"]).read_bytes())
        truth = json.loads((root / row["truth"]).read_bytes())
        for k in ("products", "camera", "first_look", "first_reach", "events"):
            require(old[k] == truth[k], f"Changed {k}")
        verify_motion(truth, visit)
        check_video(root / result["video"], visit, True)
        checks.extend(check_attempts(visit, actor, truth))
        if visit.pair:
            pairs[visit.pair].append(result)
        rows.append(result)
    for group in pairs.values():
        check_pair(root, group)
    factor = 4 if full else 1
    require(len(rows) == (576 if full else 42) and len(checks) == 60 * factor, "Incomplete set")
    require(len(pairs) == 6 * factor and source() == version, "Changed sources or pair count")
    rows.sort(key=lambda r: r["id"])
    shutil.copyfile(DATA / "ROCKETBOX_LICENSE.txt", root / "ROCKETBOX_LICENSE.txt")
    write(root / "attempts.json", checks, True)
    manifest = dict(base, parent=BASE, revision="1.1", source=version, cases=rows)
    write(root / "manifest.json", manifest, True)
    print(len(rows), "videos,", len(checks), "attempts,", digest(root / "manifest.json"), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--full", action="store_true")
    build(cli.parse_args().full)
