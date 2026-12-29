"""Read the public virtual shelf tables locally and score strict, pre-pickup eye hits."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / ".local/vr-shelf13"
PLAN = ROOT / "docs/virtual-shelf-protocol.md"
PROTOCOL = "011f4ee614a7f69caadb4314a72c9a1c0f890bb4d1a1642b84c4be0ef1a992c5"
MANIFEST = "75722dbb59a4f2710b7556be05052b2d32e12923b89d5315071fcab5ca340841"
SHAPES = ("Cube", "Cylinder", "Sphere", "Tetraeder")
COLOURS = ("Blue", "Red", "Green", "Yellow")
OBJECTS = {f"{s}_{c}" for s in SHAPES for c in COLOURS}
SCHEMA = "subject_id,trial_num,trial_type,trial_id,timestamp_dt,is_fixation,eye_hit,grasp,grasp_onset_bool,eye_shelf_hit,fix_duration,grasp_end_bool,grasp_duration,is_outlier_fixation,pickup_location,drop_location".split(
    ","
)
MILLISECOND = 1_000_000
SEED = 261226
RESAMPLES = 20_000
SETTINGS = ((250, 100), (0, 100), (500, 100), (1000, 100), (250, 50), (250, 200))
METHODS = ("first", "most", "last")
PAIRS = (("first", "last"), ("first", "most"), ("most", "last"))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_files(folder: Path):
    files = sorted((folder / "data").glob("*.csv"))
    check(len(files) == 48, "Expected exactly 48 source tables")
    text = "".join(f"{digest(p.read_bytes())}  data/{p.name}\n" for p in files)
    check(digest(text.encode("ascii")) == MANIFEST, "Different subject tables")
    return files


def clock(ts: str) -> int:
    clock, _, fraction = ts[11:].partition(".")
    check(ts[:11] == "1970-01-01 " and len(clock) == 8 and len(fraction) <= 9, "Unexpected timestamp")
    seconds = 3600 * int(clock[:2]) + 60 * int(clock[3:5]) + int(clock[6:8])
    return seconds * 1_000_000_000 + int(fraction.ljust(9, "0"))


class Trigger(NamedTuple):
    on: bool
    off: bool
    name: str
    pickup: str
    drop: str


class Row(NamedTuple):
    t: int
    look: str
    trigger: Trigger | None


class Run(NamedTuple):
    look: str
    start: int
    stop: int

    @property
    def duration(self):
        return self.stop - self.start


class Prediction(NamedTuple):
    first: str
    most: str
    last: str


@dataclass(frozen=True, slots=True)
class Decision:
    person: int
    trial: int
    task: str
    target: str
    previous: str
    displaced: bool
    calls: Prediction


def read_trials(path):
    trials = defaultdict(list)
    types = {}
    with path.open(encoding="utf-8-sig", newline="") as data:
        rows = csv.reader(data)
        check(next(rows) == SCHEMA, "Different column order")
        for fields in rows:
            person, trial, kind, instruction, time, _, eye, grasp, on, _, _, end, _, _, up, down = fields
            if trial not in types:
                types[trial] = (person, kind, instruction)
                check(person == path.stem + ".0" and kind in {"easy", "hard"}, "Trial identity")
            check(types[trial] == (person, kind, instruction), "Trial grouping")
            check(eye in OBJECTS or eye in {"", "Other"}, "Unrecognized eye hit")
            check(on in ("True", "False") and end in ("True", "False"), "Invalid trigger flag")
            trigger = None
            if on == "True" or end == "True":
                trigger = Trigger(on == "True", end == "True", grasp, up, down)
            trials[trial].append(Row(clock(time), eye if eye in OBJECTS else "", trigger))
    for trial, rows in trials.items():
        reversed_clock = any(a.t > b.t for a, b in zip(rows, rows[1:], strict=False))
        rows.sort(key=lambda r: r.t)
        yield int(float(trial)), types[trial][1], rows, reversed_clock


def exclude(rows, events):
    if any(a.t == b.t for a, b in zip(rows, rows[1:], strict=False)):
        return "tied_clock"
    if any(e.on and e.off for _, e in events):
        return "simultaneous"
    if not events or len(events) % 2 or any(e.on != (i % 2 == 0) for i, (_, e) in enumerate(events)):
        return "unpaired"
    if any(on.name != off.name for (_, on), (_, off) in zip(events[::2], events[1::2], strict=True)):
        return "different_object"
    if not all(re.fullmatch("[1-5]_[1-5]", e.pickup if e.on else e.drop) for _, e in events):
        return "invalid_cell"
    if any(e.name not in OBJECTS for _, e in events):
        return "invalid_object"
    return ""


def stable_runs(rows):
    """Maximal named runs. Never impute across a missed sample or a long gap."""
    runs = []
    name = ""
    start = previous = 0
    for t, eye in rows:
        if name != eye or t - previous > 50 * MILLISECOND:
            if name:
                runs.append(Run(name, start, previous))
            start = t
            name = eye
        previous = t
    if name:
        runs.append(Run(name, start, previous))
    return runs


def choose(samples, cutoff, minimum):
    # This function cannot see a target or controller coordinates. Truncate
    # before constructing runs so a later sample cannot complete a short run.
    runs = [
        r for r in stable_runs((t, name) for t, name in samples if t < cutoff) if r.duration >= minimum
    ]
    if not runs:
        return Prediction("", "", "")
    total = Counter()
    latest = {}
    for r in runs:
        total[r.look] += r.duration
        latest[r.look] = r.stop
    most = max(total, key=lambda name: (total[name], latest[name]))
    return Prediction(runs[0].look, most, runs[-1].look)


def analyze(folder):
    files = source_files(folder)
    decisions = {s: [] for s in SETTINGS}
    source = Counter()
    reversals = set()
    clock_flags = Counter()
    rejected = defaultdict(Counter)
    for seq, path in enumerate(files, 1):
        if seq % 8 == 0:
            print(f"Table {seq} of {len(files)}", flush=True)
        for trial, kind, rows, reversed_clock in read_trials(path):
            events = [(i, r.trigger) for i, r in enumerate(rows) if r.trigger is not None]
            n = sum(e.on for _, e in events)
            source.update(trials=1, samples=len(rows), pickups=n, releases=sum(e.off for _, e in events))
            if reversed_clock:
                clock_flags.update(trials=1, pickups=n)
                reversals.add((int(path.stem), trial))
            reason = exclude(rows, events)
            if reason:
                rejected[reason].update(trials=1, pickups=n)
                continue
            start = 0
            previous = ""
            for (i, on), (j, off) in zip(events[::2], events[1::2], strict=True):
                samples = [(r.t, r.look) for r in rows[start:i]]
                for lead, duration in SETTINGS:
                    calls = choose(samples, rows[i].t - lead * MILLISECOND, duration * MILLISECOND)
                    decisions[lead, duration].append(
                        Decision(
                            int(path.stem), trial, kind, on.name, previous, on.pickup != off.drop, calls
                        )
                    )
                start = j + 1
                previous = on.name
    return source, dict(rejected), decisions, reversals, clock_flags


def interval(members, a, b):
    people = sorted(members)
    totals = np.asarray(
        [
            [
                len(members[p]),
                sum(
                    (getattr(c.calls, b) == c.target) - (getattr(c.calls, a) == c.target)
                    for c in members[p]
                ),
            ]
            for p in people
        ],
        dtype=np.int64,
    )
    gen = np.random.Generator(np.random.PCG64(SEED))
    samples = gen.integers(0, len(people), size=(RESAMPLES, len(people)))
    sizes, deltas = totals[samples].sum(axis=1).T
    changes = totals[:, 1]
    low, high = np.percentile(deltas / sizes, [2.5, 97.5])
    return dict(
        ci=[round(float(low), 8), round(float(high), 8)],
        by_person=dict(
            higher=int(np.count_nonzero(changes > 0)),
            lower=int(np.count_nonzero(changes < 0)),
            equal=int(np.count_nonzero(changes == 0)),
            mean=round(float(np.mean(changes / totals[:, 0])), 8),
        ),
    )


def compare(cases, members, a, b):
    agreement = first = last = both_miss = both_right = 0
    for c in cases:
        left, right = getattr(c.calls, a), getattr(c.calls, b)
        if left == right:
            agreement += 1
            both_right += int(c.target == left)
        elif left == c.target:
            first += 1
        elif right == c.target:
            last += 1
        else:
            both_miss += 1
    return dict(
        agree=agreement,
        agree_right=both_right,
        left_only=first,
        right_only=last,
        disagree_wrong=both_miss,
        **interval(members, a, b),
    )


def summarize(all_cases):
    answered = [c for c in all_cases if c.calls.first]
    check(
        all(bool(c.calls.first) == bool(c.calls.most) == bool(c.calls.last) for c in all_cases),
        "Unequal coverage",
    )
    members = defaultdict(list)
    trials = defaultdict(list)
    for c in all_cases:
        members[c.person].append(c)
        trials[c.person, c.trial].append(c)
    expected = Counter()
    for cases in trials.values():
        named = [c for c in cases if c.calls.first]
        if not named:
            continue
        target = Counter(c.target for c in named)
        for k in METHODS:
            expected[k] += sum(target[getattr(c.calls, k)] for c in named) / len(named)
    return dict(
        n=len(all_cases),
        people=len(members),
        trials=len(trials),
        answered=len(answered),
        methods={
            k: dict(
                matches=sum(c.target == getattr(c.calls, k) for c in answered),
                expected=round(expected[k], 6),
            )
            for k in METHODS
        },
        paired={a + "_" + b: compare(answered, members, a, b) for a, b in PAIRS},
    )


def report(folder=SOURCE):
    check(digest(PLAN.read_bytes().replace(b"\r\n", b"\n")) == PROTOCOL, "Recheck the study plan")
    source, rejected, decisions, reversals, clock_flags = analyze(folder)
    main = decisions[250, 100]
    groups = {
        "opening": [c for c in main if not c.previous],
        "later": [c for c in main if c.previous],
        "easy": [c for c in main if c.task == "easy"],
        "hard": [c for c in main if c.task == "hard"],
        "same_cell": [c for c in main if not c.displaced],
        "moved": [c for c in main if c.displaced],
        "new_first": [c for c in main if c.previous and c.calls.first and c.previous != c.calls.first],
    }
    return dict(
        schema="sightline-virtual-shelf/1",
        protocol=PROTOCOL,
        inputs_sha256=MANIFEST,
        source=source,
        rejected=rejected,
        # A source-order check added after the initial recount. Repeated time
        # axes can interleave even when onset and release names still match.
        clock_check=dict(
            flagged=clock_flags,
            result=summarize([c for c in main if (c.person, c.trial) not in reversals]),
        ),
        resampling=dict(unit="participant", seed=SEED, n=RESAMPLES),
        settings=[
            dict(lead_ms=lead, minimum_ms=length, **summarize(decisions[lead, length]))
            for lead, length in SETTINGS
        ],
        groups={name: summarize(v) for name, v in groups.items()},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--write", action="store_true", help="Create a missing aggregate only")
    args = parser.parse_args()
    totals = report(args.source)
    target = ROOT / "docs/virtual-shelf.json"
    if args.write and not target.exists():
        target.write_text(
            json.dumps(totals, indent=2, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n"
        )
    check(json.loads(target.read_bytes()) == totals, "Results changed")
    print(totals["source"], totals["rejected"])
    for r in totals["settings"]:
        print(
            r["lead_ms"], r["minimum_ms"], r["n"], r["answered"], r["methods"], r["paired"]["first_last"]
        )


if __name__ == "__main__":
    main()
