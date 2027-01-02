"""Score saved browser picks against ShopBench development labels, without inference."""

import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from scripts.shopbench_run import select_cases
from sightline.encounters.models import sample_times
from sightline.media import FPS

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "demo" / "shopbench"
CAPTURE = ROOT / "docs" / "shopbench-frames.json"
REPORT = ROOT / "docs" / "shopbench-timing.json"
WINDOWS = ROOT / "docs" / "shopbench-windows.json"
SOURCES = ("actionSampler", "productTrack", "visitMoments", "visitSelection", "trackVideo")
METHODS = {
    "even5": ("Five even", 5),
    "motion": ("Motion picks", 5),
    "key": ("Key views", 5),
    "even12": ("Twelve even", 12),
}
ORIGINAL = {
    "browse": None,
    "stop_short": "attempt",
    "seated_grip": "touch",
    "lift_and_replace": "clearance",
}
REPEATED = {"two_misses_grip", "two_misses_return"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def check_selection(row, picks):
    last = row["frames"] - 1
    check(picks["id"] == row["id"] and picks["verified_frames"] == last + 1, "Missing clip or frame")
    for method, (_, budget) in METHODS.items():
        indices = picks[method]
        check(
            len(indices) == budget
            and all(type(i) is int and 0 <= i <= last for i in indices)
            and indices == sorted(set(indices))
            and indices[-1] == last,
            f"Invalid {method} frame indices for {row['id']}",
        )
    # Match Math.round at half ties, then check the 12 default ticks against the app.
    check(picks["even5"] == [(k * last + 2) // 4 for k in range(5)], "Changed five-frame clock")
    ticks = [round(i * 1000 / FPS) for i in picks["even12"]]
    check(ticks == sample_times(row["duration_ms"]), "Changed twelve-frame clock")
    check(picks["warning"] in (None, "low-motion", "unstable", "too-short"), "Unknown warning")
    if picks["fallback"]:
        check(picks["key"] == picks["motion"], "Invalid Key views fallback")
    else:
        check(not picks["warning"] and picks["key"][0] == 0, "Missing fallback or opening")


def opportunities(truth):
    """One set of eligible frame indices per event or temporary removal."""
    tracks = truth["tracks"]
    windows = {kind: [] for kind in ("touch", "lift", "attempt", "clearance")}
    out = {}
    for event in sorted(truth["events"], key=lambda e: e["start_ms"]):
        kind, product = event["kind"], event["product"]
        start, end = event["start_ms"], event["end_ms"]
        if kind in ("touch", "lift", "attempt"):
            phase = {i for i, t in enumerate(tracks) if start <= t["ms"] < end}
            check(phase, "Empty event window")
            windows[kind].append(phase)
        if kind == "lift":
            check(product not in out, "Second lift before a return")
            out[product] = start
        if kind == "return":
            check(product in out, "Return without a preceding lift of that product")
            departure = out.pop(product)
            # Compare Y directly so exact boundary equality survives floating-point subtraction.
            clear = set()
            for i, t in enumerate(tracks):
                if departure <= t["ms"] < start:
                    unit = t["units"][product]
                    if unit["xyz"][1] > 0.037 + 0.0305 and unit["pixels"] >= 80:
                        clear.add(i)
            # Keep the episode even if no frame passes both tests.
            windows["clearance"].append(clear)
    return windows


def coverage(scenario, windows, indices, *, unchanged=False):
    selected = set(indices)
    results = {k: [bool(selected & w) for w in group] for k, group in windows.items()}
    results["opening"] = [0 in selected]
    if len(results["attempt"]) >= 2:
        results["all_repeated"] = [all(results["attempt"])]
    if scenario in REPEATED:
        check(len(results["attempt"]) == 2, "Expected two short attempts")
        results["repeated"] = [all(results["attempt"])]
    if unchanged and results["clearance"]:
        results["unchanged"] = [all(results["clearance"])]
    if scenario in ORIGINAL:
        focus = ORIGINAL[scenario]
        # All validated schedules end on the final frame.
        results["original"] = [0 in selected and (focus is None or any(results[focus]))]
    return results


def intervals(windows):
    """Encode inclusive frame ranges for display without bridging gaps in visibility."""
    result = {}
    for kind, events in windows.items():
        ranges = []
        for event in events:
            previous = None
            for i in sorted(event):
                if previous is not None and i == previous + 1:
                    ranges[-1][1] = i
                else:
                    ranges.append([i, i])
                previous = i
        result[kind] = ranges
    return result


def verified_capture(capture, root, *, case_ids=None):
    raw = (root / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    cases = select_cases(manifest["cases"], "dev", case_ids)
    record = json.loads(capture.read_bytes())
    check(record["manifest_sha256"] == sha256(raw).hexdigest(), "Changed dataset")
    check(
        record["split"] == "dev"
        and record["fps"] == manifest["fps"] == FPS
        and record["frame_base"] == 0,
        "Wrong split or playback clock",
    )
    files = [f"ui/{name}.ts" for name in SOURCES]
    sources = {f: sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for f in files}
    check(sources == record["source_sha256"], "Picker source changed. Repeat browser selection.")
    for row, picks in zip(cases, record["cases"], strict=True):
        check_selection(row, picks)
    return cases, record


def verified_truth(root, row):
    path = root / "truth" / (row["id"] + ".json")
    data = path.read_bytes()
    check(sha256(data).hexdigest() == row["truth_sha256"], "Reference digest mismatch")
    truth = json.loads(data)
    clock = sample_times(row["duration_ms"], every_frame=True)
    check(
        truth["id"] == row["id"]
        and len(clock) == row["frames"]
        and [t["ms"] for t in truth["tracks"]] == clock,
        "Mismatched clip or frame clock",
    )
    return truth


def evaluate(capture=CAPTURE, root=DATA, *, timelines=None):
    cases, record = verified_capture(capture, root)
    counts = {method: Counter() for method in METHODS}
    totals, warnings = Counter(), Counter()
    for row, picks in zip(cases, record["cases"], strict=True):
        if picks["warning"]:
            warnings[picks["warning"]] += 1
        truth = verified_truth(root, row)
        windows = opportunities(truth)
        if timelines is not None:
            timelines.append(
                dict(
                    id=row["id"],
                    shopper=row["shopper"],
                    scenario=row["scenario"],
                    windows=intervals(windows),
                )
            )
        unchanged = all(p["initial"] == p["final"] for p in truth["products"])
        for method in METHODS:
            found = coverage(row["scenario"], windows, picks[method], unchanged=unchanged)
            if method == "even5":
                totals.update({k: len(v) for k, v in found.items()})
            counts[method].update({k: sum(v) for k, v in found.items()})
    return {
        "version": 1,
        "manifest_sha256": record["manifest_sha256"],
        "split": "dev",
        "clips": len(cases),
        "shoppers": len({r["shopper"] for r in cases}),
        "verified_frames": sum(r["verified_frames"] for r in record["cases"]),
        "fallbacks": sum(r["fallback"] for r in record["cases"]),
        "warnings": dict(warnings),
        "totals": dict(totals),
        "methods": [
            dict(id=key, label=name, budget=budget, hits=dict(counts[key]))
            for key, (name, budget) in METHODS.items()
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Compare with the saved summary without writing"
    )
    args = parser.parse_args()
    clips = []
    result = evaluate(timelines=clips)
    details = dict(manifest_sha256=result["manifest_sha256"], split="dev", clips=clips)
    if args.check:
        check(json.loads(REPORT.read_bytes()) == result, "Different coverage counts")
        check(json.loads(WINDOWS.read_bytes()) == details, "Different action windows")
    else:
        REPORT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
        WINDOWS.write_text(
            json.dumps(details, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n"
        )
    print(json.dumps(result))
