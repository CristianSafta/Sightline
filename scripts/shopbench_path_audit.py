"""Audit the frozen Phase 2 adaptive action paths, offline. Never overwrite a benchmark score."""

import csv
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np

from scripts import shopbench_score as sc
from scripts.shopbench_phase2 import ADAPT, DATA, OUT, ROOT, cases
from scripts.shopbench_phase2_results import normalize_labels, replay
from scripts.shopbench_run import _read_video, _sha
from tools.scene.shopbench.director import CAST, FPS, Visit
from tools.scene.shopbench.rig import Actor
from tools.scene.shopbench.verify import check_video, require, verify_motion

TEMPLATE = ROOT / "tools/scene/shopbench/review.html"


@lru_cache(maxsize=6)
def actor(person):
    return Actor(CAST[person])


def pose_at(visit, truth, f):
    rig = actor(visit.person)
    pose = visit.pose(f)
    rig.solve(visit, f, pose)
    track = truth["tracks"][f]
    for name, key in (("REye", "eye"), ("R Hand", "wrist")):
        require(np.max(abs(rig.pos[name] - track[key])) < 0.00001, "Rig and archived frame disagree")
    return rig


def measure(visit, truth, f, product):
    t = truth["tracks"][f]
    rig = pose_at(visit, truth, f)
    # Same center as the renderer's per-frame unit projection.
    center = np.array(t["units"][product]["xyz"]) + [0, 0, 0.075]
    return np.array([np.linalg.norm(center - rig.pos[node]) for node in ("REye", "Spine2")]) * 100


def hand_separation(visit, truth, product, f):
    """Conservative lower bound along the shelf normal, including triangle boundaries."""
    rig = actor(visit.person)
    faces = rig.mesh["faces"].reshape(-1, 3)
    idx = np.unique(faces[np.isin(faces, rig.hand_idx).any(axis=1)])
    gaps = []
    for k, t in enumerate(truth["tracks"]):
        rig = pose_at(visit, truth, k)
        # Linear coordinates attain their minimum on triangle vertices. The
        # largest package radius is 30.5 mm. A positive bound proves separation.
        front = t["units"][product]["xyz"][1] + 0.0305
        gaps.append(1000 * (float(rig.skin(idx)[:, 1].min()) - front))
    return dict(min_gap_mm=round(min(gaps), 2), cited_gap_mm=round(gaps[f], 2))


def describe(visit, truth, action, event, original):
    key = event.product
    f = round(event.ms * FPS / 1000)
    tracks = truth["tracks"]
    start = tracks[action.pull]
    t = tracks[f]
    require(t["ms"] == event.ms and t["grip"] == key, "Unverified grip at the inspection timestamp")
    before = measure(visit, truth, action.pull, key)
    at = measure(visit, truth, f, key)
    shift = t["units"][key]["xyz"][1] - start["units"][key]["xyz"][1]
    span = tracks[action.close : action.release + 1]
    yaw = np.ptp([r["units"][key]["yaw"] for r in span])
    end = len(tracks) - 1 if action.kind in ("hold", "study") else action.seat
    return dict(
        product=key,
        label=original.product,
        detail=original.detail,
        ms=event.ms,
        before_ms=start["ms"],
        after_ms=tracks[end]["ms"],
        evidence_ms=event.evidence_ms,
        motion=action.kind,
        eye_before_cm=round(float(before[0]), 2),
        eye_at_cm=round(float(at[0]), 2),
        chest_before_cm=round(float(before[1]), 2),
        chest_at_cm=round(float(at[1]), 2),
        toward_aisle_cm=round(100 * shift, 2),
        yaw_deg=round(float(yaw), 2),
        visible_pixels=t["units"][key]["pixels"],
        aimed=truth["gaze"][f]["product"] == key,
        approach=bool(np.all(at < before) and shift > 0 and t["units"][key]["pixels"] >= 80),
    )


