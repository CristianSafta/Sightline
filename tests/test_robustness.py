"""No source records, network access or model calls are required."""

from itertools import permutations, product

import numpy as np
import pytest

from scripts import robustness


def test_weighting_excludes_people_without_a_shared_answer_in_the_selected_stratum():
    rows = [[9, 8, 0, 1, 0, 1], [1, 0, 1, 0, 0, 0], [0, 0, 0, 2, 2, 0]]
    on = robustness.contributors(rows, "on")
    score = robustness.weighting(on)
    assert score["shared"] == 10 and score["contributors"] == 2
    assert score["pooled_difference"] == 0.7
    assert score["equal_person_difference"] == round((8 / 9 - 1) / 2, 6)
    assert score["pooled_leave_one_out_range"] == [-1, 0.888889]
    assert score["equal_person_ci"] == [-1, 0.888889]
    assert robustness.contributors(rows, "all").tolist() == [[10, 8, 1], [1, 0, 1], [2, 2, 0]]
    with pytest.raises(ValueError, match="at least two"):
        robustness.weighting(on[:1])


def test_swap_counts_ignore_ties_and_report_each_largest_omission():
    score = robustness.outside_check(np.array([[3, 3, 1], [1, 1, 1], [3, 2, 1]]))
    assert score["swap_patterns"] == 4
    assert score["at_least_as_extreme_in_either_direction"] == 2
    assert score["omitting_one_largest_contributor"] == [
        dict(shared=4, astra_correct=3, local_correct=2),
        dict(shared=4, astra_correct=4, local_correct=2),
    ]


def test_bounds_against_every_pairing_and_label_completion_of_a_small_example():
    missing = dict(total=3, cell=1, off=1, unknown=1)
    study = {
        "updated": {
            "images": 3,
            "sampled": 6,
            "no_label": 3,
            "astra": dict(correct=1, false_shelf=1),
            "gaze": dict(correct=2, false_shelf=0),
        },
        "diagnostics": {
            "predictions": {k: dict(unlabelled=missing) for k in ("astra", "detector")},
            "strata": {
                "detector": {
                    "all": dict(answered=3, astra_correct=1, gaze_correct=2),
                    "off": dict(astra_correct=0, gaze_correct=1),
                }
            },
        },
    }
    bounds = robustness.missing_bounds(study)
    outcomes = []
    for local in permutations(["A2", "off", "unknown"]):
        for labels in product(["A1", "A2", "off"], repeat=3):
            rows = list(zip(["A1", "off", "unknown"], local, labels, strict=True))
            shared = [(a, g, t) for a, g, t in rows if "unknown" not in (a, g)]
            net = -1 + sum((a == t) - (g == t) for a, g, t in shared)
            outcomes.append(
                {
                    "astra_correct": 1 + sum(a == t for a, _, t in rows),
                    "local_correct": 2 + sum(g == t for _, g, t in rows),
                    "additional_shared": len(shared),
                    "shared_net_correct": net,
                    "shared_rate_difference": net / (3 + len(shared)),
                    "outside_shared_net_correct": -1
                    + sum((a == t) - (g == t) for a, g, t in shared if t == "off"),
                    "false_shelf_count_difference": 1
                    + sum((a == "A1") - (g == "A2") for a, g, t in rows if t == "off"),
                }
            )
    for field in outcomes[0]:
        values = [row[field] for row in outcomes]
        assert bounds[field] == [min(values), max(values)]
    study["updated"]["no_label"] += 1
    with pytest.raises(ValueError, match="Missing-label"):
        robustness.missing_bounds(study)


def test_published_sensitivity_and_changed_report_detection(monkeypatch):
    result = robustness.verify(robustness.ROOT)
    assert result["shared_answers"]["full"]["on"]["equal_person_ci"] == [-0.034121, 0.211361]
    assert result["detector_outside"]["at_least_as_extreme_in_either_direction"] == 8
    assert result["detector_missing_bounds"]["shared_net_correct"] == [19, 87]
    assert result["detector_missing_bounds"]["outside_shared_net_correct"] == [-30, 4]
    sessions = result["session_share_errors"]
    assert sessions["astra_vs_detector"] == dict(lower=30, equal=3, higher=8)
    assert sessions["detector_vs_flow"] == dict(lower=20, equal=11, higher=10)
    sessions["astra_vs_detector"]["equal"] += 1
    monkeypatch.setattr(robustness, "calculate", lambda root: result)
    with pytest.raises(ValueError, match="Robustness results differ"):
        robustness.verify(robustness.ROOT)
