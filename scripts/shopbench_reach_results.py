"""Offline, paired scoring of the revised ShopBench development visits."""

import argparse
import json
import shutil
import time
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import median

from scripts import shopbench_phase2 as base
from scripts import shopbench_reach_astra as run
from scripts import shopbench_score as sc
from scripts.shopbench_phase2_results import RADIUS, SIZE, ending, kinds_only, normalize_labels
from scripts.shopbench_reach_control import summary as summarize_control
from scripts.shopbench_run import _read_video, _sha
from sightline.encounters.models import sample_times

DOCS = base.ROOT / "docs"
ARCHIVE = DOCS / "shopbench-reach-readings.json"
REPORT = DOCS / "shopbench-reach.json"
LABELS = ("original", "corrected")


def load(path):
    return json.loads(path.read_bytes())


def pack(data):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()


def recordings(dev, partial=False):
    if not partial:
        rows = base.ledger(dev, run.OUT)
        if base.total(rows) > run.LIMIT or len(rows) != 51:
            raise ValueError("Need all 51 receipts within budget.")
    entries = []
    for m in base.VERSIONS:
        for src in sorted((run.OUT / m / "_status").glob("*.json")):
            r = load(src)
            if not r.get("retired"):
                if partial:
                    continue
                raise ValueError("Unresolved receipt")
            clip = src.stem
            local = load(run.ROOT / "local/page/_status" / src.name)
            if (
                r["normalized_sha256"] != local["normalized_sha256"]
                or r["sha256"] != dev[clip]["sha256"]
            ):
                raise ValueError("Different normalized inputs")
            payload = (src.parents[1] / src.name).read_bytes()
            if r["prediction_sha256"] != _sha(payload) or r["state"] != "complete":
                raise ValueError("Invalid reading")
            entries.append(
                dict(
                    id=clip,
                    mode=m,
                    sha256=r["sha256"],
                    reading=json.loads(payload),
                    elapsed_ms=r["elapsed_ms"],
                )
            )
    return dict(manifest_sha256=run.SOURCE, entries=entries)


def review(row, case, truth):
    if row["sha256"] != case["sha256"]:
        raise ValueError("Wrong source movie")
    raw = sc._reading(pack(row["reading"]), case)
    base.validate(raw, row["mode"], case)
    if raw.events is None or not raw.gaze:
        raise ValueError("Incomplete result")
    events, changes = normalize_labels(raw.events, truth["products"])
    acts = sc.actions(truth, events)
    expected = truth["events"]
    first_reach = min(
        (e["start_ms"] for e in expected if e["kind"] == "reach"), default=case["duration_ms"]
    )
    premature = [e for e in events if e.kind in ("touch", "lift") and e.ms < first_reach]
    windows = [e for e in expected if e["kind"] == "attempt"]
    attempts = [j not in acts.missed for j, e in enumerate(expected) if e["kind"] == "attempt"]
    claimed = [e.product for e in sorted(events, key=lambda e: e.ms) if e.kind == "attempt"]
    order = claimed == [e["product"] for e in windows]
    # None of the seven revised scenarios contains a scripted inspection.
    # This identifies the type of mismatch without changing the published metric.
    extra_inspect = (
        not acts.exact_path
        and not acts.expected["inspect"]
        and bool(acts.reported["inspect"])
        and sc.actions(truth, [e for e in events if e.kind != "inspect"]).exact_path
    )
    times = sample_times(case["duration_ms"])
    g = {s["ms"]: s for s in truth["gaze"]}
    gaze = sc.gaze(g, raw, times, SIZE, RADIUS)
    hits = sc.gaze(
        g,
        raw.model_copy(update={"video": None}),
        [t for t in times if any(e["start_ms"] <= t < e["end_ms"] for e in windows)],
        SIZE,
        RADIUS,
    )
    paired = ending(case["scenario"], truth, events, acts)["strict"] if case["pair"] else None
    coverage = sc.sampled_windows(truth, raw)
    if coverage is None:
        raise ValueError("Missing frame schedule")
    scores = dict(
        attempts=len(attempts),
        sampled_attempts=coverage["attempt"],
        reported=acts.reported["attempt"],
        matched=acts.matched["attempt"],
        timed_attempts=kinds_only(truth, events).matched["attempt"],
        attempts_in_order=order,
        early_contacts=bool(premature),
        clean=order and not premature and all(attempts),
        true_touches=acts.expected["touch"],
        touch_reports=acts.reported["touch"],
        grip_visits=bool(acts.expected["touch"]),
        grips_found=sum(
            any(
                e.kind == "touch"
                and e.product == item["product"]
                and expected[j - 1]["start_ms"] <= e.ms < item["end_ms"]
                for e in events
            )
            for j, item in enumerate(expected)
            if item["kind"] == "touch"
        ),
        outcome=acts.outcomes,
        path=acts.exact_path,
        extra_inspection_only=extra_inspect,
        expected_events=acts.expected.total(),
        reported_events=acts.reported.total(),
        matched_events=acts.matched.total(),
        inspections=acts.reported["inspect"],
        gaze_hits=gaze["hits"],
        gaze_n=gaze["eligible"],
        reach_gaze_hits=hits["hits"],
        reach_gaze_n=hits["eligible"],
        package_errors=sum(x["package_mismatch"] for x in changes),
        warnings=bool(raw.warnings),
        requests=raw.requests,
        deleted=bool(raw.video and raw.video.remote_deleted),
    )
    return dict(
        scores=scores,
        attempt_hits=attempts,
        strict=paired,
        model=raw.model,
        claims=[
            dict(kind=e.kind, ms=e.ms, product=e.product, detail=e.detail, label=original.product)
            for e, original in zip(events, raw.events, strict=True)
            if e.kind in sc.KINDS
        ],
    )


