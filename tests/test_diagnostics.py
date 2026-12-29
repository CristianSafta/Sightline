"""Exercise aggregate comparisons without depending on the private benchmark cache."""

import json

import numpy as np
import pytest

from scripts.benchmark_gaze import ROOT, Example, Result
from scripts.diagnostics import OUTPUT, Observation, align, summarize
from sightline.gaze.estimate import Peak


def test_agreement_requires_two_answers_and_can_be_wrong():
    rows = [
        Observation(1, 0, "A1", "A1", "A1"),
        Observation(1, 1, "B2", "A2", "A2"),
        Observation(2, 0, "off", "off", "off"),
        Observation(2, 1, "off", "B3", "B3"),
        Observation(3, 0, "off", "A1", "unknown"),
        Observation(3, 1, "off", "unknown", "unknown"),
        Observation(4, 0, "A2", "B1", "A2"),
        Observation(4, 1, "B1", "B1", "B2"),
    ]
    result = summarize(rows, draws=250)
    joint, on, agreement = result["joint"], result["joint_on"], result["agreement"]
    assert (joint["answered"], joint["astra_only"], joint["gaze_only"]) == (6, 1, 1)
    assert (on["answered"], on["both_correct"], on["both_wrong"]) == (4, 1, 1)
    assert result["joint_resolution"]["astra"] == [5, 3, 4, 3]
    assert result["joint_on_resolution"]["gaze"] == [4, 3, 3, 2]
    assert (agreement["answered"], agreement["correct"], agreement["zone_calls"]) == (4, 2, 3)
    assert (agreement["on_answered"], agreement["on_correct"]) == (2, 1)
    assert result["totals"]["column"]["agreement"] == [1, 1, 1, 1, 4]
    assert result["confusion"]["row"]["astra"][1][0] == 1
    # Every off-bay reference contributes, even the one both methods withheld.
    false = result["false_shelf"]
    assert (false["total"], false["astra"], false["gaze"]) == (4, 2, 1)
    assert (false["cascade"], false["agreement"], false["difference"]) == (2, 1, 0.25)
    assert [item["false_shelf"]["total"] for item in result["by_camera"]] == [2, 2]
    assert [item["joint"]["answered"] for item in result["by_column"]] == [2, 2, 0]


def test_participants_are_resampled_as_pairs_and_images_supply_the_denominator():
    rows = [Observation(23, 0, "A1", "A1", "A2")] * 12
    rows += [Observation(4, 1, "B2", "B1", "B2")] * 4
    result = summarize(rows, draws=500)
    assert result["joint"]["difference"] == 0.5
    assert result["joint"]["difference_ci"] == [-1, 1]
    assert result["participant_check"]["leave_one_out_range"] == [-1, 1]
    assert result == summarize(rows[::-1], draws=500)
    assert result["false_shelf"]["difference_ci"] is None
    assert result["agreement"]["accuracy_ci"] is None


def test_nonoverlapping_answers_and_empty_subgroups_are_undefined():
    result = summarize(
        [Observation(10, 0, "off", "off", "unknown"), Observation(10, 1, "B3", "unknown", "A3")],
        draws=30,
    )
    assert result["joint"]["answered"] == 0
    assert result["joint_on"]["difference"] is None
    assert result["joint_on"]["difference_ci"] is None
    assert result["participant_check"]["no_joint_answers"] == 1
    assert result["participant_check"]["leave_one_out_range"] is None
    assert result["false_shelf"]["difference_ci"] == [0, 0]
    assert result["totals"]["zone"]["cascade"][-1] == 0
    with pytest.raises(ValueError, match="reference"):
        summarize([Observation(1, 1, "unknown", "A1", "A1")])


def test_align_rejects_wrong_seed_choices_or_unrelated_512_rows():
    docs = ROOT / "docs"
    pilot = json.loads((docs / "blind-choices.json").read_text(encoding="utf-8"))
    extra = json.loads((docs / "extension-choices.json").read_text(encoding="utf-8"))
    rows = [
        Result(Example(i % 30, i // 30 % 2, (0, 0, 0.1, 0.1), (0.5, 0.5)), Peak((0.5, 0.5), 1, 1), 0)
        for i in range(512)
    ]
    with pytest.raises(ValueError, match="seeds"):
        align(rows, {**pilot, "seed": 0}, extra)
    with pytest.raises(ValueError, match="valid predictions"):
        align(rows, {**pilot, "picks": ["invalid"] * 60}, extra)
    with pytest.raises(ValueError, match="frozen study"):
        align(rows, pilot, extra)


def test_checked_in_diagnostics_reconcile_with_each_pass_and_the_local_confusion_matrices():
    docs = ROOT / "docs"
    data = json.loads(OUTPUT.read_text(encoding="utf-8"))
    paired = json.loads((docs / "full-comparison.json").read_text(encoding="utf-8"))
    paired["pilot"] = json.loads((docs / "paired-results.json").read_text(encoding="utf-8"))
    for scope in ("pilot", "extension", "full"):
        saved, result = paired[scope], data[scope]
        assert result["images"] == saved["images"]
        for field in ("answered", "astra_correct", "gaze_correct", "agreement", "difference_ci"):
            assert result["joint"][field] == saved["joint"][field]
        for field in ("answered", "astra_correct", "gaze_correct", "both_wrong"):
            assert sum(c["joint"][field] for c in result["by_camera"]) == result["joint"][field]
            assert sum(c["joint"][field] for c in result["by_column"]) == result["joint_on"][field]
        for level, metric in (("zone", "correct"), ("row", "row"), ("column", "column")):
            totals, table = result["totals"][level], result["confusion"][level]
            assert totals["labels"] == table["labels"]
            for method in ("astra", "gaze", "cascade", "agreement"):
                matrix = np.array(table[method])
                assert matrix.sum() == saved["images"]
                assert matrix.sum(axis=0).tolist() == totals[method]
                assert matrix.sum(axis=1).tolist() == totals["reference"]
                assert matrix[-2, :-2].sum() == result["false_shelf"][method]
                counts = result.get("agreement") if method == "agreement" else saved.get(method)
                if counts is not None:
                    assert matrix.trace() == counts[metric]
                    assert matrix[:, :-1].sum() == counts["answered"]
    local = json.loads((docs / "gaze-results.json").read_text(encoding="utf-8"))
    for level, shape in (("zone", (2, 3)), ("row", (2, 1)), ("column", (1, 3))):
        grid = next(item for item in local["grids"] if (item["rows"], item["cols"]) == shape)
        assert data["full"]["confusion"][level]["gaze"] == grid["confusion"]["matrix"]
