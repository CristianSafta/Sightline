"""Verify the fixed local ShopBench v1.2 test runs and publish the gaze comparison offline."""

import argparse
import json
from collections import Counter
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import shopbench_hand as hand
from scripts import shopbench_score as sc
from scripts.shopbench_inspection_bundle import ROOT
from scripts.shopbench_openings import rgb0
from scripts.shopbench_run import (
    _case,
    _identity,
    _read_video,
    _sha,
    presentation_times,
    select_cases,
    verify_clock,
)
from sightline.encounters.models import sample_times
from sightline.media import normalize
from tools.scene.shopbench.verify import require

OUT = ROOT.parents[1] / "shopbench" / "heldout"
REPORT = Path(__file__).resolve().parents[1] / "docs" / "shopbench-heldout.json"
MANIFEST = "94dd52445822376cb419955c5543c6e734a3ea485b3e0a84b05ecb1cb5ad8d34"
MODELS = {**hand.MODELS, "center": "Image center"}


def recover(root, runs, name):
    """Handle MP4 track-end rounding without relaxing any source, PTS or schedule checks."""
    raw = (root / "manifest.json").read_bytes()
    require(_sha(raw) == MANIFEST and name in MODELS, "Requires the local v1.2 test run")
    manifest = json.loads(raw)
    folder = runs / name
    require(_identity(name, raw) == json.loads((folder / "_run.json").read_bytes()), "Pipeline changed")
    log = folder / "_clock.json"
    verified = json.loads(log.read_bytes()) if log.exists() else {}
    for c in roster(manifest["cases"]):
        key = c["id"]
        if (folder / "_status" / (key + ".json")).exists():
            continue
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "silent.mp4"
            movie = normalize(BytesIO(_read_video(root, c)), path)
            pts = presentation_times(path)
            verify_clock(c, movie.duration_ms, pts)
        # The standard runner normalizes the original bytes again. Compare both products.
        receipt, _ = _case(root, folder, name, None, manifest, c)
        require(receipt["normalized_sha256"] == movie.digest, "Non-repeatable normalization")
        verified[key] = dict(
            frames=len(pts),
            source_ms=c["duration_ms"],
            normalized_ms=movie.duration_ms,
            normalized_sha256=movie.digest,
        )
        log.write_text(json.dumps(verified, indent=2) + "\n", encoding="utf-8")
    print(name, verified)


def roster(cases):
    dev = select_cases(cases, "dev")
    test = select_cases(cases, "test")
    scenarios = {c["scenario"] for c in dev}
    people = {c["shopper"] for c in test}
    require(
        len(dev) == 144 and len(test) == 432 and len(people) == 18 and len(scenarios) == 24,
        "Unexpected cohort",
    )
    require(people.isdisjoint(c["shopper"] for c in dev), "Shopper leakage")
    require(len({c["sha256"] for c in cases}) == 576, "Repeated video")
    require(
        {(c["shopper"], c["scenario"]) for c in test} == {(p, s) for p in people for s in scenarios},
        "Incomplete test grid",
    )
    return test


def check_reading(name, case, state, reading, version):
    require(state == "complete" and reading is not None, "Missing or partial " + case["id"])
    require((reading.model, reading.version) == (MODELS[name], version), "Wrong local model")
    require(
        reading.events is None
        and [s.ms for s in reading.gaze] == list(sample_times(case["duration_ms"])),
        "Wrong task or clock",
    )