def tally(cases, mode, label):
    counts = Counter()
    pairs = defaultdict(list)
    for case in cases:
        result = case["methods"][mode][label]
        counts.update({k: int(v) for k, v in result["scores"].items()})
        if case["pair"]:
            pairs[case["pair"]].append(result["strict"])
    complete = [p for p in pairs.values() if len(p) == 2]
    return dict(
        counts,
        pairs=len(complete),
        strict_pairs=sum(all(p) for p in complete),
        timed_f1=round(
            2 * counts["matched_events"] / (counts["expected_events"] + counts["reported_events"]), 5
        ),
    )


def changes(cases, mode):
    def compare(pairs):
        return dict(gained=sum(not a and b for a, b in pairs), lost=sum(a and not b for a, b in pairs))

    raw = [r["methods"][mode] for r in cases]
    result = {
        key: compare([(r["original"]["scores"][key], r["corrected"]["scores"][key]) for r in raw])
        for key in ("path", "outcome", "early_contacts", "clean")
    }
    result["attempts"] = compare(
        [
            p
            for r in raw
            for p in zip(r["original"]["attempt_hits"], r["corrected"]["attempt_hits"], strict=True)
        ]
    )
    return result


def study(dev, recorded, partial=False, root=run.DATA):
    original = base.cases()
    old_bytes = (DOCS / "shopbench-phase2-readings.json").read_bytes()
    if _sha(old_bytes) != load(DOCS / "shopbench-phase2.json")["recordings_sha256"]:
        raise ValueError("Changed originals")
    past = {(r["mode"], r["id"]): r for r in json.loads(old_bytes)["entries"] if r["id"] in dev}
    current = {(r["mode"], r["id"]): r for r in recorded["entries"]}
    if (
        recorded["manifest_sha256"] != run.SOURCE
        or len(current) != len(recorded["entries"])
        or not current.keys() <= past.keys()
        or (not partial and current.keys() != past.keys())
    ):
        raise ValueError("Expected a paired rerun of the same cases")
    checks = defaultdict(list)
    for row in load(root / "attempts.json"):
        checks[row["id"]].append(row)
    visits = []
    for cid, case in dev.items():
        first = sc._reference(base.DATA, original[cid])
        second = sc._reference(root, case)
        if any(first[k] != second[k] for k in ("events", "gaze", "camera", "products")):
            raise ValueError("Different tasks")
        events = [{k: e[k] for k in ("kind", "product", "start_ms", "end_ms")} for e in second["events"]]
        methods = {}
        for m in base.VERSIONS:
            key = m, cid
            if key not in current:
                continue
            a = review(past[key], original[cid], first)
            b = review(current[key], case, second)
            if a["model"] != b["model"]:
                raise ValueError("Resolved model differs")
            methods[m] = dict(original=a, corrected=b)
        visits.append(
            dict(
                id=cid,
                shopper=case["shopper"],
                scenario=case["scenario"],
                pair=case["pair"],
                frames=case["frames"],
                peaks=checks[cid],
                events=events,
                methods=methods,
            )
        )

    def summarize_group(m, selected):
        spent = sum(Decimal(str(current[m, v["id"]]["reading"]["cost_usd"])) for v in selected)
        return dict(
            clips=len(selected),
            cost=float(spent),
            changes=changes(selected, m),
            **{k: tally(selected, m, k) for k in LABELS},
        )

    summaries = {}
    for m in base.VERSIONS:
        selected = [v for v in visits if m in v["methods"]]
        if selected:
            summaries[m] = dict(planned=sum(j == m for j, _ in past), **summarize_group(m, selected))
    common = [v for v in visits if v["methods"].keys() == base.VERSIONS.keys()]
    total = sum(Decimal(str(c["reading"]["cost_usd"])) for c in current.values())
    if total > run.LIMIT:
        raise ValueError("Exceeded new cap")
    return dict(
        version="1.1",
        original=base.SOURCE,
        corrected=run.SOURCE,
        readings=len(current),
        planned=len(past),
        cost=float(total),
        limit=float(run.LIMIT),
        methods=summaries,
        shared={m: summarize_group(m, common) for m in base.VERSIONS} if common else {},
        visits=visits,
    )


