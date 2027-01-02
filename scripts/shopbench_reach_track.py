"""Compare the same seeded local tracker before and after correcting ShopBench short attempts."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from scripts import shopbench_track as track
from scripts.shopbench_run import ROOT, select_cases

SOURCE = ROOT / "demo/shopbench-reach"
OUT = ROOT / "output/shopbench/reach"
GROUP = ("shopper", "scenario", "frames", "duration_ms")


@contextmanager
def dataset(root):
    """Reuse the frozen tracker unchanged. Finish all workers before switching the input directory."""
    previous = track.DATA
    try:
        track.DATA = root
        yield
    finally:
        track.DATA = previous


def originals():
    manifest, cases = track.load_dev()
    affected = {}
    for case in cases:
        ref = track.labels(case)
        if any(e["kind"] == "attempt" for e in ref["events"]):
            affected[case["id"]] = (case, ref)
    if len(affected) != 42:
        raise ValueError("Expected exactly the 42 development clips with short attempts.")
    return manifest, affected


def corrected(source, old):
    raw = (source / "manifest.json").read_bytes()
    data = json.loads(raw)
    cases = select_cases(data["cases"], "dev")
    if (data["version"], data["fps"], data["width"], data["height"]) != (1, 12, 960, 540):
        raise ValueError("Expected the same ShopBench v1 clock and dimensions.")
    if len(cases) != len(data["cases"]) or {c["id"] for c in cases} != set(old):
        raise ValueError("Expected only the same 42 development clips.")
    pairs = {}
    for case in cases:
        key = case["id"]
        before, original = old[key]
        ref = track.labels(case)
        if any(case[field] != before[field] for field in GROUP) or case["sha256"] == before["sha256"]:
            raise ValueError(f"Visit identity changed or correction missing for {key}.")
        if ref["events"] != original["events"] or ref["products"] != original["products"]:
            raise ValueError(f"Expected the same units, opening centers and action windows for {key}.")
        for a, b in zip(original["tracks"], ref["tracks"], strict=True):
            if a["ms"] != b["ms"] or any(
                a["units"][p]["xyz"] != b["units"][p]["xyz"] for p in a["units"]
            ):
                raise ValueError(f"Clock or physical trajectory changed for {key}.")
        pairs[key] = (case, ref)
    return track.digest(raw), pairs


def measurements(manifest, records, work, jobs, *, prior=False, cached=False):
    """Reuse the original development tracks only with their exact source and implementation stamp."""
    stamp = track.identity(manifest)
    work.mkdir(exist_ok=True, parents=True)
    results = {}

    def measure(key):
        path = work / f"{key}.json"
        previous = track.WORK / path.name
        if cached or (prior and (path.is_file() or previous.is_file())):
            raw = (path if path.is_file() or not prior else previous).read_bytes()
            payload = json.loads(raw)
            if payload["id"] != key or payload["stamp"] != stamp:
                raise ValueError(f"Incompatible saved tracks for {key}.")
            if not path.is_file():
                path.write_bytes(raw)
            return payload["result"]
        result = track.predict(records[key][0])
        payload = dict(id=key, stamp=stamp, result=result)
        path.write_text(json.dumps(payload), encoding="utf-8")
        return result

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for i, (key, result) in enumerate(zip(records, pool.map(measure, records), strict=True), 1):
            results[key] = result
            print(f"{i}/{len(records)} {key}", flush=True)
    return results


def attempts(ref, result, decision):
    """Describe print tracking during the failed approach, even on clips with a later real pickup."""
    tracks = {p["id"]: t["points"] for p, t in zip(ref["products"], result["tracks"], strict=True)}
    for e in ref["events"]:
        if e["kind"] != "attempt":
            continue
        key = e["product"]
        frames = [i for i, t in enumerate(ref["tracks"]) if e["start_ms"] <= t["ms"] < e["end_ms"]]
        points = tracks[key]
        shifts = [track.distance(points[0], points[i]) for i in frames]
        observed = [d for d in shifts if d is not None]
        for i in frames:
            t = ref["tracks"][i]
            if t["grip"] is not None or t["units"][key]["xyz"] != ref["tracks"][0]["units"][key]["xyz"]:
                raise ValueError("Expected ungripped, stationary units during a short attempt.")
        yield dict(
            product=key,
            start_ms=e["start_ms"],
            frames=len(frames),
            observed=len(observed),
            gap=any(isinstance(points[i], str) for i in frames),
            false_shift=any(d >= track.MOVE for d in observed),
            false_return=decision["rule"] == "return" and decision["peak"] in frames,
            selected=any(i in decision["selected5"] for i in frames),
            even=any(i in track.even5(len(points)) for i in frames),
        )


def evaluate(records, results, prior=False):
    rows, cases, points, outcomes = {}, [], Counter(), Counter()
    archive = json.loads(track.REPORT.read_bytes())["cases"] if prior else {}
    for key, (case, ref) in records.items():
        result = results[key]
        decision = track.score_visit(ref, result)
        if prior and decision != archive[key]:
            raise ValueError(f"Original replay differs from the published result for {key}.")
        points.update(track.localization(ref, result))
        cases.append(case | {"units": len(ref["products"])})
        checks = list(attempts(ref, result, decision))
        for check in checks:
            outcomes.update({k: v for k, v in check.items() if k not in {"product", "start_ms"}})
            outcomes["windows"] += 1
        rows[key] = decision | {"attempts": checks}
    summary = track.summarize(list(rows.values()), cases, points)
    summary["attempts"] = dict(outcomes)
    return summary, rows


def compare(old, new):
    pairs = [(a, new[key]) for key, a in old.items()]
    windows = [(x, y) for a, b in pairs for x, y in zip(a["attempts"], b["attempts"], strict=True)]
    if len(windows) != 60:
        raise ValueError("Expected all 60 short attempts in the 42 visits.")

    def changes(items, field):
        return dict(
            original_only=sum(a[field] and not b[field] for a, b in items),
            corrected_only=sum(b[field] and not a[field] for a, b in items),
            both=sum(bool(a[field] and b[field]) for a, b in items),
        )

    return dict(
        changed_rule=sum(a["rule"] != b["rule"] for a, b in pairs),
        changed_selection=sum(a["selected5"] != b["selected5"] for a, b in pairs),
        clear_evidence=changes(pairs, "selected_hits"),
        attempts={k: changes(windows, k) for k in ("gap", "selected", "false_shift", "false_return")},
    )


def run(source=SOURCE, output=OUT, jobs=2, cached=False):
    original_manifest, old = originals()
    work = output / "track"
    with dataset(source):
        corrected_manifest, new = corrected(source, old)
        results = measurements(corrected_manifest, new, work, jobs, cached=cached)
    current_summary, current_rows = evaluate(new, results)
    baseline = measurements(original_manifest, old, work / "original", jobs, prior=True, cached=cached)
    prior_summary, prior_rows = evaluate(old, baseline, prior=True)
    report = dict(
        version=1,
        split="dev",
        original_manifest_sha256=original_manifest,
        corrected_manifest_sha256=corrected_manifest,
        settings=json.loads(track.REPORT.read_bytes())["settings"],
        tracker_sha256=track.digest(track.TRACKER.read_bytes()),
        bridge_sha256=track.digest(track.BRIDGE.read_bytes()),
        scope={
            "seeds": "Every front unit's opening center was supplied to the tracker.",
            "actions": "The tracker measures print motion and gaps. It has no touch or grip classifier.",
            "rule": "False alarms count return calls on no-lift controls. Unknown is an abstention.",
        },
        attempt_metrics={
            "windows": "Half-open scripted no-contact windows, including repeated attempts in paired endings.",
            "observed": "Frames with a position on the attempted unit's track, including wrong positions.",
            "gap": "Windows with at least one missing or rejected position on the attempted unit's track.",
            "false_shift": "Windows where the attempted unit appeared to move at least 16 analysis pixels.",
            "false_return": "Windows containing the full-visit return rule's peak citation.",
            "selected": "Windows represented in the five selected views.",
            "even": "Windows represented in five evenly spaced views.",
        },
        original=prior_summary,
        corrected=current_summary,
        paired=compare(prior_rows, current_rows),
    )
    details = {
        key: dict(scenario=case["scenario"], original=prior_rows[key], corrected=current_rows[key])
        for key, (case, _) in old.items()
    }
    (work / "comparison.json").write_text(json.dumps(details, indent=2) + "\n", encoding="utf-8")
    (output / "track-summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--cached", action="store_true", help="Reuse verified local prediction records.")
    args = parser.parse_args()
    print(json.dumps(run(jobs=args.jobs, cached=args.cached), indent=2))


if __name__ == "__main__":
    main()
