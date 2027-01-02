"""The alternate motion must preserve the task. Never call a hosted model in tests."""

import json
from collections import Counter
from decimal import Decimal

import numpy as np
import pytest

from scripts import shopbench_path_audit as audit
from scripts import shopbench_phase2_results as phase2
from scripts import shopbench_reach_astra as run
from scripts import shopbench_reach_results as results
from scripts.shopbench_run import _sha
from tools.scene.shopbench.director import CACHE, CAST, DATA, Visit
from tools.scene.shopbench.reach import SCENARIOS, ReachVisit
from tools.scene.shopbench.verify import check_pair, verify_motion


def test_new_reach_leaves_every_other_move_and_annotation_alone():
    assert len(SCENARIOS) == 7
    for i in range(6):
        for scenario in SCENARIOS:
            before = Visit(i, scenario)
            after = ReachVisit(i, scenario)
            assert before.events == after.events and before.frames == after.frames
            for a in after.actions:
                for f in (a.start, a.close, a.end):
                    old, new = before.pose(f), after.pose(f)
                    np.testing.assert_array_equal(old["point"], new["point"])
                    np.testing.assert_array_equal(old["head"], new["head"])
                    if f == a.close and a.kind == "short":
                        assert new["extension"][0] > 0
                        assert np.linalg.norm(new["params"][9:]) < np.linalg.norm(old["params"][9:])
                    else:
                        for key in ("wrist", "angle", "params", "effort"):
                            np.testing.assert_array_equal(old[key], new[key])


def test_new_cap_includes_pilot_and_active_reserve():
    jobs = [(run.base.ADAPT, "pilot"), (run.base.DENSE, "next"), (run.base.STILLS, "pictures")]
    rows = {
        jobs[0]: {
            "state": "complete",
            "cost_usd": str(run.LIMIT - run.base.RESERVE[jobs[1][0]] - run.base.BUFFER),
        }
    }
    assert run.LIMIT == Decimal("25")
    assert run.next_job(jobs, rows) == jobs[1]
    rows[jobs[0]]["cost_usd"] = "9.23001"
    assert run.next_job(jobs, rows) == jobs[2]
    rows[jobs[0]]["cost_usd"] = "23"
    assert run.next_job(jobs, rows) is None
    rows[jobs[0]]["state"] = "partial"
    with pytest.raises(ValueError, match="incomplete"):
        run.next_job(jobs, rows)


@pytest.mark.skipif(not (run.DATA / "manifest.json").exists(), reason="Optional correction movies")
def test_each_correction_has_a_verified_attempt_and_identical_answers():
    raw = (run.DATA / "manifest.json").read_bytes()
    assert _sha(raw) == run.SOURCE
    cases = json.loads(raw)["cases"]
    attempts = json.loads((run.DATA / "attempts.json").read_bytes())
    assert len(cases) == 42 and len(attempts) == 60
    assert {c["split"] for c in cases} == {"dev"}
    pairs = {}
    for c in cases:
        cid = c["id"]
        truth = results.load(run.DATA / c["truth"])
        assert _sha((run.DATA / c["truth"]).read_bytes()) == c["truth_sha256"]
        visit = ReachVisit(int(c["shopper"][1:]) - 1, c["scenario"])
        verify_motion(truth, visit)
        assert _sha((run.DATA / c["video"]).read_bytes()) == c["sha256"]
        if (DATA / c["truth"]).exists():
            original = json.loads((DATA / c["truth"]).read_bytes())
            assert all(original[k] == truth[k] for k in ("events", "camera", "products", "gaze"))
        peaks = [p for p in attempts if p["id"] == cid]
        for a, p in zip([a for a in visit.actions if a.kind == "short"], peaks, strict=True):
            _, start, end = next(a.events())
            assert start <= p["peak"] < end and p["gap_mm"] > 15 and p["bend_deg"] < 23
        if c["pair"]:
            pairs.setdefault(c["pair"], []).append(c)
    assert len(pairs) == 6
    for group in pairs.values():
        check_pair(run.DATA, group)


