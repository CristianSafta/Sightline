"""Unit checks for the second study. No research photos or inference required."""

from collections import Counter

import pytest

from scripts.cross_store import compare, layout, panels, positions, share_error
from scripts.paired import verify_choices, verify_order


def test_equal_index_strata_and_whole_sessions():
    assert positions(0) == []
    assert positions(9) == list(range(9))
    assert positions(32) == list(range(1, 32, 2))
    for length in range(16, 240):
        selected = positions(length)
        assert len(set(selected)) == 16
        for k, i in enumerate(selected):
            assert k * length // 16 <= i < (k + 1) * length / 16
    assignments = panels(range(1, 43))
    assert assignments == panels(reversed(range(1, 43)))
    assert Counter(v for group in assignments for v in group) == Counter(range(1, 43))
    assert list(map(len, assignments)) == [6] * 7


def example(view, truth, a, b, control=None):
    return dict(subject=view, view=view, target=truth, astra=a, tracked=b, control=control, box=True)


def test_estimates_include_abstentions_but_score_only_joint_answers():
    rows = [
        example(1, "A1", "A1", "A1", "A2"),
        example(1, "A2", "unknown", "A1"),
        example(2, "off", "A3", "off", "off"),
        example(2, "B2", "B2", "unknown", "B2"),
    ]
    result = compare(rows)
    assert result["joint"]["answered"] == 2
    assert result["joint_on"]["answered"] == 1
    assert result["joint"]["gaze_correct"] == 2
    assert result["joint"]["astra_correct"] == 1
    assert result["annotated_head"]["answered"] == 3
    assert result["matched_tracking"]["total"] == 3
    assert result["matched_tracking"]["answered"] == 2
    assert result["majority_count"] == 1
    assert result["sessions"] == 2 and result["participants"] == 2


def test_share_error_weights_sessions_equally_and_keeps_unknown_in_denominator():
    short = [example(1, "A1", "A2", "unknown")]
    long = [example(2, "B3", "B3", "B3") for _ in range(15)]
    # The one wrong zone has one false negative and one false positive.
    assert share_error(short + long, "astra") == pytest.approx(2 / 6 / 2)
    assert share_error(short + long, "tracked") == pytest.approx(1 / 6 / 2)
    assert share_error([], "tracked") is None


def test_grids_are_valid_and_choices_reject_malformed_blocks():
    for i in range(1, 43):
        assert layout(i, (0.01, 0.01, 0.2, 0.2)).zones == ["A1", "A2", "A3", "B1", "B2", "B3"]
    with pytest.raises(ValueError):
        verify_choices(["A1", "A2", "not-a-zone"], 3)
    with pytest.raises(ValueError):
        verify_choices(["off"], 16)
    with pytest.raises(ValueError):
        verify_order([])
