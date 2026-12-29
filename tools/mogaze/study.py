"""Turn MoGaze numeric tables into anonymous aggregates. Keep all event rows in memory."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from xml.etree import ElementTree

import numpy as np

from scripts.mogaze_check import (
    METHODS,
    PROTOCOL,
    ROOT,
    SOURCE,
    TABLES,
    UNCLEAR,
    check,
    expected_matches,
    read,
    require,
    shuffle,
)
from tools.head_control.study import apply, norm, rotations, unit

OBJECTS = tuple(
    f"{item}_{colour}" for item in ("cup", "plate") for colour in ("red", "blue", "green", "pink")
)
OBJECTS += ("jug", "bowl")


def sources(folder):
    """Only read the four pinned table types and the body ID map."""
    files = sorted(folder.glob("*_segmentations.hdf5"))
    sessions = [file.name.removesuffix("_segmentations.hdf5") for file in files]
    paths = [folder / "scene.xml"]
    for session in sessions:
        for suffix in ("instructions.csv", "object_data.hdf5", "segmentations.hdf5", "gaze_data.hdf5"):
            if session != "p3_1" or suffix != "gaze_data.hdf5":
                paths.append(folder / f"{session}_{suffix}")
    digest = hashlib.sha256()
    for path in sorted(paths):
        with path.open("rb") as handle:
            sha = hashlib.file_digest(handle, "sha256").hexdigest()
        digest.update(f"{path.name} {sha}\n".encode("ascii"))
    require(len(paths) == 44 and digest.hexdigest() == TABLES, "Unexpected MoGaze source tables")
    scene = ElementTree.parse(folder / "scene.xml")
    names = {body.attrib["name"]: int(body.attrib["id"]) for body in scene.findall("body")}
    return sessions, {name: f"bodies/body {names[name]:02}" for name in (*OBJECTS, "goggles")}


def windows(starts, ends, stamps, length):
    """Select pre-motion slots without receiving object labels or gaze."""
    require(
        len(stamps)
        and (np.diff(stamps) > 0).all()
        and (starts >= stamps[0]).all()
        and (starts <= ends).all()
        and (ends < length).all()
        and (starts[1:] > ends[:-1]).all(),
        "Invalid motion clock",
    )
    blocks = np.searchsorted(stamps, starts, side="right") - 1
    first = starts - 90
    keep = (first >= stamps[blocks]) & (first > np.r_[-1, ends[:-1]])
    return blocks, keep, (first[keep, None] + np.arange(60)).ravel()


def majority(votes, valid):
    """Count all valid slots against the denominator, including uncertain frames."""
    counts = (votes.reshape(-1, 60, 1) == np.arange(len(OBJECTS))).sum(axis=1)
    n = valid.reshape(-1, 60).sum(axis=1)
    best = counts.max(axis=1)
    tied = (counts == best[:, None]).sum(axis=1) > 1
    return np.select(
        [n < 30, best == 0, tied, best * 2 <= n],
        UNCLEAR[1:],
        default=np.array(OBJECTS)[counts.argmax(axis=1)],
    )


def classify(gaze, calibration, goggles, objects):
    """Use only the requested pre-motion slots. No labels enter this function."""
    require(
        np.isfinite(goggles).all()
        and np.isfinite(objects).all()
        and (abs(norm(goggles[:, 3:]) - 1) <= 0.01).all()
        and abs(norm(calibration) - 1) <= 0.01,
        "Invalid pose",
    )
    relative = objects - goggles[:, None, :3]
    distance = norm(relative)
    centres = unit(relative)
    rotation = rotations(goggles[:, 3:]) @ rotations(calibration[None])[0]
    points, confidence = gaze[:, 2:5], gaze[:, 17]
    depth = np.isfinite(points).all(axis=1) & (points[:, 2] > 0)
    valid = depth & (confidence >= 0.6) & (confidence <= 1 + 1e-12)
    forward = rotation[:, :, 2]
    direction = apply(rotation, unit(np.where(valid[:, None], points, [0, 0, 1])))
    frames = Counter(
        invalid_depth=int((~depth).sum()),
        low_confidence=int((depth & ~valid).sum()),
        usable=int(valid.sum()),
    )

    def angular_votes(name, ray):
        cosine = np.einsum("ij,ikj->ik", ray, centres)
        angles = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
        first, second = np.partition(angles, 1, axis=1)[:, :2].T
        outside = first > 6
        ambiguous = ~outside & (second - first < 2)
        frames[name + "_outside"] = int((valid & outside).sum())
        frames[name + "_ambiguous"] = int((valid & ambiguous).sum())
        votes = np.where(valid & ~outside & ~ambiguous, angles.argmin(axis=1), -1)
        return majority(votes, valid)

    first, second = np.partition(distance, 1, axis=1)[:, :2].T
    tied = second - first <= 1e-9
    frames["nearest_tied"] = int(tied.sum())
    nearest = majority(np.where(tied, -1, distance.argmin(axis=1)), np.ones_like(valid))
    return np.column_stack(
        [angular_votes("gaze", direction), angular_votes("forward", forward), nearest]
    ), frames


def recording(folder, name, ids):
    import h5py

    with h5py.File(folder / f"{name}_segmentations.hdf5", "r") as f:
        segments = f["segments"][:]
        moves = segments[segments["label"] != b"null"]
    if name == "p3_1":
        require(len(moves) == 192, "Missing-gaze participant changed")
        return [], Counter()
    with (folder / f"{name}_instructions.csv").open(newline="") as handle:
        stamps = np.array([int(row[0]) for row in csv.reader(handle)])
    with h5py.File(folder / f"{name}_gaze_data.hdf5", "r") as f:
        data = f["gaze"]
        n = len(data)
        require(data.shape == (n, 18), "Gaze schema")
        blocks, keep, index = windows(moves["start"], moves["end"], stamps, n)
        gaze, calibration = data[:][index], data.attrs["calibration"]
    with h5py.File(folder / f"{name}_object_data.hdf5", "r") as f:
        require(all(f[key].shape == (n, 7) for key in ids.values()), "Pose clock")
        goggles = f[ids["goggles"]][:][index]
        objects = np.stack([f[ids[item]][:][index, :3] for item in OBJECTS], axis=1)
    calls = np.full((len(moves), len(METHODS)), "overlap", dtype=object)
    calls[keep], frames = classify(gaze, calibration, goggles, objects)
    truth = moves["label"].astype(str)
    require(set(truth) <= set(OBJECTS), "Unknown object")
    return [(truth[blocks == i], calls[blocks == i]) for i in range(len(stamps))], frames


def summarize(groups, frames):
    refs = np.concatenate([refs for refs, _ in groups])
    outputs = np.concatenate([calls for _, calls in groups])
    sizes, products, repeats = [0] * 11, [0] * 11, 0
    histogram = Counter()
    for moved, calls in groups:
        n = len(moved)
        sizes[n] += 1
        if n:
            counts, votes = Counter(moved), Counter(calls[:, 0])
            margins = tuple(sorted((count, votes[obj]) for obj, count in counts.items()))
            histogram[margins] += 1
            repeats += int(len(counts) < n)
            products[n] += sum(m * c for m, c in margins)
    row = dict(
        events=len(refs), instructions=sizes, repeated=repeats, products=products, frames=dict(frames)
    )
    row["expected"] = round(float(expected_matches(row)), 6)
    gaze_called = np.isin(outputs[:, 0], OBJECTS)
    for name, calls in zip(METHODS, outputs.T, strict=True):
        hits = refs == calls
        row[name] = dict(
            called=int(np.isin(calls, OBJECTS).sum()),
            matches=int(hits.sum()),
            matches_on_gaze_calls=int((hits & gaze_called).sum()),
            **{reason: int((calls == reason).sum()) for reason in UNCLEAR},
        )
    return row, histogram


def run(root=ROOT):
    read(root / "docs/mogaze-protocol.md", PROTOCOL)
    folder = root / ".local/mogaze/tables"
    sessions, ids = sources(folder)
    by_person = defaultdict(list)
    frames = defaultdict(Counter)
    for name in sessions:
        groups, losses = recording(folder, name, ids)
        if groups:
            person = name.split("_")[0]
            by_person[person].extend(groups)
            frames[person].update(losses)
    people = {p: summarize(groups, frames[p])[0] for p, groups in by_person.items()}
    all_groups = [group for groups in by_person.values() for group in groups]
    pooled = Counter()
    for counts in frames.values():
        pooled.update(counts)
    total, histogram = summarize(all_groups, pooled)
    result = dict(
        schema="sightline-mogaze/1",
        protocol=PROTOCOL,
        tables=TABLES,
        source=SOURCE,
        attribution="Kratzer et al., MoGaze, IEEE Robotics and Automation Letters. https://arxiv.org/abs/2011.11552",
        analysis="Sightline computed aggregate movement and shuffle counts from numeric tables.",
        missing_gaze_events=192,
        total=total,
        participants=people,
        shuffle=shuffle(histogram),
        margins=[[n, pairs] for pairs, n in sorted(histogram.items())],
    )
    check(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the public aggregate file")
    args = parser.parse_args()
    raw = (json.dumps(run(), indent=2, allow_nan=False) + "\n").encode()
    dest = ROOT / "docs/mogaze.json"
    if args.write:
        dest.write_bytes(raw)
    else:
        require(raw == dest.read_bytes().replace(b"\r\n", b"\n"), "Recount differs")
    print(hashlib.sha256(raw).hexdigest())