def verify(root, runs, cases):
    variants = {}
    streams = {}
    versions = {}
    clocks = {}
    for name in MODELS:
        path = runs / name
        stamp = json.loads((path / "_run.json").read_bytes())
        dev = json.loads((root / "baselines" / f"{name}.json").read_bytes())
        prior = dev["runs"]["corrected"]
        fields = ["variant", "pipeline_sha256", "runner_sha256", "detector_device", "page_gpu", "pyav"]
        require(
            stamp["variant"] == name and all(stamp.get(k) == prior.get(k) for k in fields),
            "Run identity mismatch",
        )
        require(stamp["manifest_sha256"] == dev["manifest_sha256"] == MANIFEST, "Unexpected manifest")
        model_versions = {c["reading"]["version"] for c in dev["cases"].values()}
        require(len(model_versions) == 1, "Mixed model versions")
        versions[name] = model_versions.pop()
        require(
            {p.stem for p in (path / "_status").glob("*.json")} == {c["id"] for c in cases},
            "Unexpected receipts",
        )
        streams[name] = sc.predictions(path, cases, MANIFEST)
        log = path / "_clock.json"
        clocks[name] = json.loads(log.read_bytes()) if log.exists() else {}
        variants[name] = stamp | dict(model_version=versions[name])
    # Source RGB is the unit for the opening score. The two endings can share a prefix.
    openings = {}
    counts = {m: Counter() for m in MODELS}
    for c in cases:
        image = _sha(rgb0(BytesIO(_read_video(root, c))).tobytes())
        aim = sc._reference(root, c)["gaze"][0]
        require(aim["state"] == "target" and aim["ms"] == 0, "No opening target")
        key = c["pair"] or c["id"]
        entry = [key, aim]
        normalized = set()
        for name in MODELS:
            receipt = json.loads((runs / name / "_status" / (c["id"] + ".json")).read_bytes())
            normalized.add(receipt["normalized_sha256"])
            if c["id"] in clocks[name]:
                check = clocks[name][c["id"]]
                require(
                    check["normalized_sha256"] == receipt["normalized_sha256"]
                    and check["frames"] == c["frames"]
                    and check["source_ms"] == c["duration_ms"],
                    "Changed clock receipt",
                )
            state, reading = next(streams[name])
            check_reading(name, c, state, reading, versions[name])
            point = reading.gaze[0]
            entry.append((point.state, point.x, point.y))
            if image not in openings:
                counts[name].update(sc.gaze({0: aim}, reading, [0], hand.SIZE, hand.RADIUS))
        require(len(normalized) == 1 and len(normalized.pop()) == 64, "Different normalized inputs")
        require(
            openings.setdefault(image, entry) == entry, "Different labels or estimates on shared opening"
        )
    require(len(openings) == len({c["pair"] or c["id"] for c in cases}), "Unexpected opening groups")
    return variants, {m: sc._gaze_summary([v]) for m, v in counts.items()}, clocks


def analyze(root, runs):
    raw = (root / "manifest.json").read_bytes()
    require(_sha(raw) == MANIFEST, "Requires the frozen full ShopBench v1.2 release")
    cases = roster(json.loads(raw)["cases"])
    versions, openings, clocks = verify(root, runs, cases)
    results = sc.score({name: runs / name for name in MODELS}, root=root, split="test")
    previous = json.loads((root / "comparison.json").read_bytes())
    require(
        previous["manifest_sha256"] == MANIFEST
        and previous["split"] == "dev"
        and previous["radius_diagonal"] == results["radius_diagonal"] == 0.05,
        "Incompatible development reference",
    )
    phases = hand.study(runs, root=root, split="test")
    phases["conflicts"].pop("examples")
    dev = {}
    test = {}
    by_shopper = {}
    for name in MODELS:
        dev[name] = previous["methods"][name]["overall"]["gaze"]
        scores = results["methods"][name]
        gaze = test[name] = scores["overall"]["gaze"]
        require(
            gaze["assessed"] == 432 and gaze["scheduled"] == 5184 and not gaze["unassessed"],
            "Missing gaze answers",
        )
        by_shopper[name] = {}
        for person in sorted({c["shopper"] for c in cases}):
            rows = [scores["cases"][c["id"]] for c in cases if c["shopper"] == person]
            by_shopper[name][person] = dict(
                hits=sum(r["gaze_hits"] for r in rows), eligible=sum(r["gaze_eligible"] for r in rows)
            )
    summary = dict(
        version="1.2",
        manifest_sha256=MANIFEST,
        split="test",
        cases=len(cases),
        shoppers=phases["shoppers"],
        frames=sum(c["frames"] for c in cases),
        radius_diagonal=results["radius_diagonal"],
        radius_px=results["radius_px"],
        runs=versions,
        clock_checks=clocks,
        development=dev,
        test=test,
        paired={k: v["gaze"] for k, v in results["paired"].items()},
        distinct_openings=openings,
        hand=phases,
        by_shopper=by_shopper,
    )
    for field in ["tags", "scenarios"]:
        summary[field] = {
            key: {name: results["methods"][name][field][key]["gaze"] for name in MODELS}
            for key in sorted(results["methods"]["page"][field])
        }
    return summary, results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--recover", choices=list(MODELS), help="Retry only absent receipts after a finished run"
    )
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--runs", type=Path, default=OUT)
    args = parser.parse_args()
    if args.recover:
        if args.check:
            parser.error("Recovery is separate from offline verification.")
        recover(args.root, args.runs, args.recover)
        raise SystemExit(0)
    summary, results = analyze(args.root, args.runs)
    comparison = args.runs / "comparison.json"
    for path, data in ((REPORT, summary), (comparison, results)):
        if args.check:
            require(json.loads(path.read_bytes()) == data, f"Changed {path.name}")
        else:
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("test", "paired", "distinct_openings")}, indent=2))
