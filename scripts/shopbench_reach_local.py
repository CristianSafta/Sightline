"""Compare the five saved local variants on the same 42 ShopBench short-reach visits."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from scripts import shopbench_hand as hand
from scripts.benchmark_gaze import bootstrap, rate
from scripts.shopbench_run import select_cases
from scripts.shopbench_score import _gaze_summary, gaze, predictions
from sightline.encounters.models import sample_times
from tools.scene.shopbench.director import DATA, ROOT, SIZE

OUTPUT = ROOT / "output/shopbench"
CORRECTED = DATA.parent / "shopbench-reach"
VARIANTS = ("page", "gazelle", "page-dense", "gazelle-dense", "center")
PAIRED_FIELDS = (
    "scheduled",
    "changed_label",
    "ignored",
    "eligible",
    "original_hits",
    "corrected_hits",
    "original_mapped",
    "corrected_mapped",
    "original_false_away",
    "corrected_false_away",
    "original_unclear",
    "corrected_unclear",
    "gained",
    "lost",
    "lost_to_away",
    "lost_to_unclear",
    "changed_prediction",
)


def cohort(root: Path):
    blob = (root / "manifest.json").read_bytes()
    rows = select_cases(json.loads(blob)["cases"], split="dev")
    selected = {}
    for case in rows:
        truth, _ = hand.reference(root, case)
        if any(e["kind"] == "attempt" for e in truth["events"]):
            selected[case["id"]] = case, truth
    if len(selected) != 42:
        raise ValueError("Expected 42 development visits with at least one short reach.")
    return hashlib.sha256(blob).hexdigest(), selected


def load_run(runs, variant, digest, rows):
    directory = runs / variant
    meta = json.loads((directory / "_run.json").read_bytes())
    if meta["variant"] != variant:
        raise ValueError(f"Wrong variant in {directory}.")
    samples, normalized, metrics = {}, {}, []
    identity = set()
    dense = variant.endswith("-dense")
    cases = [case for case, _ in rows.values()]
    for case, (state, reading) in zip(cases, predictions(directory, cases, digest), strict=True):
        key = case["id"]
        if state != "complete":
            raise ValueError(f"Incomplete reading for {variant}/{key}.")
        reading.checked(case["duration_ms"], "local", every_frame=dense)
        identity.add((reading.model, reading.version, reading.device))
        receipt = json.loads((directory / "_status" / (key + ".json")).read_bytes())
        normalized[key] = receipt["normalized_sha256"]
        samples[key] = {s.ms: s for s in reading.gaze}
        labels = {g["ms"]: g for g in rows[key][1]["gaze"]}
        times = sample_times(case["duration_ms"], every_frame=dense)
        metrics.append(gaze(labels, reading, times, SIZE, hand.RADIUS))
    if len(identity) != 1:
        raise ValueError(f"Mixed models or devices in {directory}.")
    model, version, device = identity.pop()
    result = {
        "model": model,
        "version": version,
        "device": device,
        "pipeline_sha256": meta["pipeline_sha256"],
        "runner_sha256": meta["runner_sha256"],
        "gaze": _gaze_summary(metrics),
    }
    return result, samples, normalized


def evaluate(root, runs):
    digest, rows = cohort(root)
    variants, readings, overlap = {}, {}, {}
    inputs = None
    for name in VARIANTS:
        result, samples, normalized = load_run(runs, name, digest, rows)
        if inputs is not None and inputs != normalized:
            raise ValueError("The local variants used different normalized videos.")
        inputs = normalized
        variants[name], readings[name] = result, samples
    clocks = {}
    for dense in (False, True):
        report = hand.study(runs, root=root, case_ids=list(rows), dense=dense)
        for name in hand.MODELS:
            label = name + ("-dense" if dense else "")
            counts = variants[label]["gaze"]
            groups = [report["phases"][p] for p in ("opening", "approach", "attempt", "grip", "other")]
            if (
                sum(g["samples"] for g in groups) != counts["target"]
                or sum(g[name]["hits"] for g in groups) != counts["target_hits"]
            ):
                raise ValueError(f"{label} differs between gaze and phase counts.")
        clocks["dense" if dense else "standard"] = {
            k: report[k] for k in ("openings", "phases", "excluded", "any_before_motion") if k in report
        }
    for model in hand.MODELS:
        common = [
            s == readings[model + "-dense"][key][t]
            for key, samples in readings[model].items()
            for t, s in samples.items()
        ]
        overlap[model] = {"common": len(common), "identical": sum(common)}
    return (
        {
            "manifest_sha256": digest,
            "variants": variants,
            "hand": clocks,
            "overlap": overlap,
        },
        rows,
        readings,
    )


def matched_frames(original, corrected):
    """Group by the *same* target, clip and timestamp. Exclude changes of gaze eligibility."""
    if original.keys() != corrected.keys():
        raise ValueError("The case IDs differ between renders.")
    frames = {}
    for key, (case, old) in original.items():
        new_case, new = corrected[key]
        if any(case[k] != new_case[k] for k in ("shopper", "scenario", "frames", "duration_ms")) or any(
            old[k] != new[k] for k in ("first_look", "first_reach", "events", "products")
        ):
            raise ValueError(f"Visit or event mismatch for {key}.")
        windows = [e for e in old["events"] if e["kind"] == "attempt"]
        for a, b, track, pose in zip(
            old["gaze"], new["gaze"], old["tracks"], new["tracks"], strict=True
        ):
            if a["ms"] != b["ms"] or track["grip"] != pose["grip"]:
                raise ValueError(f"Frame timing or grip mismatch for {key}.")
            t = a["ms"]
            groups = ["overall"]
            if not t:
                groups.append("opening")
            if track["grip"]:
                groups.append("grip")
            if any(e["start_ms"] <= t < e["end_ms"] for e in windows):
                groups.append("attempt_window")
            groups.append("changed_wrist" if track["wrist"] != pose["wrist"] else "same_wrist")
            frames[key, t] = case["shopper"], a, a == b, groups
    return frames


def mark_peaks(positions, rows, frames):
    """Compare both movies at exactly the revised closest-hand frame of each attempt."""
    expected = {
        (key, e["start_ms"], e["end_ms"])
        for key, (_, truth) in rows.items()
        for e in truth["events"]
        if e["kind"] == "attempt"
    }
    for position in positions:
        key, index = position["id"], position["peak"]
        if key not in rows or not 0 <= index < rows[key][0]["frames"]:
            raise ValueError("Unknown peak frame.")
        time = rows[key][1]["gaze"][index]["ms"]
        match = [w for w in expected if w[0] == key and w[1] <= time < w[2]]
        if len(match) != 1:
            raise ValueError("Expected exactly one revised peak per short reach.")
        expected.remove(match[0])
        _, _, _, groups = frames[key, time]
        groups.append("corrected_peak")
    if expected:
        raise ValueError("Missing revised peaks.")


def hit(estimate, ref):
    if ref["state"] == "away":
        return estimate.state == "away"
    return (
        estimate.state == "target"
        and hand.distance((estimate.x, estimate.y), (ref["x"], ref["y"])) <= hand.RADIUS
    )


def paired(frames, before, after):
    """Count gains and losses on identical eligible labels with shopper-level resampling."""
    if before.keys() != after.keys():
        raise ValueError("Different prediction IDs.")
    groups = {}
    for key, readings in before.items():
        if readings.keys() != after[key].keys():
            raise ValueError(f"Different prediction clocks for {key}.")
        for t, first in readings.items():
            second = after[key][t]
            shopper, ref, unchanged, names = frames[key, t]
            for group in names:
                rows = groups.setdefault(group, {})
                counts = rows.setdefault(shopper, Counter())
                counts["scheduled"] += 1
                if not unchanged:
                    counts["changed_label"] += 1
                    continue
                if ref["state"] == "ignore":
                    counts["ignored"] += 1
                    continue
                a, b = hit(first, ref), hit(second, ref)
                counts["eligible"] += 1
                counts["original_hits"] += a
                counts["corrected_hits"] += b
                for render, sample in (("original", first), ("corrected", second)):
                    counts[f"{render}_mapped"] += sample.state == "target"
                    counts[f"{render}_unclear"] += sample.state == "unclear"
                    counts[f"{render}_false_away"] += ref["state"] == "target" and sample.state == "away"
                counts["gained"] += b and not a
                counts["lost"] += a and not b
                counts["lost_to_away"] += a and not b and second.state == "away"
                counts["lost_to_unclear"] += a and second.state == "unclear"
                counts["changed_prediction"] += (first.state, first.x, first.y) != (
                    second.state,
                    second.x,
                    second.y,
                )
    result = {}
    for name, rows in groups.items():
        n = np.array([v["eligible"] for v in rows.values()])
        diff = np.array([v["gained"] - v["lost"] for v in rows.values()])
        result[name] = {
            **{k: sum(v[k] for v in rows.values()) for k in PAIRED_FIELDS},
            "shoppers": int((n > 0).sum()),
            "delta": rate(int(diff.sum()), int(n.sum())),
            "ci95": bootstrap(diff, n, np.array(list(rows))) if (n > 0).sum() >= 2 else None,
        }
    return result


def compare(corrected_root, corrected_runs, original_runs):
    old, first, before = evaluate(DATA, original_runs)
    new, second, after = evaluate(corrected_root, corrected_runs)
    frames = matched_frames(first, second)
    if json.loads((corrected_root / "manifest.json").read_bytes())["parent"] != old["manifest_sha256"]:
        raise ValueError("The correction is based on a different original manifest.")
    mark_peaks(json.loads((corrected_root / "attempts.json").read_bytes()), second, frames)
    analyses = {}
    for variant in VARIANTS:
        a, b = old["variants"][variant], new["variants"][variant]
        if any(a[k] != b[k] for k in ("model", "version", "device", "runner_sha256")):
            raise ValueError(f"Different {variant} model, device or runner.")
        analyses[variant] = paired(frames, before[variant], after[variant])
    return {
        "version": 1,
        "split": "dev",
        "cases": len(first),
        "case_ids": sorted(first),
        "shoppers": len({c["shopper"] for c, _ in first.values()}),
        "frames": len(frames),
        "attempts": sum(e["kind"] == "attempt" for _, ref in first.values() for e in ref["events"]),
        "radius_px": round(hand.RADIUS, 5),
        "original": old,
        "corrected": new,
        "paired": analyses,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=CORRECTED)
    cli.add_argument("--runs-root", type=Path, default=OUTPUT / "reach/local")
    cli.add_argument("--original-runs", type=Path, default=OUTPUT / "phase1")
    cli.add_argument("--output", type=Path, default=OUTPUT / "reach/local-summary.json")
    cli.add_argument("--check", action="store_true", help="Verify the saved summary without rewriting.")
    args = cli.parse_args()
    result = compare(args.root, args.runs_root, args.original_runs)
    if args.check:
        if result != json.loads(args.output.read_bytes()):
            raise ValueError("The saved summary does not match the local records.")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(args.output)


if __name__ == "__main__":
    main()