def examine(visit, truth, raw):
    """Keep every required inspection. Attribute each prediction to one gripped unit."""
    events, changes = normalize_labels(raw.events, truth["products"])
    base = sc.actions(truth, events)
    optional = set()
    disputed = []
    required = []
    lifts = 0
    for action in visit.actions:
        script = [kind for kind, _, _ in action.events()]
        if "lift" not in script:
            continue
        lifts += 1
        key = visit.key(action.row)
        indices = [
            i
            for i, e in enumerate(events)
            if e.kind == "inspect"
            and e.product == key
            and action.pull < round(e.ms * FPS / 1000) <= action.release
        ]
        if len(indices) != 1:
            continue
        j = indices[0]
        item = describe(visit, truth, action, events[j], raw.events[j])
        if "inspect" in script:
            required.append(item)
            continue
        # An insertion can be optional only between this lift and its own
        # outcome. Wrong products, repeats and missed scripted turns still fail.
        path = [e for e in sorted(events, key=lambda e: e.ms) if e.kind in sc.KINDS]
        k = path.index(events[j])
        if (
            0 < k < len(path) - 1
            and path[k - 1].kind == "lift"
            and path[k + 1].kind in {"return", "held", "misplaced", "basket"}
            and path[k - 1].product == key == path[k + 1].product
            and item["approach"]
            and item["yaw_deg"] <= 20
        ):
            optional.add(j)
            disputed.append(item)
    check = sc.actions(truth, [e for j, e in enumerate(events) if j not in optional])
    verdict = "match" if base.exact_path else "definition" if check.exact_path else "unresolved"
    if verdict == "unresolved" and [e["kind"] for e in truth["events"]] == ["attempt"]:
        key = truth["events"][0]["product"]
        touch = next((e for e in events if e.kind == "touch" and e.product == key), None)
        if touch:
            a = visit.actions[0]
            tracks = truth["tracks"]
            gap = hand_separation(visit, truth, key, round(touch.ms * FPS / 1000))
            if gap["min_gap_mm"] > 0 and all(t["grip"] is None for t in tracks):
                verdict = "false_touch"
                disputed.append(
                    dict(
                        product=key,
                        ms=touch.ms,
                        before_ms=tracks[a.start]["ms"],
                        after_ms=tracks[a.end]["ms"],
                        evidence_ms=touch.evidence_ms,
                        detail=touch.detail,
                        label=raw.events[events.index(touch)].product,
                        motion=a.kind,
                        **gap,
                    )
                )
    return dict(
        id=visit.id,
        shopper=visit.shopper,
        scenario=visit.scenario,
        verdict=verdict,
        exact=base.exact_path,
        diagnostic=check.exact_path,
        lifts=lifts,
        required=required,
        disputed=disputed,
        packages=sum(c["package_mismatch"] for c in changes),
        expected=[
            dict(kind=e["kind"], product=e["product"], ms=e["start_ms"])
            for e in truth["events"]
            if e["kind"] in sc.KINDS
        ],
        predicted=[
            dict(kind=e.kind, product=e.product, ms=e.ms)
            for e in sorted(events, key=lambda x: x.ms)
            if e.kind in sc.KINDS
        ],
    )


def run():
    published = json.loads((ROOT / "docs/shopbench-phase2.json").read_bytes())
    payload = (ROOT / "docs/shopbench-phase2-readings.json").read_bytes()
    require(_sha(payload) == published["recordings_sha256"], "Changed predictions")
    recorded = json.loads(payload)
    dev = cases()
    recomputed, _ = replay(dev, recorded)
    require(dict(recomputed, recordings_sha256=_sha(payload)) == published, "Cannot reproduce Phase 2")
    rows = []
    for sample in recorded["entries"]:
        if sample["mode"] != ADAPT:
            continue
        case = dev[sample["id"]]
        truth = json.loads((DATA / case["truth"]).read_bytes())
        visit = Visit(int(case["shopper"][1:]) - 1, case["scenario"])
        require(visit.id == case["id"], "Visit changed")
        _read_video(DATA, case)
        verify_motion(truth, visit)
        reading = sc._reading(json.dumps(sample["reading"]).encode(), case)
        item = examine(visit, truth, reading)
        if not item["exact"]:
            check_video(DATA / case["video"], visit, True)
        rows.append(item)
    require(len(rows) == published["methods"][ADAPT]["clips"], "Missing readings")
    require(
        sum(r["exact"] for r in rows) == published["methods"][ADAPT]["actions"]["exact_paths"],
        "Mismatch with published score",
    )
    return sorted(rows, key=lambda r: (r["scenario"], r["shopper"]))


def save(rows, directory: Path):
    page = TEMPLATE.read_text(encoding="utf-8")
    require(page.count("/*VISITS*/[]") == 1, "Review template needs one visit list")
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "path-audit.json").write_text(
        json.dumps(rows, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    entries = [
        {k: r[k] for k in ("id", "shopper", "scenario", "verdict", "packages")} | e
        for r in rows
        for e in r["disputed"]
    ]
    with (directory / "path-audit.csv").open("w", newline="", encoding="utf-8-sig") as out:
        writer = csv.DictWriter(out, fieldnames=list(dict.fromkeys(k for e in entries for k in e)))
        writer.writeheader()
        writer.writerows(entries)
    embedded = json.dumps(rows, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    (directory / "human-review.html").write_text(
        page.replace("/*VISITS*/[]", embedded), encoding="utf-8"
    )


if __name__ == "__main__":
    rows = run()
    save(rows, OUT)
    print(Counter(r["verdict"] for r in rows))
    print(sum(len(r["disputed"]) for r in rows), "disputed claims")
    print(sum(r["diagnostic"] for r in rows), "paths pass the sensitivity check")
