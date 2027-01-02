"""Offline sensitivity analysis only. Never edit reference clocks or archived readings."""

import argparse
import json
from collections import Counter
from functools import lru_cache
from math import radians
from pathlib import Path

import numpy as np

from scripts import shopbench_inspection_results as archive
from scripts import shopbench_phase2_results as phase
from scripts.shopbench_path_audit import actor, pose_at
from tools.scene.shopbench.director import ms
from tools.scene.shopbench.reach import ReachVisit
from tools.scene.shopbench.rig import rz
from tools.scene.shopbench.store import unit_mesh
from tools.scene.shopbench.verify import require

REPORT = archive.reach.DOCS / "shopbench-contact.json"


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def pierces(a, b):
    """Möller–Trumbore on three finite edges of a against b, per pair."""
    a = a.astype(float)
    b = b.astype(float)
    origin = b[:, 0:1]
    u = b[:, 1:2] - origin
    v = b[:, 2:3] - origin
    d = np.roll(a, -1, axis=1) - a
    p = np.cross(d, v)
    det = dot(u, p)
    valid = abs(det) > 1e-15
    scale = np.divide(1, det, out=np.zeros_like(det), where=valid)
    s = a - origin
    q = np.cross(s, u)
    x = dot(s, p) * scale
    y = dot(d, q) * scale
    t = dot(v, q) * scale
    return bool(np.any(valid & (x >= 0) & (y >= 0) & (x + y <= 1) & (t >= 0) & (t <= 1)))


def intersects(hand, stock):
    """Discrete surface crossing. Pure coplanar overlaps may be missed."""
    lo, hi = hand.min(axis=1), hand.max(axis=1)
    lower, upper = stock.min(axis=1), stock.max(axis=1)
    keep = np.all((hi >= lower.min(axis=0)) & (lo <= upper.max(axis=0)), axis=1)
    if not keep.any():
        return False
    i, j = np.nonzero(np.all((hi[keep, None] >= lower) & (lo[keep, None] <= upper), axis=2))
    if not len(i):
        return False
    a, b = hand[keep][i], stock[j]
    return pierces(a, b) or pierces(b, a)


@lru_cache(maxsize=6)
def topology(person):
    rig = actor(person)
    faces = rig.mesh["faces"].reshape(-1, 3)
    idx, inverse = np.unique(faces[np.isin(faces, rig.hand_idx).any(axis=1)], return_inverse=True)
    return idx, inverse.reshape(-1, 3)


def crossing(visit, truth, action):
    idx, inverse = topology(visit.person)
    mesh = unit_mesh(visit, action.row)[:, :3].reshape(-1, 3, 3)
    for f in range(action.start, action.close + 1):
        rig = pose_at(visit, truth, f)
        pos, yaw = visit.pose(f)["objects"][action.row]
        world = mesh @ rz(radians(yaw)).T + pos
        if intersects(rig.skin(idx)[inverse], world):
            return ms(f)
    return None


def analyze():
    root = archive.ROOT
    cases = {
        c["id"]: c for c in archive.reach.load(root / "manifest.json")["cases"] if c["split"] == "dev"
    }
    samples = archive.archived(cases)
    totals = {k: Counter() for k in archive.phase.VERSIONS}
    details = []
    for cid in sorted({k[1] for k in samples}):
        c = cases[cid]
        ref = archive.sc._reference(root, c)
        truth = archive.reach.load(root / c["truth"])
        visit = ReachVisit(int(c["shopper"][1:]) - 1, c["scenario"])
        require(visit.id == cid and visit.split == "dev", "Unexpected visit")
        events = [e.copy() for e in ref["events"]]
        contacts = [e for e in events if e["kind"] == "touch"]
        actions = [a for a in visit.actions if a.kind != "short"]
        starts = []
        for e, a in zip(contacts, actions, strict=True):
            require(e["product"] == visit.key(a.row) and e["start_ms"] == ms(a.close), "Grip mismatch")
            start = crossing(visit, truth, a)
            starts.append((e["start_ms"], start))
            if start is not None:
                e["start_ms"] = start
        for mode, t in totals.items():
            if (mode, cid) not in samples:
                continue
            sample = samples[mode, cid]
            require(sample["sha256"] == c["sha256"], "Wrong recording")
            read = archive.sc._reading(archive.reach.pack(sample["reading"]), c)
            tagged, changes = phase.normalize_labels(read.events, ref["products"])
            raw = archive.sc.actions(ref, read.events)
            official = archive.sc.actions(ref, tagged)
            alternative = archive.sc.actions(dict(ref, events=events), tagged)
            require(official.exact_path == alternative.exact_path, "Contact changed event order")
            t["visits"] += 1
            t["package_conflict"] += any(x["package_mismatch"] for x in changes)
            t["original_alias_paths"] += int(raw.exact_path)
            t["published_paths"] += int(official.exact_path)
            for key, result in [("published", official), ("surface", alternative)]:
                t[key + "_timed"] += int(result.exact_path and not result.missed and not result.extra)
            missed = {ref["events"][i]["kind"] for i in official.missed}
            t["touch_only_misses"] += int(official.exact_path and missed == {"touch"})
            for i, ((grip, start), offset) in enumerate(
                zip(starts, phase.touch_offsets(ref, tagged), strict=True)
            ):
                if offset is None:
                    bucket = "no_matching_stamp"
                elif offset >= 0:
                    bucket = "in_window"
                elif start is None:
                    bucket = "early_unresolved"
                elif grip + offset < start:
                    bucket = "before_surface"
                else:
                    bucket = "between_surface_and_grip"
                t[bucket] += 1
                t["touches"] += 1
                t["no_crossing"] += int(start is None)
                details.append(
                    dict(
                        mode=mode,
                        id=cid,
                        product=contacts[i]["product"],
                        grip_ms=grip,
                        crossing_ms=start,
                        offset_ms=offset,
                        category=bucket,
                    )
                )
    return dict(split="dev", visits=len({k[1] for k in samples}), modes=totals), details


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--details", type=Path)
    args = parser.parse_args()
    report, rows = analyze()
    if args.details:
        args.details.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    if args.check:
        require(json.loads(REPORT.read_bytes()) == report, "Contact audit changed")
    else:
        REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
