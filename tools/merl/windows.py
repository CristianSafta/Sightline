"""Replay the three five-picture selectors on one common MERL Shopping clock.

Keep raw video, annotations and all per-event data private. This procedure
requires the research environment in tools/merl/README.md.
"""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
from collections import Counter, defaultdict
from contextlib import contextmanager
from hashlib import file_digest
from itertools import pairwise
from typing import NamedTuple

import cv2
import numpy as np

from tools.merl.chains import INSIDE, PRODUCT, REACH, SHELF, WITHDRAW
from tools.merl.prepare import BASE, DOCS, LABELS, ROOT, require, save, sha

PROTOCOL = "766d07cc87ad6783169de987335a5ac9bd51188c4b7d97760d4e46b1ca297883"
APPEARANCE = "83fce0452230317f6c6dbaa58f552456637dc404c8ba57e0212d436d74ba6e12"
MOTION = "17e4b7061a6ce0750aab880a0da6572754fb85203cdcec9b06bb15db6af392e2"
FOLDER = BASE / "windows"
EDITS = {"short_short": (15, 15), "short_long": (15, 75), "long_short": (75, 15), "long_long": (75, 75)}
EXCLUDE = ("no_shelf", "no_withdrawal", "join", "long")
METHODS = ("even", "motion", "poses")
MEASURES = ("reach", "withdraw", "both", "prior", "prior_both", "both_inside", "both_following")
PAIRS = (("poses", "even"), ("poses", "motion"), ("motion", "even"))
WARNINGS = ("unstable", "too-short", "low-motion")
SCALE = (320, 237)


class Action(NamedTuple):
    start: int
    end: int
    kind: int


class Chain(NamedTuple):
    prior: Action
    reach: Action
    inside: Action | None
    withdraw: Action
    following: Action | None


def linked(a, b):
    return 0 <= b.start - a.end <= 30


def chains(events, counts):
    """One disposition per reach in sorted annotations. Never skip an intervening action."""
    for i, event in enumerate(events):
        if event.kind != REACH:
            continue
        counts["reaches"] += 1
        prior = events[i - 1] if i else None
        if not prior or prior.kind != SHELF:
            counts["no_shelf"] += 1
            continue
        j = i + 1
        inside = events[j] if j < len(events) and events[j].kind == INSIDE else None
        j += int(inside is not None)
        if j >= len(events) or events[j].kind != WITHDRAW:
            counts["no_withdrawal"] += 1
            continue
        withdraw = events[j]
        if not all(linked(a, b) for a, b in pairwise(events[i - 1 : j + 1])):
            counts["join"] += 1
            continue
        if withdraw.end - event.start > 450:
            counts["long"] += 1
            continue
        following = events[j + 1] if j + 1 < len(events) else None
        if following and (following.kind not in (PRODUCT, SHELF) or not linked(withdraw, following)):
            following = None
        counts["events"] += 1
        yield Chain(prior, event, inside, withdraw, following)


