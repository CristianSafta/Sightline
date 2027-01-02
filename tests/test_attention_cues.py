"""Offline checks for the paired attention comparison."""

from copy import deepcopy
from math import nan

import pytest

from scripts import attention_cues as study


def test_unanswered_predictions_and_pose_stay_separate():
    values = [["H", 1000, 20], "head", "ambiguous", ["E", 350, 200]]
    assert study.counts(study.check_answers(values, "extended", 4)) == {
        "samples": 4,
        "mapped": 2,
        "declined": 2,
        "eyes": 1,
        "inferred": 1,
    }
    for bad in [None, ["E", True, 0], ["H", 1, 2], ["E", 1001, 0], ["E", -1, 2], "unseen"]:
        with pytest.raises(ValueError):
            study.check_answers([bad], "strict", 1)
    assert study.point("head") is None
    assert study.point(values[0]) == (1, 0.02)


def test_frame_count_drift_and_duplicate_times_rejected():
    times = [round(i * 215 / 132, 9) for i in range(12)]
    study.validate_clock(times)
    for bad in [times[:-1], times[:-1] + [nan], times[:-1] + [times[-2]], times[:-1] + [18]]:
        with pytest.raises(ValueError):
            study.validate_clock(bad)


def test_distances_use_pixel_aspect_and_include_abstentions():
    assert study.normalized_error(None, (0, 0)) is None
    assert study.normalized_error((1, 1), (0, 0)) == 1
    assert study.normalized_error((0.15, 0), (0, 0)) > 0.10
    assert study.normalized_error((0, 0.15), (0, 0)) < 0.10
    r = study.distances_summary([None, 0.10, 0.11])
    assert (r["samples"], r["near"], r["far"], r["declined"]) == (3, 1, 1, 1)
    assert study.distances_summary([None])["median_diagonal_pct"] is None


def test_paired_resampling_keeps_both_photos_together():
    p = [i // 2 for i in range(60)]
    d = study.paired_summary([None, 0.02] * 30, [0.03, None] * 30, p)
    assert d["interval_pp"] == [0.0, 0.0] and d["gained"] == d["lost"] == 30
    with pytest.raises(ValueError):
        study.paired_summary([None] * 60, [0.03] * 60, list(range(60)))


def test_published_counts_and_prompt_fingerprint():
    data = study.read(study.REPORT)
    study.audit(data)
    broken = deepcopy(data)
    broken["photos"]["extended"]["near"] -= 1
    with pytest.raises(ValueError):
        study.audit(broken)
    broken = deepcopy(data)
    broken["video"]["strict"]["inferred"] = 3
    with pytest.raises(ValueError):
        study.audit(broken)
    with pytest.raises(ValueError):
        study.audit(data | {"design_sha256": "other"})
