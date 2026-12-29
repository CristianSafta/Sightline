"""Recompute photo controls using aggregate counts and anonymous decisions only."""

import json
from collections import Counter
from itertools import product
from pathlib import Path

import numpy as np
import pytest

from scripts import comparison_control as control
from scripts import survey_score as score

ROOT = Path(__file__).resolve().parents[1]


def test_photo_opportunity_denominators():
    c = score.counts(
        ["A1", "A1", "B1", "off", "off", "off"], ["A1", "unknown", "off", "off", "B2", "unknown"]
    )
    rows = score.summarize(c)
    assert (rows["answered"], rows["correct"], rows["wrong"], rows["withheld"]) == (4, 2, 2, 2)
    assert (rows["off_targets"], rows["false_shelf"], rows["off_hits"]) == (3, 1, 1)
    assert (rows["on_targets"], rows["on_answered"], rows["on_correct"]) == (3, 2, 1)
    assert rows["conditional_accuracy"] == 0.5
    assert score.summarize(score.counts(["A1"], ["unknown"]))["conditional_accuracy"] is None
    with pytest.raises(ValueError):
        score.counts(["unknown"], ["off"])
    with pytest.raises(ValueError):
        score.counts(["B1"], [])


def test_overlapping_answers_use_known_estimates_only():
    stats = score.shared_cells(
        ["A1", "A2", "off", "off", "A1"],
        ["unknown", "A2", "B2", "off", "A1"],
        ["A1", "unknown", "off", "off", "B2"],
    )
    assert stats == dict(n=3, survey_hits=2, other_hits=2, same=1)


def test_frozen_app_and_benchmark_reconcile():
    results = score.verify(ROOT)
    assert results["all"]["survey"]["correct"] == 35
    assert results["all"]["original"]["correct"] == 45
    assert results["all"]["local"] == results["all"]["original_local"]
    assert results["difference_vs_original"] == {
        "answered": dict(net=-18, per_photo=-0.3, interval=[-0.416667, -0.183333]),
        "correct": dict(net=-10, per_photo=-0.166667, interval=[-0.25, -0.083333]),
    }


def test_refuse_changed_references_or_participant_counts():
    frozen = json.loads((ROOT / "docs/survey-results.json").read_bytes())
    cameras = frozen["confusion"]
    blocks = frozen["person_deltas"]
    with pytest.raises(ValueError, match="changes"):
        score.summary(cameras, [[0, 0]] * 30)
    cameras[0]["survey"][0][0] += 1
    with pytest.raises(ValueError, match="references"):
        score.summary(cameras, blocks)


def test_pairs_match_subject_camera_and_target_without_reuse():
    labels = [(c, p, y) for c in (0, 1) for p in ("a", "b") for y in ("A2", "off") for _ in range(5)]
    groups = control.match(labels)
    assert groups == control.match(labels)
    used = set()
    for view, rows in groups.items():
        assert len(rows) == 8
        for i, j in rows:
            assert i != j and i not in used and j not in used
            used.update([i, j])
            assert labels[i] == labels[j] and labels[i][0] == view


def test_ties_empty_and_single_leaders_are_distinct():
    cases = np.array([[0, 0, 0, 0, 0, 0, 6, 2], [1, 1, 0, 0, 0, 0, 0, 0], [0, 1, 0, 0, 2, 0, 3, 4]])
    assert control.leader(cases).tolist() == [-2, -1, 4]
    t = np.zeros((8, 8), int)
    with pytest.raises(ValueError):
        control.replay(t, 1)
    t[6, 7] = 4
    assert control.replay(t, 1)["swaps"]["empty"] == 10000
    t[0, 0] = t[1, 1] = 1
    assert control.replay(t, 1)["swaps"]["tied"] == 10000
    t[1, 1] = 0
    assert control.replay(t, 1)["swaps"]["same"] == 10000
    t[0, 0] = 101
    with pytest.raises(ValueError):
        control.replay(t, 2)


def test_exact_bay_gaps_match_exhaustive_assignments():
    for n in range(11):
        expected = Counter(abs(sum(permutation)) for permutation in product([-1, 1], repeat=n))
        dist = control.bay_distribution(n, expected.elements())
        assert dist["assignments"] == 2**n
        assert dist["bins"] == [
            dict(gap=gap, ways=count, draws=count) for gap, count in sorted(expected.items())
        ]
    with pytest.raises(ValueError, match="impossible"):
        control.bay_distribution(3, [2])


def test_frozen_swaps_preserve_each_decision_in_exactly_one_set():
    views = control.verify(ROOT)["cameras"]
    assert [v["pairs"] for v in views] == [74, 95]
    for v in views:
        for arm in v["models"].values():
            swaps = arm["swaps"]
            assert sum(swaps[k] for k in ("same", "different", "tied", "empty")) == 10000
            assert len(arm["examples"]) == 10
            pool = np.add(arm["a"], arm["b"])
            for row in arm["examples"]:
                assert sum(row["a"]) == sum(row["b"]) == v["pairs"]
                assert min(row["a"] + row["b"]) >= 0
                np.testing.assert_array_equal(np.add(row["a"], row["b"]), pool)
    astra = views[1]["models"]["astra"]
    d = astra["swaps"]["whole_bay"]
    tail = [b for b in d["bins"] if b["gap"] >= 14]
    assert sum(b["ways"] for b in tail) == 2702
    assert sum(b["draws"] for b in tail) == 26
    assert d["assignments"] == 1048576
    assert sum(views[1]["reference"][:6]) == 57
    assert (sum(astra["a"][:6]), sum(astra["b"][:6])) == (64, 50)
