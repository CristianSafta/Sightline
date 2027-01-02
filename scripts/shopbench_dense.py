"""Reconcile the 12-point and 12 fps local runs, then export results for Experiments."""

import argparse
import json
from pathlib import Path

from scripts.shopbench_hand import MODELS, study
from scripts.shopbench_openings import inputs, source_readings
from scripts.shopbench_score import predictions, score
from tools.scene.shopbench.director import DATA, ROOT

DOCS = ROOT / "docs"
OUTPUT = ROOT / "output/shopbench/phase1"
DENSE = DOCS / "shopbench-dense.json"


def check_inputs(root, runs):
    """Compare predictions on shared timestamps before counting the extra frames."""
    cases, digest = inputs(root)
    source_readings(cases, digest, root, runs)
    overlap = {}
    for name in MODELS:
        standard = runs / name
        dense = runs / (name + "-dense")
        common = identical = opening = 0
        for case, (state_a, a), (state_b, b) in zip(
            cases, predictions(standard, cases, digest), predictions(dense, cases, digest), strict=True
        ):
            if state_a != "complete" or state_b != "complete":
                raise ValueError(f"{case['id']}: incomplete {name} run.")
            stamps = [
                json.loads((folder / "_status" / (case["id"] + ".json")).read_bytes())
                for folder in (standard, dense)
            ]
            if stamps[0]["normalized_sha256"] != stamps[1]["normalized_sha256"] or (
                a.model,
                a.version,
                a.device,
            ) != (b.model, b.version, b.device):
                raise ValueError("Different inputs or model versions.")
            lookup = {g.ms: g for g in b.gaze}
            common += len(a.gaze)
            identical += sum(lookup[g.ms] == g for g in a.gaze)
            opening += a.gaze[0] == b.gaze[0]
        overlap[name] = dict(common=common, identical=identical, opening=opening)
    return overlap


def compact(report, hand, overlap):
    """Emit only fields shown by the dashboard, leaving per-case output in the run folder."""
    methods = report["methods"]

    def select(key, tag=None):
        def group(model):
            item = methods[model + "-dense"]
            return item[key] if tag is None else item[key][tag]

        ref = group("gazelle")
        row = dict(clips=ref["cases"], eligible=ref["dense_gaze"]["eligible"])
        for name in MODELS:
            g = group(name)["dense_gaze"]
            if g["assessed"] != row["clips"] or g["unassessed"] or row["eligible"] != g["eligible"]:
                raise ValueError("Incomplete dense slice.")
            row[name] = {k: g[k] for k in ("hits", "answered", "false_away")}
        return row

    if (report["split"], report["cases"], report["manifest_sha256"]) != (
        "dev",
        144,
        hand["manifest_sha256"],
    ):
        raise ValueError("Development run mismatch.")
    phases = hand["phases"]
    for name in MODELS:
        dense = methods[name + "-dense"]["overall"]
        g = dense["dense_gaze"]
        if dense["status"] != {"complete": 144} or g["scheduled"] != 17682:
            raise ValueError("Need complete predictions for every development frame.")
        groups = [phases[k] for k in ("opening", "approach", "grip", "attempt", "other")]
        if (
            sum(p[name]["hits"] for p in groups) != g["target_hits"]
            or sum(p["samples"] for p in groups) != g["target"]
        ):
            raise ValueError("Per-phase counts differ from the main scorer.")

    return dict(
        version=1,
        split="dev",
        manifest_sha256=report["manifest_sha256"],
        frames=methods["gazelle-dense"]["overall"]["dense_gaze"]["scheduled"],
        excluded=hand["excluded"],
        any_before_motion=hand["any_before_motion"],
        overlap=overlap,
        overall=select("overall"),
        tags={k: select("tags", k) for k in methods["gazelle-dense"]["tags"]},
        phases={
            k: dict(
                samples=p["samples"],
                visits=p["visits"],
                distinct_frames=p["distinct_frames"],
                **{
                    name: {f: p[name][f] for f in ("hits", "away", "unclear", "wrong_product", "mapped")}
                    for name in MODELS
                },
            )
            for k, p in phases.items()
        },
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs-root", type=Path, default=OUTPUT)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    runs = args.runs_root
    overlap = check_inputs(DATA, runs)
    hand = study(runs, dense=True)
    if study(runs) != json.loads((DOCS / "shopbench-hand.json").read_bytes()):
        raise ValueError("The 12-sample hand analysis has changed.")
    variants = {k: runs / k for k in ("gazelle", "page", "center", "gazelle-dense", "page-dense")}
    report = score(variants, split="dev")
    summary = compact(report, hand, overlap)
    if args.check:
        if summary != json.loads(DENSE.read_bytes()):
            raise ValueError("Saved dense report has changed.")
        print("Dense report reproduced.")
        return
    for path, payload in [
        (runs / "comparison.json", report),
        (runs / "hand-dense.json", hand),
        (DENSE, summary),
    ]:
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(path)


if __name__ == "__main__":
    main()
