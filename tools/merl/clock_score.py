"""Sensitivity to the measured browser clock for each simulated duration.

Reuse public action timestamps locally. Do not distribute the per-duration
table or individual annotations. The clips themselves contain only a counter.
"""

import argparse
import json
from pathlib import Path

from tools.merl.after import annotated
from tools.merl.hand_timing import METHODS, cues, expected, nearest, records, replay, score, sources
from tools.merl.prepare import BASE, DOCS, ROOT, require, save, sha
from tools.merl.windows import Action, coverage, phases


def microseconds(times, marks):
    a, b = marks
    return [
        0,
        nearest(times, 2 * (times[a] - 400000), 1, a - 1),
        nearest(times, times[a] + times[b], a, b),
        nearest(times, 2 * (times[b] + 400000), b + 1, len(times) - 2),
        len(times) - 1,
    ]


def check_grid(n, points):
    frames, times = zip(*points, strict=True)
    require(
        frames[0] == times[0] == 0 and frames[-1] == n - 1 and tuple(sorted(set(frames))) == frames,
        "Missing synthetic endpoint or duplicate picture",
    )
    require(
        5 <= len(points) <= 241
        and all(
            type(frame) is int and type(t) is int and abs(frame * 1000000 - 30 * t) <= 33
            for frame, t in points
        ),
        "Clock differs from image",
    )
    return list(frames), list(times)


def compute(rows, clock, events):
    sizes = {r["frames"][-1] - r["frames"][0] + 1 for r in rows}
    require({str(n) for n in sizes} == set(clock), "Missing browser duration")
    grids = {n: check_grid(n, clock[str(n)]) for n in sizes}
    frames_seen = sum(len(seq) for seq, _ in grids.values())
    replay_rows = []
    for r in rows:
        start = r["frames"][0]
        offsets, times = grids[r["frames"][-1] - start + 1]
        frames = [x + start for x in offsets]
        target = r["target"]
        slots = phases(events[r["person"], r["session"]], target, frames)
        marks = cues(frames, target.reach.end, target.withdraw.start)
        replay_rows.append(dict(frames=frames, slots=slots, times=times, marks=marks))
    selected = replay(
        [
            dict(clock=[t / 1000000 for t in row["times"]], marks=list(row["marks"].values()))
            for row in replay_rows
        ]
    )
    tally = {k: dict(both=0, original=0, browser=0, neither=0) for k in METHODS}
    robust_300 = robust_200 = changed = 0
    for old, row, picks in zip(rows, replay_rows, selected, strict=True):
        changed += old["frames"] != row["frames"]
        original = score(old, [expected(old["frames"], m) for m in old["marks"].values()])["scores"]
        draft = {}
        for (name, m), idx in zip(row["marks"].items(), picks, strict=True):
            require(idx == microseconds(row["times"], m), "Mismatched browser timestamps")
            draft[name] = coverage([row["slots"][x] for x in idx])["both"]
        n = len(row["slots"])
        even = coverage([row["slots"][((n - 1) * k + 2) // 4] for k in range(5)])["both"]
        calls = dict(
            even=even,
            one=draft[0],
            two=draft[0, 0],
            middle=draft["middle"],
            pause=draft[0, 0] if old["inside"] else draft[0],
        )
        for k, y in calls.items():
            x = original[k]["both"]
            tally[k]["both" if x and y else "original" if x else "browser" if y else "neither"] += 1
        shifts = {k: v for k, v in draft.items() if isinstance(k, tuple)}
        require(len(shifts) == 25, "Shift table")
        robust_300 += all(shifts.values())
        robust_200 += all(v for k, v in shifts.items() if max(map(abs, k)) <= 6)
    return dict(
        durations=len(sizes),
        frames=frames_seen,
        rechecked=len(sizes) * 5,
        windowsWithDifferentSamples=changed,
        bothDirections=tally,
        all200=robust_200,
        all300=robust_300,
    )


def check(folder):
    sources()
    reference = json.loads((DOCS / "hand-timing.json").read_bytes())
    rows, _ = records()
    events = {
        (p, s): sorted(Action(a, b, k) for k, g in enumerate(y, 1) for a, b in g.tolist())
        for p, s, y in annotated()
    }
    raw = [json.loads((folder / f"run{i}.json").read_bytes()) for i in (1, 2)]
    require(raw[0]["browser"] == raw[1]["browser"], "Different browser versions")
    passes = [compute(rows, r["trials"], events) for r in raw]
    for result in passes:
        for k, table in result["bothDirections"].items():
            require(
                table["both"] + table["original"] == reference["pooled"][k]["both"], "Baseline changed"
            )
    return dict(
        schema="sightline-hand-clock/1",
        source=reference["source"],
        browser=raw[0]["browser"],
        fps=30,
        dimensions=[160, 96],
        windows=len(rows),
        code={
            path: sha((ROOT / path).read_bytes().replace(b"\r\n", b"\n"))
            for path in (
                "ui/trackVideo.ts",
                "ui/handPictures.ts",
                "tools/merl/hand_clock.py",
                "tools/merl/hand_clock.mjs",
                "tools/merl/clock_score.py",
            )
        },
        differentDurations=sum(v != raw[1]["trials"][k] for k, v in raw[0]["trials"].items()),
        passes=passes,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=BASE / "hand-clock")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    data = check(args.folder)
    print(json.dumps(data, indent=2))
    if args.publish:
        save(DOCS / "hand-clock.json", data)


if __name__ == "__main__":
    main()
