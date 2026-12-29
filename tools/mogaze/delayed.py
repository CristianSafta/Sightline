"""Recount delayed checks from private MoGaze tracks. Never write event-level records."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np

from scripts.delayed_check import (
    DELAYS,
    FIXTURES,
    LOCATIONS,
    PROTOCOL,
    RADII,
    VARIANTS,
    check,
)
from scripts.gaze_refresh import pool
from scripts.mogaze_check import PROTOCOL as ORIGINAL
from scripts.mogaze_check import ROOT, SOURCE, TABLES, read, require
from tools.head_control.study import norm
from tools.mogaze.delayed_geometry import INDICES, TYPES, WIDTH, N, geometry, load
from tools.mogaze.study import sources


@dataclass(frozen=True)
class Reading:
    """A single check in memory. Clipped checks are represented separately by None."""

    location: str
    new_task: bool
    repeat: int | None
    multiple: bool
    repeat_after_task: bool
    paired: bool
    isolated: bool
    original: bool
    occupied: bool
    type_occupied: bool | None


def endpoints(before, after, margin=0.05, limit=0.02):
    """Apply the same fixture test to every tracked ID, including the controls."""
    stable = before.stable(limit) & after.stable(limit)
    source, destination = before.fixtures(margin), after.fixtures(margin)
    resolved = stable & (source >= 0) & (destination >= 0)
    return stable, source, destination, resolved


def inspect(obj, source, destination, before, after, now, radius, margin, limit, timing):
    """Both rules observe the same settled scene. Neither gets an answer on a blocked spot."""
    spot = before.median[obj, source]
    stable = now.stable(limit)
    fixture = now.fixtures(margin)[obj]
    if now.moving[obj]:
        location = "moving"
    elif not stable[obj]:
        location = "unstable"
    elif fixture < 0:
        location = "unclear"
    elif fixture == source:
        location = "source"
    elif fixture == destination:
        location = "destination"
    else:
        location = "third"

    unstable_near = (~stable & now.entered(source, spot, radius)).any()
    paired = stable[obj] and fixture >= 0 and not unstable_near
    near = stable & (norm(now.median[:, source] - spot) <= radius)
    same_type = TYPES == TYPES[obj]
    isolated = not (
        (before.entered(source, spot, radius) & (INDICES != obj)).any()
        or after.entered(source, spot, radius).any()
    )
    return Reading(
        location,
        *timing,
        bool(paired),
        isolated,
        bool(near[obj]),
        bool(near.any()),
        bool((near & same_type).any()) if same_type.sum() > 1 else None,
    )


def timing(end, deadline, later_starts, stamps):
    """Count subsequent starts through the deadline, whether or not they have finished."""
    i = np.searchsorted(stamps, end, side="right")
    latest = stamps[i] if i < len(stamps) else None
    n = int(np.searchsorted(later_starts, deadline, side="right"))
    return (
        latest is not None and bool(latest <= deadline),
        int(later_starts[0] - end) if n else None,
        n > 1,
        bool(n and latest is not None and latest <= later_starts[0]),
    )


def occupancy(rows, by_type=False):
    if by_type:
        rows = [r for r in rows if r.type_occupied is not None]
    other = [r for r in rows if not r.original and (r.type_occupied if by_type else r.occupied)]
    original = sum(r.original for r in rows)
    return dict(
        paired=len(rows),
        original=original,
        other_only=len(other),
        empty=len(rows) - original - len(other),
        other_away=sum(r.location != "source" for r in other),
    )


def summarize(checks):
    seen = [r for r in checks if r is not None]
    paired = [r for r in seen if r.paired]
    isolated = [r for r in paired if r.isolated]
    repeats = [r for r in seen if r.repeat is not None]
    where = Counter(r.location for r in seen)
    again = Counter(r.location for r in repeats)
    multiple = sum(r.multiple for r in repeats)
    return dict(
        departures=len(checks),
        clipped=len(checks) - len(seen),
        observed=len(seen),
        new_instruction=sum(r.new_task for r in seen),
        repeat=dict(
            none=len(seen) - len(repeats),
            once=len(repeats) - multiple,
            multiple=multiple,
            after_instruction=sum(r.repeat_after_task for r in repeats),
            first_delay_frames=sum(r.repeat for r in repeats),
        ),
        locations={k: where[k] for k in LOCATIONS},
        locations_with_repeat={k: again[k] for k in LOCATIONS},
        blocked=sum(where[k] for k in ("source", "destination", "third")) - len(paired),
        spot=occupancy(paired),
        isolated=occupancy(isolated),
        same_type=occupancy(paired, True),
        isolated_same_type=occupancy(isolated, True),
    )


def common(groups):
    """Use the same events at every setting, including the longest delay."""
    indices = [
        i for i, row in enumerate(zip(*groups.values(), strict=True)) if all(r and r.paired for r in row)
    ]
    out = {}
    for value, checks in groups.items():
        paired = [checks[i] for i in indices]
        out[str(value)] = dict(
            spot=occupancy(paired),
            repeated=sum(r.repeat is not None for r in paired),
            source=sum(r.location == "source" for r in paired),
        )
    return out


def controls(counts, pair, include):
    if pair is None:
        counts["unresolved"] += int(include.sum())
        return
    _, src, dst, resolved = pair
    counts["same"] += int((include & resolved & (src == dst)).sum())
    counts["changed"] += int((include & resolved & (src != dst)).sum())
    counts["unresolved"] += int((include & ~resolved).sum())


def quiet_gaps(starts, ends, n):
    for first, stop in zip(np.r_[0, ends + 1], np.r_[starts, n], strict=True):
        if stop - first >= 420:
            yield int(first + (stop - first - 420) // 2)


def recording(scene):
    n = len(scene.objects)
    matrix = np.zeros((len(FIXTURES), len(FIXTURES)), int)
    tasks = np.zeros_like(matrix)
    tally = Counter()
    wrong = dict(same=0, changed=0, unresolved=0, withheld=0)
    quiet = dict(same=0, changed=0, unresolved=0, gaps=0)
    for first in quiet_gaps(scene.starts, scene.ends, n):
        quiet["gaps"] += 1
        controls(quiet, endpoints(scene.window(first), scene.window(first + 390)), np.ones(N, bool))

    delays = {d: [] for d in DELAYS}
    radii = {r: [] for r in RADII}
    variants = {k: [] for k in VARIANTS}
    for i, (s, e, obj) in enumerate(zip(scene.starts, scene.ends, scene.labels, strict=True)):
        before, after = scene.window(s - 60), scene.window(e + 31)
        withheld = scene.moving[max(0, s - 60) : e + 61].any(axis=0) & (INDICES != obj)
        wrong["withheld"] += int(withheld.sum())
        pair = None if before is None or after is None else endpoints(before, after)
        controls(wrong, pair, (INDICES != obj) & ~withheld)
        if pair is None:
            tally["missing"] += 1
            continue
        stable, src, dst, resolved = pair
        if not stable[obj]:
            tally["unstable"] += 1
        elif not resolved[obj]:
            tally["unassigned"] += 1
        else:
            matrix[src[obj], dst[obj]] += 1
            task = np.searchsorted(scene.stamps, s, side="right") - 1
            if np.searchsorted(scene.stamps, e, side="right") != task + 1:
                tally["crossing"] += 1
            elif scene.tasks[task] < 0:
                tally["clear"] += 1
            else:
                tasks[scene.tasks[task], dst[obj]] += 1

        # Later labels enter only timing diagnostics and the check's moving flag.
        later = scene.starts[i + 1 :][scene.labels[i + 1 :] == obj]
        windows = {}
        for variant, (margin, limit) in {"main": (0.05, 0.02), **VARIANTS}.items():
            _, a, b, ok = pair if variant == "main" else endpoints(before, after, margin, limit)
            if not ok[obj] or a[obj] == 0 or a[obj] == b[obj]:
                continue
            if variant == "main":
                tally["duration"] += int(e - s)
            for delay in DELAYS if variant == "main" else (60,):
                t = e + 120 * delay
                if delay not in windows:
                    windows[delay] = scene.window(t - WIDTH + 1)
                now = windows[delay]
                for cm in RADII if variant == "main" and delay == 60 else (10,):
                    reading = None
                    if now is not None:
                        reading = inspect(
                            obj,
                            a[obj],
                            b[obj],
                            before,
                            after,
                            now,
                            cm / 100,
                            margin,
                            limit,
                            timing(e, t, later, scene.stamps),
                        )
                    if variant != "main":
                        variants[variant].append(reading)
                    else:
                        if cm == 10:
                            delays[delay].append(reading)
                        if delay == 60:
                            radii[cm].append(reading)

    return dict(
        total=dict(
            recordings=1,
            frames=n,
            instructions=len(scene.stamps),
            moves=len(scene.starts),
            missing=tally["missing"],
            unstable=tally["unstable"],
            unassigned=tally["unassigned"],
            fixture_pairs=matrix.tolist(),
            duration_frames=tally["duration"],
            primary=summarize(delays[60]),
        ),
        diagnostics=dict(
            instruction_crossing=tally["crossing"],
            clear_table=tally["clear"],
            goal_by_destination=tasks.tolist(),
            other_ids=wrong,
            quiet=quiet,
        ),
        other_delays={str(k): summarize(v) for k, v in delays.items() if k != 60},
        other_radii={str(k): summarize(v) for k, v in radii.items() if k != 10},
        common_delays=common(delays),
        common_radii=common(radii),
        variants={k: summarize(v) for k, v in variants.items()},
    )


def run(root=ROOT):
    read(root / "docs/mogaze-protocol.md", ORIGINAL)
    read(root / "docs/delayed-check-protocol.md", PROTOCOL)
    folder = root / ".local/mogaze/tables"
    sessions, _ = sources(folder)
    ids, boxes = geometry(folder / "scene.xml")
    records, people = [], defaultdict(list)
    for name in sessions:
        row = recording(load(folder, name, ids, boxes))
        records.append(row)
        people[name.split("_")[0]].append(row["total"])
    result = dict(
        schema="sightline-delayed-check/1",
        source=SOURCE,
        tables=TABLES,
        protocol=PROTOCOL,
        attribution="Kratzer et al., MoGaze, https://arxiv.org/abs/2011.11552",
        analysis="Sightline aggregate checks of tracked object identity at the original shelf spot.",
        fixtures=list(FIXTURES),
        **pool(records),
        participants={k: pool(rows) for k, rows in people.items()},
    )
    check(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write the anonymous aggregate file")
    args = parser.parse_args()
    raw = (json.dumps(run(), indent=2, allow_nan=False) + "\n").encode()
    dest = ROOT / "docs/delayed-check.json"
    if args.write:
        dest.write_bytes(raw)
    else:
        require(raw == dest.read_bytes().replace(b"\r\n", b"\n"), "Recount differs")
    print(hashlib.sha256(raw).hexdigest())
