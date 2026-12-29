"""Protect the metric denominators without shipping any dataset records."""

import json
from pathlib import Path

import numpy as np
import pytest

from scripts.benchmark_gaze import Example, Result, bootstrap, measure, neighbors, summary
from sightline.gaze.estimate import MIN_SCORE, Peak


def example(subject, point, camera=0, head=(0.2, 0.3, 0.3, 0.5)):
    return Example(subject, camera, head, point)


ON = (0.6, 0.3)
OFF = (0.1, 0.5)


def test_scoring_keeps_missing_evidence_separate():
    on = example(1, ON)
    off = example(2, OFF)
    positives = [Result(on, Peak(ON, 1, 1), 100), Result(on, Peak(OFF, 1, 1), 120)]
    negatives = [Result(off, Peak(ON, 1, 1), 90), Result(off, Peak(OFF, 1, 1), 80)]
    missing = [Result(on, Peak(ON, 0, 0), 80), Result(off, Peak(ON, 0, 0), 70)]
    rows = [*positives, *negatives, *missing]
    score = measure(2, 3, rows, [[on]] * len(rows), MIN_SCORE)
    assert score["accuracy"] == 0.5
    assert score["answered"] == 4
    assert sum(score["withheld_reasons"].values()) == 2
    assert score["coverage"] == pytest.approx(4 / 6, abs=1e-5)
    assert score["positive_count"] == 3
    assert score["positive_answered"] == 2
    assert score["positive_accuracy"] == 0.5
    assert score["false_shelf_count"] == 1
    assert score["false_shelf_rate"] == pytest.approx(1 / 3, abs=1e-5)
    assert score["control_accuracy"] == 0.5
    assert score["control_positive_accuracy"] == 1
    table = score["confusion"]
    assert table["labels"][-2:] == ["off", "unknown"]
    matrix = np.array(table["matrix"])
    assert matrix.sum() == 6
    assert matrix[-2, -1] == matrix[-2, -2] == matrix[0, 0] == 1
    assert matrix[:, -1].sum() == 2


def test_no_answers_means_undefined_accuracy():
    on = example(1, ON)
    report = measure(1, 1, [Result(on, Peak(ON, 0.0, 1), 100)], [[on]], MIN_SCORE)
    assert report["accuracy"] is None
    assert report["accuracy_ci"] == [None, None]
    assert report["coverage"] == 0
    assert report["false_shelf_rate"] is None


def test_different_faces_of_same_subject_cannot_cross_splits():
    with pytest.raises(ValueError, match="disjoint"):
        summary([example(2, ON)], [Result(example(2, OFF), Peak(ON, 1, 1), 7)], 1)


def test_neighbors_restrict_camera_and_ignore_test_target():
    development = [example(i, ON, camera=i % 2) for i in range(1, 41)]
    rows = [Result(example(41, p), Peak(p, 1, 1), 12) for p in (ON, OFF)]
    a, b = neighbors(development, rows)
    assert len(a) == 15
    assert a == b
    assert all(x.camera == 0 for x in a)


def test_bootstrap_clusters_by_subject_and_is_repeatable():
    right = np.array([True] * 12 + [False] * 12)
    answered = np.ones(24, dtype=bool)
    subjects = np.repeat([11, 12], 12)
    # With just two people, resampling one of them twice is common.
    assert bootstrap(right, answered, subjects) == [0, 1]


def test_checked_in_summary_matches_its_counts():
    path = Path(__file__).resolve().parents[1] / "docs/gaze-results.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["images"] == 512
    assert report["subjects"] == 30
    assert report["threshold"] == MIN_SCORE
    for grid in report["grids"]:
        matrix = np.array(grid["confusion"]["matrix"])
        assert matrix.sum() == report["images"]
        assert matrix[:, -1].sum() == sum(grid["withheld_reasons"].values())
        assert np.trace(matrix) == grid["correct"]
        assert matrix[:, :-1].sum() == grid["answered"]
        assert matrix[:-2].sum() == grid["positive_count"]
        assert matrix[:-2, :-1].sum() == grid["positive_answered"]
        assert matrix[-2, :-2].sum() == grid["false_shelf_count"]
