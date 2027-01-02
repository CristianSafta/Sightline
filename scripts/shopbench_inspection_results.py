"""Replay the archived Astra readings offline against the two inspection definitions."""

import argparse
import json
from pathlib import Path

from scripts import shopbench_phase2 as phase
from scripts import shopbench_reach_results as reach
from scripts import shopbench_score as sc
from scripts.shopbench_inspection_bundle import PARENT, ROOT
from scripts.shopbench_phase2_results import evaluate
from scripts.shopbench_run import _read_video, _sha
from tools.scene.shopbench.director import Visit
from tools.scene.shopbench.inspection import RULE
from tools.scene.shopbench.verify import require, verify_motion

REPORT = reach.DOCS / "shopbench-inspection.json"
EXAMPLES = ("292810cb83ff", "63c1285da8ca", "006b5fb34a5f")


def archived(dev):
    saved = {}
    for name, expected in (("phase2", 187), ("reach", 51)):
        payload = (reach.DOCS / f"shopbench-{name}-readings.json").read_bytes()
        published = reach.load(reach.DOCS / f"shopbench-{name}.json")
        require(_sha(payload) == published["recordings_sha256"], "Modified readings")
        rows = json.loads(payload)["entries"]
        index = {(r["mode"], r["id"]): r for r in rows}
        require(len(index) == len(rows) == expected, "Unexpected number of unique recordings")
        if saved:
            # The app player uses the original movies, so only show unchanged examples.
            require(not any(cid in EXAMPLES for _, cid in index), "Changed example video")
            require(
                index.keys() == {k for k, r in saved.items() if r["sha256"] != dev[k[1]]["sha256"]},
                "Replacements must cover precisely the changed movies",
            )
        saved.update(index)
    return saved


def metrics(rows):
    a = sc.summarize(rows, by_kind=True)
    scores = a["actions"]
    return dict(
        clips=len(rows),
        path=scores["exact_paths"],
        outcome=scores["exact_outcomes"],
        timed_path=scores["exact_timed_paths"],
        timed_f1=scores["f1"],
        inspect=scores["by_kind"]["inspect"],
        touches=scores["by_kind"]["touch"],
        gaze_hits=a["gaze"]["hits"],
        gaze_n=a["gaze"]["eligible"],
    )


def compare(rows, ids):
    selected = [rows[i] for i in sorted(ids)]
    before = metrics([r[0] for r in selected])
    after = metrics([r[1] for r in selected])
    for k in ("outcome", "touches", "gaze_hits", "gaze_n"):
        require(before[k] == after[k], f"Unrelated change to {k}")

    def changed(to):
        return [
            i
            for i in sorted(ids)
            if rows[i][0].actions.exact_path != to and rows[i][1].actions.exact_path == to
        ]

    return dict(before=before, after=after, gained=changed(True), lost=changed(False))


def rescore(root=ROOT):
    root = root.resolve()
    blob = (root / "manifest.json").read_bytes()
    manifest = json.loads(blob)
    require(
        manifest["inspection_rule"] == RULE
        and manifest["parent"] == PARENT
        and manifest["revision"] == "1.2",
        "Expected v1.2",
    )
    dev = {c["id"]: c for c in manifest["cases"] if c["split"] == "dev"}
    previous = reach.load(reach.REPORT)["combined"]
    samples = archived(dev)
    scores = {m: {} for m in phase.VERSIONS}
    failures = {m: [] for m in scores}
    timed = {m: [] for m in scores}
    examples = {}
    for cid in sorted({k[1] for k in samples}):
        case = dev[cid]
        _read_video(root, case)
        ref = sc._reference(root, case)
        visit = Visit(int(case["shopper"][1:]) - 1, case["scenario"])
        require(visit.id == cid and ref["inspection_rule"] == RULE, "Incorrect case")
        verify_motion(reach.load(root / case["truth"]), visit)
        original = dict(ref, events=visit.events)
        for mode in scores:
            if (mode, cid) not in samples:
                continue
            entry = samples[mode, cid]
            require(entry["sha256"] == case["sha256"], "Movie differs from recording")
            raw = sc._reading(reach.pack(entry["reading"]), case)
            phase.validate(raw, mode, case)
            require(raw.events is not None and raw.gaze, "Incomplete reading")
            before, _ = evaluate(case, original, raw, "complete", {})
            after, audit = evaluate(case, ref, raw, "complete", {})
            scores[mode][cid] = before, after
            if mode == phase.ADAPT and cid in EXAMPLES:
                examples[cid] = dict(
                    old=[e["kind"] for e in visit.events],
                    new=[e["kind"] for e in ref["events"]],
                    prediction=[e["kind"] for e in sorted(audit["predictions"], key=lambda e: e["ms"])],
                    window=next(e for e in ref["events"] if e["kind"] == "inspect"),
                    claim=next((e.ms for e in raw.events if e.kind == "inspect"), None),
                )
            if not after.actions.exact_path:
                failures[mode].append(
                    dict(
                        id=cid,
                        scenario=case["scenario"],
                        previously_correct=before.actions.exact_path,
                        expected=ref["events"],
                        reported=audit["predictions"],
                    )
                )
            for j in after.actions.missed:
                event = ref["events"][j]
                if event["kind"] == "inspect":
                    timed[mode].append(dict(id=cid, **event))
    common = set.intersection(*(set(v) for v in scores.values()))
    modes = {m: compare(rows, rows.keys()) for m, rows in scores.items()}
    for m, data in modes.items():
        for field in ("path", "outcome", "timed_f1", "gaze_hits", "gaze_n"):
            require(data["before"][field] == previous[m][field], f"Baseline mismatch {m} {field}")
    return dict(
        version="1.2",
        rule=RULE,
        manifest_sha256=_sha(blob),
        readings=len(samples),
        extra_cost=0,
        methods=modes,
        examples=examples,
        shared={m: compare(rows, common) for m, rows in scores.items()},
        failures=failures,
        missed_inspection_windows=timed,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    result = rescore(args.root)
    if args.check:
        require(result == reach.load(REPORT), "Published scores differ from replay")
    else:
        REPORT.write_bytes(reach.pack(result))
    for m, v in result["methods"].items():
        print(m, v["before"]["path"], "->", v["after"]["path"], "of", v["after"]["clips"])