def grid(first, last):
    """Nearest integer for nonnegative values with halves rounded up."""
    span = last - first
    intervals = max(4, (span * 12 + 15) // 30)
    require(4 <= span <= 600, "Unexpected window length")
    return [first + (i * span + intervals // 2) // intervals for i in range(intervals + 1)]


def edits(n, events, counts):
    for k, target in enumerate(chains(events, counts)):
        for edit, (pre, post) in EDITS.items():
            a, b = target.reach.start - pre, target.withdraw.end + post
            frames = grid(max(1, a), min(n, b))
            other = any(
                e.kind in (REACH, WITHDRAW, INSIDE)
                and e not in target
                and e.start <= frames[-1]
                and e.end >= frames[0]
                for e in events
            )
            yield dict(
                event=k,
                edit=edit,
                target=target,
                frames=frames,
                inside=target.inside is not None,
                following=target.following is not None,
                clipped=a < 1 or b > n,
                neighbour=other,
            )


def phases(events, target, frames):
    """A neighbouring reach with the same class is still the wrong occurrence."""
    role = {e: key for key, e in target._asdict().items() if e}
    result = []
    for t in frames:
        active = [e for e in events if e.start <= t <= e.end]
        hit = None
        if len(active) == 1 and active[0].start + 2 <= t <= active[0].end - 2:
            hit = role.get(active[0])
        result.append(hit)
    return result


def coverage(slots, *, ceiling=False):
    """Each hand outcome needs at most three positions out of four.

    For grid feasibility reserve the earliest picture, or the earliest
    qualifying inspection for the prior measures. All remaining needed roles
    may appear anywhere after that, with at least four samples to choose from.
    """
    require(len(slots) >= 5 if ceiling else len(slots) == 5, "Wrong slot count")
    remaining = slots[1:]
    reach, withdrawal = "reach" in remaining, "withdraw" in remaining
    both = reach and withdrawal
    opening = slots[:-4]
    prior = "prior" in opening
    after = slots[opening.index("prior") + 1 :] if prior else []
    return dict(
        reach=reach,
        withdraw=withdrawal,
        both=both,
        prior=prior,
        prior_both="reach" in after and "withdraw" in after,
        both_inside=both and "inside" in remaining,
        both_following=both and "following" in remaining,
    )


def measurement(events, window, result):
    frames = window["frames"]
    verify_selection(result, len(frames))
    code = phases(events, window["target"], frames)
    scores = {m: coverage([code[i] for i in result[m]]) for m in METHODS}
    scores["grid"] = coverage(code, ceiling=True)
    return dict(**window, picks=result, warning=result["warning"], scores=scores)


def verify_selection(result, n):
    require(set(result) == {*METHODS, "warning"}, "Unexpected selection")
    require(result["warning"] in (None, *WARNINGS), "Unknown warning")
    for m in METHODS:
        picks = result[m]
        require(
            len(picks) == 5
            and picks == sorted(set(picks))
            and all(type(i) is int and 0 <= i < n for i in picks),
            "Invalid five-picture selection",
        )
    require(result["even"] == [((n - 1) * i + 2) // 4 for i in range(5)], "Different spacing")


def sources():
    def stamp(path):
        return sha((ROOT / path).read_bytes().replace(b"\r\n", b"\n"))

    require(stamp("docs/visit-windows-protocol.md") == PROTOCOL, "Different protocol")
    require(stamp("ui/visitMoments.ts") == MOTION, "Different motion method")
    require(stamp("ui/visitSelection.ts") == APPEARANCE, "Different appearance method")
    return {
        path: stamp(path)
        for path in (
            "ui/visitMoments.ts",
            "ui/visitSelection.ts",
            "tools/customer/measure.mjs",
            "tools/customer/select.mjs",
            "tools/merl/windows.mjs",
        )
    }


@contextmanager
def selector():
    """Serial binary pipe to the feature picker. No files, service or parallel jobs."""
    with subprocess.Popen(
        ["node", str(ROOT / "tools/merl/windows.mjs")],
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as proc:

        def send(frames, cache):
            require(5 <= len(frames) <= 241 and frames == sorted(set(frames)), "Invalid sample times")
            header = [len(frames), *(i - frames[0] for i in frames)]
            proc.stdin.write(struct.pack(f"<{len(header)}H", *header))
            for i in frames:
                image = cache[i]
                require(
                    image.shape == (SCALE[1], SCALE[0], 4) and image.dtype == np.uint8,
                    "Invalid RGBA buffer",
                )
                proc.stdin.write(memoryview(image).cast("B"))
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        try:
            yield send
        finally:
            if proc.poll() is None:
                proc.stdin.write(b"\x00\x00")
                proc.stdin.close()
            require(proc.wait(timeout=30) == 0, "Picker failed")


def replay(cap, n, events, windows, send):
    """Decode each recording once. Free each selected image after its last use."""
    pending = Counter(i for w in windows for i in w["frames"])
    due = defaultdict(list)
    for w in windows:
        due[w["frames"][-1]].append(w)
    cache = {}
    for i in range(1, n + 1):
        require(cap.grab(), "Truncated recording")
        if i not in pending:
            continue
        ok, bgr = cap.retrieve()
        require(ok and bgr.shape == (680, 920, 3), "Unexpected camera")
        small = cv2.resize(bgr, SCALE, interpolation=cv2.INTER_AREA)
        cache[i] = cv2.cvtColor(small, cv2.COLOR_BGR2RGBA)
        for w in due.pop(i, ()):
            images = w["frames"]
            yield measurement(events, w, send(images, cache))
            for t in images:
                pending[t] -= 1
                if not pending[t]:
                    del pending[t], cache[t]
    require(not due and not pending and not cache and not cap.grab(), "Frame count mismatch")


def run():
    from tools.merl.after import annotated

    pinned = sources()
    cv2.setNumThreads(1)
    rows, counts, recordings = [], Counter(), {}
    with selector() as send:
        for p, s, groups in annotated():
            name = f"{p}_{s}"
            file = BASE / (name + "_crop.mp4")
            with file.open("rb") as f:
                recordings[name] = file_digest(f, "sha256").hexdigest()
            cap = cv2.VideoCapture(str(file), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
            try:
                require(
                    cap.isOpened() and [cap.get(i) for i in (3, 4, 5)] == [920, 680, 30],
                    "Different video",
                )
                n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                events = sorted(Action(a, b, k) for k, g in enumerate(groups, 1) for a, b in g.tolist())
                require(
                    len(events) == len(set(events)) and all(1 <= e.start <= e.end <= n for e in events),
                    "Duplicate or invalid annotation",
                )
                windows = list(edits(n, events, counts))
                rows.extend(
                    dict(person=p, session=s, **r) for r in replay(cap, n, events, windows, send)
                )
            finally:
                cap.release()
            print(len(recordings), "recordings processed", flush=True)
    require(sources() == pinned, "Sources changed during evaluation")
    FOLDER.mkdir(parents=True, exist_ok=True)
    save(FOLDER / "private.json", dict(sources=pinned, recordings=recordings, counts=counts, rows=rows))
    return summarize(rows, counts, pinned)


def group(rows):
    def totals(method):
        return {k: sum(r["scores"][method][k] for r in rows) for k in MEASURES}

    return dict(
        n=len(rows),
        **{k: sum(r[k] for r in rows) for k in ("inside", "following", "clipped")},
        warnings={k: sum(r["warning"] == k for r in rows) for k in WARNINGS},
        **{m: totals(m) for m in (*METHODS, "grid")},
    )


def comparisons(rows):
    people = sorted({r["person"] for r in rows})
    draws = np.random.default_rng(26122751).integers(len(people), size=(20000, len(people)))
    n = np.array([sum(r["person"] == p for r in rows) for p in people])
    denom = n[draws].sum(axis=1)
    result = {}
    for a, b in PAIRS:
        cases = Counter()
        delta = Counter()
        for row in rows:
            x, y = (row["scores"][k]["both"] for k in (a, b))
            cases["both" if x and y else a if x else b if y else "neither"] += 1
            delta[row["person"]] += int(x) - int(y)
        diffs = np.array([delta[p] for p in people])
        pct = 100 * diffs[draws].sum(axis=1) / denom
        result[a + "_minus_" + b] = dict(
            counts={k: cases[k] for k in ("both", a, b, "neither")},
            pp=round(100 * sum(delta.values()) / len(rows), 4),
            ci_pp=np.percentile(pct, [2.5, 97.5], method="linear").round(4).tolist(),
        )
    return result


def summarize(rows, counts, pinned):
    events = defaultdict(list)
    for r in rows:
        events[r["person"], r["session"], r["event"]].append(r)
    require(
        len(events) == counts["events"]
        and all(len(e) == 4 and {r["edit"] for r in e} == set(EDITS) for e in events.values()),
        "Missing or repeated edits",
    )
    return dict(
        schema="sightline-visit-windows/1",
        protocol=PROTOCOL,
        labels=LABELS,
        sources=pinned,
        people=len({r["person"] for r in rows}),
        recordings=len({(r["person"], r["session"]) for r in rows}),
        selection={k: counts[k] for k in ("reaches", *EXCLUDE, "events")},
        pooled=group(rows),
        edits={edit: group([r for r in rows if r["edit"] == edit]) for edit in EDITS},
        contexts={
            key: group([r for r in rows if r["neighbour"] == v])
            for key, v in (("isolated", False), ("neighbour", True))
        },
        every_edit={
            m: sum(all(r["scores"][m]["both"] for r in event) for event in events.values())
            for m in (*METHODS, "grid")
        },
        comparison=comparisons(rows),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create a missing aggregate only")
    args = parser.parse_args()
    data = run()
    path = DOCS / "visit-windows.json"
    if args.write and not path.exists():
        save(path, data)
    require(data == json.loads(path.read_bytes()), "Different timing results")
    print(data["pooled"])
    print(data["comparison"])