def revised_totals(summaries):
    """Update the old study by subtraction/addition. No changed inputs are reused."""
    published = load(DOCS / "shopbench-phase2.json")["methods"]
    results = {}
    for method, pair in summaries.items():
        if pair["clips"] != pair["planned"]:
            raise ValueError("Incomplete overlap")
        previous = published[method]
        acts = previous["actions"]

        def delta(key, pair=pair):
            return pair["corrected"][key] - pair["original"][key]

        matched = acts["matched"] + delta("matched_events")
        reported = acts["reported"] + delta("reported_events")
        expected = acts["expected"] + delta("expected_events")
        results[method] = dict(
            fresh=pair["clips"],
            reused=previous["clips"] - pair["clips"],
            total=previous["clips"],
            path=acts["exact_paths"] + delta("path"),
            outcome=acts["exact_outcomes"] + delta("outcome"),
            attempts=acts["by_kind"]["attempt"]["expected"],
            matched_attempts=acts["by_kind"]["attempt"]["matched"] + delta("matched"),
            timed_f1=round(2 * matched / (expected + reported), 5),
            gaze_hits=previous["gaze"]["hits"] + delta("gaze_hits"),
            gaze_n=previous["gaze"]["eligible"] + delta("gaze_n"),
        )
    return results


def local_evidence():
    return {k: load(run.ROOT / (k + "-summary.json")) for k in ("local", "frames", "track")} | {
        "control": load(run.ROOT / "control-readings.json"),
        "motion": load(run.ROOT / "motion-comparison.json"),
    }


def local_comparisons(local):
    """Keep the historical phase split separate from the timed action windows."""
    output = {}
    for schedule, report in (("dense", "shopbench-dense"), ("standard", "shopbench-dev")):
        past = load(DOCS / (report + ".json"))
        if past["manifest_sha256"] != base.SOURCE or past["overall"]["clips"] != 144:
            raise ValueError("Different development baseline")
        approach = [local[k]["hand"][schedule]["phases"]["attempt"] for k in LABELS]
        for model in ("page", "gazelle"):
            name = model + ("-dense" if schedule == "dense" else "")
            orig, new = approach
            phase = dict(eligible=orig["samples"])
            if orig["samples"] != new["samples"]:
                raise ValueError("Different approach windows")
            overall = dict(eligible=past["overall"]["eligible"])
            paired = local["paired"][name]["overall"]
            for metric, field in (("hits", "hits"), ("false_away", "away")):
                phase["original_" + metric] = orig[model][field]
                phase["corrected_" + metric] = new[model][field]
                total = past["overall"][model][metric]
                overall["original_" + metric] = total
                overall["corrected_" + metric] = (
                    total + paired["corrected_" + metric] - paired["original_" + metric]
                )
            output[name] = dict(approach=phase, development=overall)
    return output


