"""Recount cut timing and complete gestures using the browser's observed frame clock."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from itertools import pairwise

import numpy as np

from tools.merl.prepare import digest, require, save
from tools.merl.windows import Action, chains
from tools.shelf_events.cuts import FOLDER, PROTOCOL
from tools.shelf_events.predict import OUTPUT, SOURCE, stamp
from tools.shelf_events.score import DRAWS, index, intervals, measure, pair_counts, validate
from tools.shelf_events.short import REFERENCE, read_clips

BROWSER = FOLDER / "verified.json"
PUBLIC = SOURCE / "docs/edge-browser.json"
REPLAY_SHA = "59fad5335c408767a2b460ae64bd7bf64b42e3640397ebb89f4e053f5d7829cd"
BROWSER_SHA = "9b4a21648fb576bcb278dbe830ebea3b240103f900d986a8f582958d1bbf1343"
SOURCES = (
    "tools/shelf_events/browser.mjs",
    "tools/shelf_events/entry.mjs",
    "ui/edgeMotion.ts",
    "ui/trackVideo.ts",
    "ui/shelfScan.ts",
)
NAMES = ("full", "cuts", "chrome")
EDGES = (("cuts", "full"), ("chrome", "cuts"), ("chrome", "full"))
SEED = 27122689


def native(clip, result):
    """Map zero-based cut frames to one-based source time, keeping actual frame identities."""
    if "unreadable" in result:
        require(
            set(result) == {"unreadable"} and isinstance(result["unreadable"], str), "Invalid failure"
        )
        return []
    clock = result["frames"]
    require(
        5 <= len(clock) <= 241 and clock[0] == 0 and clock[-1] == clip["count"] - 1, "Missing endpoints"
    )
    require(
        all(type(t) is int for t in clock) and all(a < b for a, b in pairwise(clock)), "Unordered frames"
    )
    if "times" in result:
        require(
            all(
                type(us) is int and abs(us * 30 - f * 1000000) <= 60
                for us, f in zip(result["times"], clock, strict=True)
            ),
            "Different image time",
        )
    rows = []
    end = -1
    for choice in result["suggestions"]:
        selected = choice["picked"]
        require(
            len(selected) == 5
            and all(type(i) is int and i in clock for i in selected)
            and selected == sorted(set(selected)),
            "Frame not in sequence",
        )
        require(type(choice["clipped"]) is bool and selected[1] > end, "Reused peak")
        end = selected[3]
        pictures = [t + clip["start"] + 1 for t in selected]
        rows.append(
            dict(cue=pictures[1], picked=pictures, backward=pictures[3], clipped=choice["clipped"])
        )
    return rows


def collect():
    manifest = read_clips()
    inputs = {p: stamp(SOURCE / p) for p in SOURCES}
    results = {}
    version = None
    for recording in manifest:
        first = True
        for clip in recording["clips"]:
            receipt = json.loads((FOLDER / "browser" / (clip["file"] + ".json")).read_bytes())
            require(
                receipt["digest"] == clip["sha"] and receipt["config"]["inputs"] == inputs,
                "Different browser input or method",
            )
            current = receipt["config"]["browser"]
            if version is None:
                version = current
            require(version == current, "Different browser versions")
            result = receipt["result"]
            rows = native(clip, result)
            if "unreadable" not in result:
                require(
                    "times" in result and result["checked"] == (5 if first and rows else 0),
                    "Missing PNG or time check",
                )
            if rows:
                first = False
            results[clip["file"]] = result
    require(len(results) == 245, "Duplicate or missing clip")
    return dict(protocol=PROTOCOL, version=version, inputs=inputs, results=results)


def compare(clips, browser, replay):
    counts = Counter(clips=0, clock_equal=0, agreed=0, unreadable=0, reopened=0, fully_equal=0)
    small = {name: Counter(pictures=0, empty=0, multiple=0, nonempty=0, offers=0) for name in NAMES[1:]}
    answers = {name: [] for name in NAMES[1:]}
    for clip in clips:
        counts["clips"] += 1
        name = clip["file"]
        a, b = replay[name], browser[name]
        failed = "unreadable" in b
        counts["unreadable"] += int(failed)
        counts["clock_equal"] += int(not failed and a["frames"] == b["frames"])
        counts["reopened"] += b.get("checked", 0)
        matching = []
        for arm, result in (("cuts", a), ("chrome", b)):
            rows = native(clip, result)
            answers[arm].extend(rows)
            small[arm].update(
                pictures=len(result.get("frames", [])),
                empty=int(not rows),
                nonempty=int(bool(rows)),
                multiple=int(len(rows) > 1),
                offers=len(rows),
            )
            matching.append({tuple(r["picked"]) for r in rows})
        if not failed:
            counts["agreed"] += len(matching[0] & matching[1])
            counts["fully_equal"] += int(matching[0] == matching[1])
    return counts, small, answers


def confidence(deltas, people):
    src = np.array([[people[p][key] for key in ("events", *NAMES)] for p in sorted(people)])
    rng = np.random.default_rng(SEED)
    draws = src[rng.integers(0, len(src), size=(DRAWS, len(src)))].sum(axis=1)
    out = {}
    for a, b in EDGES:
        key = f"{a}-{b}"
        counts = deltas[key]
        child = draws[:, 1 + NAMES.index(a)] - draws[:, 1 + NAMES.index(b)]
        samples = np.divide(100 * child, draws[:, 0], out=np.full(DRAWS, np.nan), where=draws[:, 0] > 0)
        out[key] = dict(
            **counts,
            delta_pp=round(100 * (counts["gain"] - counts["loss"]) / sum(counts.values()), 4),
            interval=intervals(samples),
        )
    return out


def score():
    from tools.merl.after import annotated

    manifest = read_clips()
    verified = json.loads(BROWSER.read_bytes())
    replay = json.loads(REFERENCE.read_bytes())
    require(digest(verified) == BROWSER_SHA and digest(replay) == REPLAY_SHA, "Results changed")
    require(collect() == verified, "Different browser receipts")
    browser = verified["results"]
    require(set(replay) == set(browser), "Missing fragment")
    full = json.loads(OUTPUT.read_bytes())
    validate(full)
    clocks = Counter()
    population = Counter()
    costs = {name: Counter() for name in NAMES[1:]}
    arms = {name: dict(cost=Counter(), score=Counter(), intact=Counter()) for name in NAMES}
    deltas = defaultdict(Counter)
    people = defaultdict(Counter)
    for rec, original, (p, s, groups) in zip(manifest, full["recordings"], annotated(), strict=True):
        require(
            rec["key"] == [p, s] == original["key"] and rec["video"] == original["video"],
            "Source mismatch",
        )
        clips = rec["clips"]
        require(sum(c["count"] for c in clips) == original["frames"], "Different timeline")
        counts, small, rows = compare(clips, browser, replay)
        clocks.update(counts)
        for m in small:
            costs[m].update(small[m])
        rows["full"] = original["methods"]["edge46"]
        events = sorted(Action(int(a), int(b), k) for k, g in enumerate(groups, 1) for a, b in g)
        targets = {t.reach: t for t in chains(events, population)}
        fit = {
            r: t
            for r, t in targets.items()
            if any(
                c["start"] < t.prior.start and t.withdraw.end <= c["start"] + c["count"] for c in clips
            )
        }
        population["intact"] += len(fit)
        people[p]["events"] += len(targets)
        winners = {}
        for m, raw in rows.items():
            proposals = index(raw, original["frames"])
            result, _ = measure(m, proposals, events, targets)
            subset, _ = measure(m, proposals, events, fit)
            arms[m]["cost"].update(result.costs)
            arms[m]["score"].update(result.stats)
            arms[m]["intact"].update(subset.stats)
            winners[m] = result.success
            people[p][m] += len(result.success)
        for a, b in EDGES:
            deltas[f"{a}-{b}"].update(pair_counts(winners[a], winners[b], len(targets)))
    require(
        population["events"] == 138 and population["reaches"] == 425 and len(people) == 15,
        "Changed population",
    )
    return dict(
        protocol=PROTOCOL,
        verified=BROWSER_SHA,
        replay=REPLAY_SHA,
        browser=verified["version"],
        counts=population,
        clock=clocks,
        clips=costs,
        arms=arms,
        comparison=confidence(deltas, people),
        seed=SEED,
        draws=DRAWS,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--seal", action="store_true")
    modes.add_argument("--publish", action="store_true")
    options = parser.parse_args()
    if options.seal:
        evidence = collect()
        save(BROWSER, evidence)
        print("Browser digest", digest(evidence))
    else:
        value = score()
        save(PUBLIC, value)
        print("Aggregate digest", digest(value))
