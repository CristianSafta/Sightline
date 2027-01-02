"""Compare blind selections on matched original and corrected development videos."""

import argparse
import json
from collections import Counter, defaultdict

from scripts.shopbench_frames import (
    CAPTURE,
    DATA,
    METHODS,
    REPEATED,
    ROOT,
    check,
    coverage,
    intervals,
    opportunities,
    verified_capture,
    verified_truth,
)
from tools.scene.shopbench.director import Visit

CORRECTED = ROOT / "demo/shopbench-reach"
OUT = ROOT / "output/shopbench/reach"
FRAMES = OUT / "frames"


def delta(original, corrected):
    pairs = list(zip(original, corrected, strict=True))
    return dict(
        n=len(pairs),
        original=sum(original),
        corrected=sum(corrected),
        gained=sum(not a and b for a, b in pairs),
        lost=sum(a and not b for a, b in pairs),
    )


def paired_windows(before, after, original, corrected):
    for key in ("id", "shopper", "scenario", "frames", "duration_ms", "pair"):
        check(before[key] == after[key], f"Changed {key} for {before['id']}")
    check(before["sha256"] != after["sha256"], "Unchanged near-miss video")
    visit = Visit(int(before["shopper"][1:]) - 1, before["scenario"])
    check(visit.id == before["id"] and visit.split == "dev", "Unexpected scene or split")
    check(visit.pair == before["pair"] and visit.frames == before["frames"], "Wrong pair or duration")
    check(original["events"] == corrected["events"] == visit.events, "Action labels changed")
    windows = opportunities(original)
    check(windows == opportunities(corrected), "Different opportunities in corrected clip")
    # The same narrow time interval spans the old pause and the new reversal.
    # Keep the surrounding rest intervals local to this attempt.
    windows.update(reversal=[], before=[], after=[])
    for i, a in enumerate(visit.actions):
        if a.kind == "short":
            left = visit.actions[i - 1].end if i else 0
            right = visit.actions[i + 1].start if i + 1 < len(visit.actions) else visit.frames - 1
            windows["reversal"].append(set(range(a.close, a.release + 1)))
            windows["before"].append(set(range(left, a.start + 1)))
            windows["after"].append(set(range(a.end, right + 1)))
    check(windows["reversal"], "Expected a near miss")
    for turn, attempt in zip(windows["reversal"], windows["attempt"], strict=True):
        check(turn <= attempt, "Reversal outside the attempt")
    return windows


def score(clips, picks, method):
    hits, pairs = defaultdict(list), defaultdict(dict)
    for clip, (row, windows) in clips.items():
        scenario = row["scenario"]
        found = coverage(scenario, windows, picks[clip][method])
        for metric in ("attempt", "reversal", "touch", "lift", "clearance", "all_repeated", "repeated"):
            hits[metric].extend(found.get(metric, []))
        for seen in zip(found["before"], found["attempt"], found["after"], strict=True):
            hits["bracketed"].append(all(seen))
        if scenario in REPEATED:
            # Require a picture of each attempt and a picture that could
            # distinguish the grip from a full removal. All picks include the end.
            ending = "touch" if scenario == "two_misses_grip" else "clearance"
            (both,), (discriminator,) = found["repeated"], found[ending]
            pairs[row["pair"]][scenario] = (both, discriminator)
    for pair, endings in pairs.items():
        check(pair and set(endings) == REPEATED, "Incomplete matched pair")
        hits["matched_pairs"].append(all(both for both, _ in endings.values()))
        hits["ending_pairs"].append(all(cue for _, cue in endings.values()))
        hits["sequence_pairs"].append(all(both and cue for both, cue in endings.values()))
    return hits


def compare():
    after, revised = verified_capture(FRAMES / "corrected.json", CORRECTED)
    ids = [r["id"] for r in after]
    before, previous = verified_capture(FRAMES / "original.json", DATA, case_ids=ids)
    check(len(ids) == 42 and len({r["shopper"] for r in after}) == 6, "Expected the full correction")
    for key in ("browser", "playwright", "typescript"):
        check(previous[key] == revised[key], f"Different {key} versions")
    old, new = ({p["id"]: p for p in record["cases"]} for record in (previous, revised))
    archived = json.loads(CAPTURE.read_bytes())
    check(previous["manifest_sha256"] == archived["manifest_sha256"], "Changed original benchmark")
    revision = json.loads((CORRECTED / "manifest.json").read_bytes())
    check(revision["parent"] == previous["manifest_sha256"], "Wrong correction baseline")
    peaks = defaultdict(list)
    for attempt in json.loads((CORRECTED / "attempts.json").read_bytes()):
        peaks[attempt["id"]].append(attempt["peak"])
    check(set(peaks) == set(ids), "Mismatched approach measurements")
    rows = {r["id"]: r for r in after}
    clips, details = {}, []
    for row in before:
        key = row["id"]
        windows = paired_windows(
            row, rows[key], verified_truth(DATA, row), verified_truth(CORRECTED, rows[key])
        )
        for peak, turn in zip(peaks[key], windows["reversal"], strict=True):
            check(peak in turn, "Closest corrected approach outside the reversal interval")
        clips[key] = (row, windows)
        details.append(
            dict(
                id=key,
                shopper=row["shopper"],
                scenario=row["scenario"],
                pair=row["pair"],
                windows=intervals(windows),
            )
        )
    methods = {}
    for method in METHODS:
        a, b = score(clips, old, method), score(clips, new, method)
        changed = sum(old[i][method] != new[i][method] for i in ids)
        if method in {"even5", "even12"}:
            check(not changed, "A fixed clock changed between versions")
        methods[method] = dict(changed_clips=changed, **{k: delta(a[k], b[k]) for k in a})
    check(methods["even5"]["matched_pairs"]["n"] == 6, "Expected six pairs")
    groups = {"original": old, "corrected": new}
    summary = dict(
        split="dev",
        clips=len(ids),
        shoppers=6,
        verified_frames_each=sum(r["frames"] for r in before),
        original_manifest=previous["manifest_sha256"],
        corrected_manifest=revised["manifest_sha256"],
        reproduced_original=sum(p == old.get(p["id"]) for p in archived["cases"]),
        fallbacks={label: sum(p["fallback"] for p in group.values()) for label, group in groups.items()},
        warnings={
            label: dict(Counter(p["warning"] for p in group.values() if p["warning"]))
            for label, group in groups.items()
        },
        methods=methods,
    )
    return summary, details


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the saved results without writing")
    args = parser.parse_args()
    summary, details = compare()
    for path, content in ((OUT / "frames-summary.json", summary), (FRAMES / "windows.json", details)):
        if args.check:
            check(json.loads(path.read_bytes()) == content, f"Updated results for {path.name}")
        else:
            path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary))