def local_results(saved):
    local, frames, track = (saved[k] for k in ("local", "frames", "track"))
    for k, digest in zip(LABELS, (base.SOURCE, run.SOURCE), strict=True):
        if not (
            local[k]["manifest_sha256"]
            == frames[k + "_manifest"]
            == track[k + "_manifest_sha256"]
            == digest
        ):
            raise ValueError("Different local source")
    return dict(
        local=local["paired"],
        local_comparisons=local_comparisons(local),
        wrist_degrees={k: median(item[k] for item in saved["motion"]) for k in LABELS},
        frames=frames["methods"],
        track={k: track[k] for k in LABELS},
        control=summarize_control(saved["control"]),
    )


def reach_cases(root):
    """Recover the same development manifest from the subset or the complete release."""
    blob = (root / "manifest.json").read_bytes()
    if _sha(blob) == "62ea5cf7a2331c385a091dd38561bab34e3af65b9838f44be764bb24f9464c08":
        manifest = json.loads(blob)
        previous = base.cases()
        manifest["cases"] = [
            c
            for c in manifest["cases"]
            if c["split"] == "dev" and c["sha256"] != previous[c["id"]]["sha256"]
        ]
        blob = (json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode()
    if _sha(blob) != run.SOURCE:
        raise ValueError("Unexpected correction")
    return {r["id"]: r for r in json.loads(blob)["cases"] if r["split"] == "dev"}


def collect(partial=False, check=False, root=run.DATA):
    dev = reach_cases(root)
    if check:
        original = base.cases()
        for cid, case in dev.items():
            _read_video(base.DATA, original[cid])
            _read_video(root, case)
    archive = load(ARCHIVE) if check else recordings(dev, partial)
    result = study(dev, archive, partial, root)
    if not partial:
        if not check:
            archive["local_evidence"] = local_evidence()
        result["recordings_sha256"] = _sha(pack(archive))
        result.update(local_results(archive["local_evidence"]))
        result["combined"] = revised_totals(result["methods"])
        if check:
            if result != load(REPORT) or _sha(ARCHIVE.read_bytes()) != result["recordings_sha256"]:
                raise ValueError("Score or archive changed")
        else:
            ARCHIVE.write_bytes(pack(archive))
            REPORT.write_bytes(pack(result))
    if not check:
        template = base.ROOT / "tools/scene/shopbench/reach_review.html"
        if (
            not (run.ROOT / "index.html").exists()
            or (run.ROOT / "index.html").read_bytes() != template.read_bytes()
        ):
            shutil.copyfile(template, run.ROOT / "index.html")
        temp = run.ROOT / "review.pending"
        temp.write_bytes(b"window.drawStudy(" + pack(result) + b")\n")
        temp.replace(run.ROOT / "review.js")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    args = cli.add_mutually_exclusive_group()
    args.add_argument("--partial", action="store_true")
    args.add_argument("--check", action="store_true")
    args.add_argument("--watch", action="store_true")
    cli.add_argument(
        "--root", type=Path, default=run.DATA, help="Development subset or v1.1 release for --check"
    )
    opts = cli.parse_args()
    if not opts.check and opts.root != run.DATA:
        cli.error("--root is only available for offline verification with --check")
    if opts.watch:
        while True:
            result = collect(partial=True)
            print(result["readings"], "readings,", result["cost"], "USD", flush=True)
            if result["readings"] == result["planned"] or not (run.OUT / "_in_progress").exists():
                break
            time.sleep(20)
    else:
        result = collect(opts.partial, opts.check, opts.root.resolve())
    print(result["readings"], "readings,", result["cost"], "USD")
    for m, r in result["methods"].items():
        print(
            m,
            r["clips"],
            {k: [r[v][k] for v in LABELS] for k in ("matched", "early_contacts", "path", "outcome")},
        )
