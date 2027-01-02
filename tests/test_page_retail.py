"""Audit shared denominators, saved aggregate totals and frozen comparator identity."""

import json

import pytest

from scripts import diagnostics, page_retail


def test_each_pair_and_three_way_results_use_their_own_answer_mask():
    truth = ["A1", "A2", "off", "B2"]
    methods = {
        "astra": ["A1", "off", "off", "B2"],
        "gaze": ["A1", "A2", "unknown", "B1"],
        "page": ["unknown", "A2", "off", "B2"],
    }
    result = page_retail.compare(truth, [0, 1, 1, 2], methods, draws=100)
    assert result["shared"]["answered"] == 2
    assert result["shared"]["page"] == [2, 2, 2, 2]
    assert result["shared"]["gaze"] == [2, 2, 1, 1]
    assert result["shared"]["astra"] == [1, 1, 1, 1]
    assert result["astra_page"]["answered"] == 3
    assert result["astra_page_on"]["answered"] == 2
    assert result["astra_gaze"]["answered"] == 3
    assert result["models"]["page"]["answered"] == 3
    assert result["models"]["page"]["total"] == 4
    with pytest.raises(ValueError, match="predictions"):
        page_retail.compare(truth, [0, 1, 1, 2], methods | {"page": ["B2"]}, draws=1)


def test_no_shared_answers_remain_unscored():
    methods = {"astra": ["A1"], "gaze": ["unknown"], "page": ["A1"]}
    result = page_retail.compare(["A1"], [1], methods, draws=10)
    assert result["shared"]["answered"] == 0
    assert result["shared"]["difference_ci"]["astra_minus_page"] is None
    assert result["astra_page"]["answered"] == 1
    assert result["astra_page"]["difference_ci"]["astra_minus_page"] == [0, 0]


def test_retail_archive_reproduces_original_scores_and_denominators():
    data = json.loads(page_retail.OUTPUT.read_bytes())
    previous = json.loads(diagnostics.OUTPUT.read_bytes())
    assert data["panel_sha256"] == diagnostics.PANEL_SHA256
    for scope, size in (("full", 512), ("pilot", 60), ("extension", 452)):
        panel = data[scope]
        assert panel["images"] == size
        for suffix in ("", "_on"):
            pair = panel["astra_gaze" + suffix]
            old = previous[scope]["joint" + suffix + "_resolution"]
            assert all(pair[k] == old[k] for k in ("answered", "astra", "gaze"))
            assert (
                pair["difference_ci"]["astra_minus_gaze"]
                == previous[scope]["joint" + suffix]["difference_ci"]
            )
            shared = panel["shared" + suffix]
            for method in ("astra", "gaze", "page"):
                assert 0 <= shared[method][3] <= shared[method][0] <= shared["answered"]
                assert shared["answered"] <= panel["models"][method]["answered"] <= size
            for key in ("astra_gaze", "astra_page", "gaze_page"):
                assert shared["answered"] <= panel[key + suffix]["answered"]
    full = data["full"]["models"]["page"]
    for field, total in full.items():
        assert (
            data["pilot"]["models"]["page"][field] + data["extension"]["models"]["page"][field] == total
        )
    assert sum(row["page"] for row in data["bias"]["false_by_camera"]) == full["false_shelf"]
    assert sum(data["bias"]["totals"]["zone"]["page"]) == 512
    matrix = data["bias"]["confusion"]["zone"]["page"]
    assert sum(row[i] for i, row in enumerate(matrix)) == full["correct"]
    grid = next(g for g in data["local"]["grids"] if (g["rows"], g["cols"]) == (2, 3))
    assert grid["confusion"]["matrix"] == matrix
    assert (grid["answered"], grid["correct"]) == (full["answered"], full["correct"])


def test_moving_shopper_archive_uses_same_frames_as_original_detector_run():
    docs = page_retail.OUTPUT.parent
    transfer = json.loads((docs / "page-transfer.json").read_bytes())
    previous = json.loads((docs / "detected-gaze.json").read_bytes())
    original = json.loads((docs / "sequence-diagnostics.json").read_bytes())["strata"]["detector"]
    matched = transfer["matched"]
    assert transfer["sampled"] == previous["sampled"] == 672
    assert matched["images"] == previous["images"] == 579
    assert transfer["predictions"]["unlabelled"]["total"] == 93
    assert transfer["predictions"]["labelled"]["total"] == 579
    assert transfer["predictions"]["labelled"]["unknown"] == 579 - matched["models"]["page"]["answered"]
    assert matched["models"]["astra"] == previous["astra"]
    assert matched["models"]["gaze"] == previous["gaze"]
    for key, suffix in (("all", ""), ("on", "_on"), ("off", "_off")):
        pair = matched["astra_gaze" + suffix]
        assert pair["answered"] == original[key]["answered"]
        assert pair["astra"][3] == original[key]["astra_correct"]
        assert pair["gaze"][3] == original[key]["gaze_correct"]
        assert matched["shared" + suffix]["answered"] <= pair["answered"]
        assert matched["astra_page" + suffix]["answered"] == transfer["strata"][key]["answered"]
    assert (
        matched["shared_on"]["answered"] + matched["shared_off"]["answered"]
        == matched["shared"]["answered"]
    )