@pytest.mark.skipif(
    not (DATA / "manifest.json").exists() or not (CACHE / "rigs" / (CAST[0] + ".npz")).exists(),
    reason="Original archive and rig exports required",
)
def test_original_audit_reproduces_and_keeps_required_inspections(tmp_path):
    rows = audit.run()
    assert Counter(r["verdict"] for r in rows) == {"match": 48, "definition": 39, "false_touch": 1}
    assert sum(len(r["disputed"]) for r in rows) == 44
    assert sum(len(r["required"]) for r in rows) == 26
    assert sum(r["diagnostic"] for r in rows) == 87
    audit.save(rows, tmp_path)
    assert "/*VISITS*/[]" not in (tmp_path / "human-review.html").read_text(encoding="utf-8")
    dev = run.base.cases()
    sample = next(
        e
        for e in results.load(results.DOCS / "shopbench-phase2-readings.json")["entries"]
        if e["id"] == "d620556a99b9" and e["mode"] == run.base.ADAPT
    )
    case = dev[sample["id"]]
    truth = results.load(DATA / case["truth"])
    visit = Visit(int(case["shopper"][1:]) - 1, case["scenario"])
    reading = results.sc._reading(results.pack(sample["reading"]), case)
    inspections = [e for e in reading.events if e.kind == "inspect"]
    assert len(inspections) == 2
    for changed in (
        [e for e in reading.events if e != inspections[0]],
        reading.events + [inspections[1]],
    ):
        assert not audit.examine(visit, truth, reading.model_copy(update={"events": changed}))[
            "diagnostic"
        ]


def test_attempt_changes_use_same_occurrences():
    cases = [
        {
            "methods": {
                "reader": {
                    k: dict(
                        attempt_hits=h,
                        scores=dict(path=False, outcome=True, early_contacts=False, clean=False),
                    )
                    for k, h in (("original", [True, False]), ("corrected", [False, True]))
                }
            }
        }
    ]
    delta = results.changes(cases, "reader")
    assert delta["attempts"] == {"gained": 1, "lost": 1}
    assert delta["path"] == {"gained": 0, "lost": 0}


@pytest.mark.skipif(
    not all((p / "manifest.json").is_file() for p in (DATA, run.DATA)),
    reason="Optional v1 and v1.1 movies",
)
def test_archived_rerun_replays_and_combined_results_match_direct_scoring():
    report = results.collect(check=True)
    old = results.load(results.DOCS / "shopbench-phase2-readings.json")["entries"]
    fresh = results.load(results.ARCHIVE)["entries"]
    assert len(old) == 187 and len(fresh) == 51
    assert Counter(r["mode"] for r in fresh) == {
        run.base.ADAPT: 22,
        run.base.DENSE: 12,
        run.base.STILLS: 17,
    }
    assert sum(m["corrected"]["deleted"] for m in report["methods"].values()) == 34
    assert sum(Decimal(str(r["reading"]["cost_usd"])) for r in old) == Decimal("38.054744")
    assert (
        sum(Decimal(str(r["reading"]["cost_usd"])) for r in fresh)
        == Decimal(str(report["cost"]))
        <= run.LIMIT
    )

    # Independently score the entire study by replacing only affected inputs.
    before, after = run.base.cases(), results.reach_cases(run.DATA)
    replacements = {(r["mode"], r["id"]): r for r in fresh}
    for mode, total in report["combined"].items():
        rows = []
        for original in old:
            if original["mode"] != mode:
                continue
            cid = original["id"]
            if cid in after:
                case, root, record = after[cid], run.DATA, replacements[mode, cid]
            else:
                case, root, record = before[cid], DATA, original
            assert case["split"] == "dev" and case["sha256"] == record["sha256"]
            truth = results.sc._reference(root, case)
            raw = results.sc._reading(results.pack(record["reading"]), case)
            score, _ = phase2.evaluate(case, truth, raw, "complete", {})
            rows.append(score)
        direct = results.sc.summarize(rows, by_kind=True)
        acts = direct["actions"]
        assert len(rows) == total["total"] == total["fresh"] + total["reused"]
        assert acts["exact_paths"] == total["path"]
        assert acts["exact_outcomes"] == total["outcome"]
        assert acts["by_kind"]["attempt"]["matched"] == total["matched_attempts"]
        assert acts["by_kind"]["attempt"]["expected"] == total["attempts"]
        assert acts["f1"] == total["timed_f1"]
        assert direct["gaze"]["hits"] == total["gaze_hits"]
        assert direct["gaze"]["eligible"] == total["gaze_n"]
