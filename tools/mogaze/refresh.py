"""Replay the previous half-second of eye readings through exactly the same current poses."""

import argparse
import csv
import hashlib
import json
from collections import defaultdict

import numpy as np

from scripts.gaze_refresh import ORIGINAL, OUTCOMES, PROTOCOL, SLOTS, TIMING, check, pool
from scripts.mogaze_check import ROOT, SOURCE, TABLES, UNCLEAR, read, require
from tools.head_control.study import norm, unit
from tools.mogaze.study import OBJECTS, classify, sources, windows


def paired_slots(starts, ends, stamps, length):
    blocks, _, _ = windows(starts, ends, stamps, length)
    first = starts - 150
    reason = np.select(
        [first < 0, first < stamps[blocks], first <= np.r_[-1, ends[:-1]]],
        TIMING,
        default="",
    )
    keep = reason == ""
    return keep, first[keep, None] + np.arange(120), {key: int((reason == key).sum()) for key in TIMING}


def stable_scene(objects):
    require(np.isfinite(objects).all(), "Invalid object position")
    centre = np.median(objects, axis=1, keepdims=True)
    return (norm(objects - centre) <= 0.02).all(axis=(1, 2))


def mild_motion(head):
    require(np.isfinite(head).all() and (abs(norm(head[:, :, 3:]) - 1) <= 0.01).all(), "Invalid pose")
    before, now = head[:, :60], head[:, 60:]
    translation = (norm(before[:, :, :3] - now[:, :, :3]) > 0.1).any(axis=1)
    dots = (unit(before[:, :, 3:]) * unit(now[:, :, 3:])).sum(axis=2)
    rotation = (abs(dots) < np.cos(np.radians(5))).any(axis=1)
    return ~(translation | rotation), dict(
        translation=int((translation & ~rotation).sum()),
        rotation=int((rotation & ~translation).sum()),
        both=int((rotation & translation).sum()),
    )


def replay(eyes, calibration, head, objects):
    """The old world pose never participates. Share sample eligibility across both predictions."""
    pose = head[:, 60:].reshape(-1, 7)
    centres = objects[:, 60:].reshape(-1, len(OBJECTS), 3)
    ok = (
        np.isfinite(eyes[:, :, 2:5]).all(axis=2)
        & (eyes[:, :, 4] > 0)
        & (eyes[:, :, 17] >= 0.6)
        & (eyes[:, :, 17] <= 1 + 1e-12)
    )
    older, now = ok[:, :60], ok[:, 60:]
    shared = older & now
    slots = np.stack([shared, now & ~older, older & ~now, ~older & ~now], axis=2).sum(axis=1)

    def predict(raw):
        masked = raw.reshape(-1, 18).copy()
        masked[~shared.ravel(), 17] = -1
        calls, frames = classify(masked, calibration, pose, centres)
        require(frames["usable"] == shared.sum(), "Different sample masks")
        return calls[:, 0]

    return predict(eyes[:, 60:]), predict(eyes[:, :60]), slots


def summarize_pairs(truth, current, earlier, slots):
    def outcomes(calls):
        return np.where(calls == truth, 0, np.where(np.isin(calls, OBJECTS), 1, 2))

    def unclear(calls):
        return {reason: int((calls == reason).sum()) for reason in UNCLEAR[1:]}

    codes = 3 * outcomes(current) + outcomes(earlier)
    return dict(
        events=len(truth),
        table=np.bincount(codes, minlength=9).reshape(3, 3).tolist(),
        slots=dict(zip(SLOTS, slots.sum(axis=0).tolist(), strict=True)),
        current=unclear(current),
        earlier=unclear(earlier),
    )


def recording(folder, name, ids):
    import h5py

    with h5py.File(folder / f"{name}_segmentations.hdf5", "r") as f:
        segments = f["segments"][:]
        moves = segments[segments["label"] != b"null"]
    with (folder / f"{name}_instructions.csv").open(newline="") as handle:
        stamps = np.array([int(row[0]) for row in csv.reader(handle)])
    with h5py.File(folder / f"{name}_gaze_data.hdf5", "r") as f:
        data = f["gaze"]
        n = len(data)
        require(data.shape == (n, 18), "Gaze schema")
        keep, index, excluded = paired_slots(moves["start"], moves["end"], stamps, n)
        eyes, calibration = data[:][index], data.attrs["calibration"]
    with h5py.File(folder / f"{name}_object_data.hdf5", "r") as f:
        require(all(f[key].shape == (n, 7) for key in ids.values()), "Pose clock")
        head = f[ids["goggles"]][:][index]
        objects = np.stack([f[ids[item]][:][index, :3] for item in OBJECTS], axis=2)
    stable = stable_scene(objects)
    excluded["unstable"] = int((~stable).sum())
    mild, pose_excluded = mild_motion(head[stable])
    current, earlier, slots = replay(eyes[stable], calibration, head[stable], objects[stable])
    truth = moves["label"][keep][stable].astype(str)
    require(set(truth) <= set(OBJECTS), "Unknown object")
    return dict(
        excluded=excluded,
        pose_excluded=pose_excluded,
        eligible=summarize_pairs(truth, current, earlier, slots),
        mild=summarize_pairs(truth[mild], current[mild], earlier[mild], slots[mild]),
    )


def run(root=ROOT):
    read(root / "docs/mogaze-protocol.md", ORIGINAL)
    read(root / "docs/gaze-refresh-protocol.md", PROTOCOL)
    folder = root / ".local/mogaze/tables"
    sessions, ids = sources(folder)
    rows = defaultdict(list)
    for session in sessions:
        if session != "p3_1":
            rows[session.split("_")[0]].append(recording(folder, session, ids))
    people = {p: pool(parts) for p, parts in rows.items()}
    result = dict(
        schema="sightline-gaze-refresh/1",
        protocol=PROTOCOL,
        tables=TABLES,
        source=SOURCE,
        attribution="Kratzer et al., MoGaze, https://arxiv.org/abs/2011.11552",
        analysis="Sightline aggregate counts. Rows are current eye readings. Columns are earlier readings.",
        outcomes=list(OUTCOMES),
        missing_gaze_events=192,
        total=pool(list(people.values())),
        participants=people,
    )
    check(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the anonymous aggregate file")
    args = parser.parse_args()
    raw = (json.dumps(run(), indent=2, allow_nan=False) + "\n").encode()
    dest = ROOT / "docs/gaze-refresh.json"
    if args.write:
        dest.write_bytes(raw)
    else:
        require(raw == dest.read_bytes().replace(b"\r\n", b"\n"), "Recount differs")
    print(hashlib.sha256(raw).hexdigest())
