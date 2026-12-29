"""Test whether nearby boxes or vertical movement better distinguish KIT lifts from holds."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from statistics import median
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "a4b70eb9c7fd0381d2e00685e888cd3e988d515814c840f24a3c1a9a16937b42"
LABELS = "bimacs_rgbd_data_ground_truth.zip"
TRACKS = "bimacs_derived_data_3d_objects.zip"
HASHES = {
    LABELS: "0624c16ffe733ad57cea43620545801bba91881ec1e6a10b4118aee37c6ce0e0",
    TRACKS: "c4218502a10550888c1d864e8055fa675e5362f3f1f0d81f3e4f251f4a0cdf92",
}
HANDS = {"left_hand": "LeftHand", "right_hand": "RightHand"}
MEASURES = ("proximity", "hand", "object", "joint")
METHODS = (*MEASURES, "right")
CLASSES = ("lift", "hold")


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True)
class Event:
    hand: str
    frame: int
    action: str
    duration: int


def events(hand, seq):
    """One disposition per approach, including exclusions."""
    require(
        len(seq) % 2 == 1
        and seq[0] == 0
        and all(i < j for i, j in zip(seq[::2][:-1], seq[2::2], strict=True)),
        "Unexpected hand clock",
    )
    runs = []
    for i in range(0, len(seq) - 1, 2):
        if not runs or seq[i + 1] != runs[-1][1]:
            runs.append((seq[i], seq[i + 1]))
    runs.append((seq[-1], None))
    for i, (_, act) in enumerate(runs):
        if act != 1:
            continue
        first, action = runs[i + 1]
        end = next(j for j in range(i + 1, len(runs)) if runs[j][1] in (None, 0, 1, 2))
        if runs[end][1] != 2:
            label = "unfinished"
        elif action == 3:
            label = "lift"
        elif action == 5:
            label = "hold_lift" if any(a == 3 for _, a in runs[i + 1 : end]) else "hold"
        else:
            label = "other"
        yield Event(hand, first, label, runs[i + 2][0] - first if i + 2 < len(runs) else 0)


def partition(person, task):
    if person <= 2 and task <= 2:
        return "calibration"
    if person > 2 and task > 2:
        return "test"
    return "omitted"


def annotations(path):
    counts = defaultdict(Counter)
    takes = {}
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.endswith(".json"):
                continue
            hit = re.fullmatch(
                r"bimacs_rgbd_data_ground_truth/(subject_([1-6])/task_([1-9])_\w+/take_([0-9]))\.json",
                name,
            )
            require(hit, "Unexpected recording")
            clip = hit[1]
            key = tuple(map(int, hit.groups()[1:]))
            split = partition(*key[:2])
            record = json.loads(archive.read(name))
            require(set(record) == set(HANDS) and key not in takes, "Missing or repeated hand labels")
            end = record["left_hand"][-1]
            require(end == record["right_hand"][-1], "Different hand durations")
            counts[split]["takes"] += 1
            keep = []
            for label, seq in record.items():
                for e in events(HANDS[label], seq):
                    counts[split][e.action] += 1
                    if e.action in CLASSES:
                        keep.append(e)
            takes[key] = (clip, end, keep)
    require(len(takes) == 540, "Missing recording")
    return takes, {s: dict(sorted(c.items())) for s, c in sorted(counts.items())}


@dataclass(frozen=True)
class Box:
    low: tuple[float, ...]
    high: tuple[float, ...]

    @property
    def centre(self):
        return tuple((a + b) / 2 for a, b in zip(self.low, self.high, strict=True))

    def gap(self, other):
        return math.hypot(
            *(
                max(0, lo - hi2, lo2 - hi)
                for lo, hi, lo2, hi2 in zip(self.low, self.high, other.low, other.high, strict=True)
            )
        )


def boxes(records):
    """Return unambiguous hand keys and original, unmerged object track identifiers."""
    ids = Counter(r["instance_name"] for r in records)
    valid = defaultdict(list)
    for row in records:
        ident, cls, b = row["instance_name"], row["class_name"], row["bounding_box"]
        low = tuple(b[a + "0"] for a in "xyz")
        high = tuple(b[a + "1"] for a in "xyz")
        if (
            ids[ident] == 1
            and ident
            and all(math.isfinite(v) for v in low + high)
            and all(lo <= hi for lo, hi in zip(low, high, strict=True))
        ):
            key = cls if cls in HANDS.values() else ident
            valid[key].append(Box(low, high))
    return {k: v[0] for k, v in valid.items() if len(v) == 1}


def objects(frame):
    return (k for k in frame if k not in HANDS.values())


def window(values):
    observed = [v for v in values if v is not None]
    return median(observed) if len(observed) >= 2 else None


def target(hand, before):
    candidates = defaultdict(list)
    for frame in before:
        if hand in frame:
            for obj in objects(frame):
                h, o = frame[hand], frame[obj]
                candidates[obj].append((h.gap(o), math.dist(h.centre, o.centre)))
    ranked = [
        (median(v[0] for v in samples), median(v[1] for v in samples), obj)
        for obj, samples in candidates.items()
        if len(samples) >= 2
    ]
    return min(ranked)[-1] if ranked else None


def measure(frames, hand, anchor):
    """No access to the label, subject, activity or next action length."""
    clip = {i: frames.get(anchor + i, {}) for i in range(-6, 10)}

    def proximity(frame):
        if hand not in frame:
            return None
        return min((frame[hand].gap(frame[o]) for o in objects(frame)), default=None)

    def y(key, start):
        return window(clip[i][key].centre[1] for i in range(start, start + 3) if key in clip[i])

    def rise(key, start):
        before, after = y(key, start), y(key, 7)
        if before is not None and after is not None:
            return after - before
        return None

    gaps = [proximity(clip[i]) for i in range(10)]
    prox = min((x for i in range(8) if (x := window(gaps[i : i + 3])) is not None), default=None)
    hand_rise = rise(hand, -3)
    key = target(hand, [clip[i] for i in range(-3, 0)])
    object_rise = rise(key, -6) if key is not None else None
    joint = min(hand_rise, object_rise) if None not in (hand_rise, object_rise) else None
    return dict(
        proximity=prox, hand=hand_rise, object=object_rise, joint=joint, right=int(hand == "RightHand")
    )


@dataclass(frozen=True)
class Reading:
    key: tuple[int, int, int]
    event: Event
    values: dict[str, float | None]


def observations(archive, takes, split):
    rows = defaultdict(list)
    offsets = (0, -5, 5) if split == "test" else (0,)
    for key, (clip, end, keep) in sorted(takes.items()):
        if partition(*key[:2]) != split:
            continue
        folder = f"bimacs_derived_data/{clip}/3d_objects/"
        needed = {e.frame + s + i for e in keep for s in offsets for i in range(-6, 10)}
        frames = {
            i: boxes(json.loads(archive.read(folder + f"frame_{i}.json")))
            for i in sorted(needed)
            if 0 <= i < end
        }
        for e in keep:
            for s in offsets:
                values = measure(frames, e.hand, e.frame + s)
                rows[s].append(Reading(key, e, values))
    return rows


def predict(method, value, threshold):
    if value is None:
        return "unknown"
    lift = value <= threshold if method == "proximity" else value >= threshold
    return "lift" if lift else "hold"


def decisions(rows, method, threshold):
    matrix = {label: dict(lift=0, hold=0, unknown=0) for label in CLASSES}
    for r in rows:
        matrix[r.event.action][predict(method, r.values[method], threshold)] += 1
    return matrix


def balanced(matrix):
    if not all(sum(row.values()) for row in matrix.values()):
        return None
    return sum(Fraction(row[truth], sum(row.values())) for truth, row in matrix.items()) / 2


def calibrate(rows):
    thresholds = {"right": 1}
    for method in MEASURES:

        def rank(threshold, m=method):
            matrix = decisions(rows, m, threshold)
            return balanced(matrix), -matrix["hold"]["lift"], -threshold

        thresholds[method] = max(range(0, 201, 5), key=rank)
    return thresholds


def score(rows, thresholds):
    result = {k: decisions(rows, k, thresholds[k]) for k in METHODS}
    return dict(n=len(rows), methods=result)


def paired(rows, thresholds):
    groups = defaultdict(dict)
    for r in sorted(rows, key=lambda r: r.event.frame):
        groups[r.key, r.event.hand].setdefault(r.event.action, r)
    pairs = [(v["lift"], v["hold"]) for v in groups.values() if len(v) == 2]
    outcomes = {}
    for m in METHODS:
        counts = Counter(both=0, stronger=0, weaker=0, tie=0, unknown=0)
        for lift, hold in pairs:
            a, b = lift.values[m], hold.values[m]
            if a is None or b is None:
                counts["unknown"] += 1
                continue
            if predict(m, a, thresholds[m]) == "lift" and predict(m, b, thresholds[m]) == "hold":
                counts["both"] += 1
            delta = (a - b) * (-1 if m == "proximity" else 1)
            counts["stronger" if delta > 0 else "weaker" if delta < 0 else "tie"] += 1
        outcomes[m] = dict(counts)
    return dict(n=len(pairs), methods=outcomes)


def report(rows, thresholds):
    main = rows[0]
    common = [r for r in main if all(v is not None for v in r.values.values())]
    return {
        "all": score(main, thresholds),
        "measurable": score(common, thresholds),
        "sustained": score([r for r in main if r.event.duration >= 10], thresholds),
        "early": score(rows[-5], thresholds),
        "late": score(rows[5], thresholds),
        "pairs": paired(main, thresholds),
        "person": {str(s): score([r for r in main if r.key[0] == s], thresholds) for s in range(3, 7)},
        "task": {str(t): score([r for r in main if r.key[1] == t], thresholds) for t in range(3, 10)},
    }


def build(root=ROOT):
    folder = root / ".local/kit-measure"
    protocol = (root / "docs/kit-lift-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(protocol).hexdigest() == PROTOCOL, "Changed protocol")
    for name, expected in HASHES.items():
        with (folder / name).open("rb") as f:
            require(hashlib.file_digest(f, "sha256").hexdigest() == expected, "Changed " + name)
    takes, counts = annotations(folder / LABELS)
    with ZipFile(folder / TRACKS) as archive:
        # The archive has one more sample per take than the exclusive final annotation boundary.
        # Count them explicitly and disregard every extra frame, including for shifted clocks.
        require(
            len(archive.filelist) == sum(end + 2 for _, end, _ in takes.values()),
            "Unexpected file count",
        )
        for clip, end, _ in takes.values():
            prefix = f"bimacs_derived_data/{clip}/3d_objects/frame_"
            require(
                all(prefix + f"{i}.json" in archive.NameToInfo for i in range(end + 1)),
                "Unexpected 3D frame numbering",
            )
        calibration = observations(archive, takes, "calibration")[0]
        thresholds = calibrate(calibration)
        test = observations(archive, takes, "test")
    return dict(
        schema="sightline-kit-lift/1",
        protocol=PROTOCOL,
        files=HASHES,
        source="https://bimanual-actions.humanoids.kit.edu/original_dataset",
        credit="KIT Bimanual Actions Dataset, Dreher, Wächter and Asfour (2020). CC0 annotations and derived data.",
        counts=counts,
        thresholds=thresholds,
        calibration=score(calibration, thresholds),
        test=report(test, thresholds),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create a missing aggregate report.")
    args = parser.parse_args()
    destination = ROOT / "docs/kit-lift.json"
    result = build()
    if args.write and not destination.exists():
        with destination.open("xb") as f:
            f.write((json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False) + "\n").encode())
    require(json.loads(destination.read_bytes()) == result, "Published counts differ")
    print("Calibration thresholds", result["thresholds"])
    print("Test pairs", result["test"]["pairs"])
    for k, group in result["test"].items():
        if k in {"person", "task", "pairs"}:
            continue
        print(
            k,
            group["n"],
            {m: round(100 * float(balanced(row)), 1) for m, row in group["methods"].items()},
        )
