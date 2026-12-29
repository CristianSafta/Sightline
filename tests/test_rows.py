import pytest

from scripts import rows_score as score
from scripts.archives import ROOT
from scripts.survey_score import counts


def test_miss_is_distinct_from_no_answer_and_outside():
    refs = ["A1", "B1", "off", "B1", "A1", "off"]
    a = ["A1", "A1", "off", "unknown", "unknown", "off"]
    b = ["B1", "B1", "off", "unknown", "A1", "B1"]
    m = score.describe(score.paired_cube(refs, a, b))
    assert m["changes"] == [[1, 2, 0], [1, 0, 0], [1, 0, 1]]
    assert m["direct"]["counts"] == [1, 3, 1, 1]
    assert m["direct"]["false_shelf"] == 1
    assert m["collapsed"]["wrong"] == 1
    assert m["collapsed"]["correct"] == m["direct"]["correct"] == 3
    assert m["collapsed"]["withheld"] == 2
    with pytest.raises(ValueError):
        score.paired_cube(refs, a[:-1], b)


def test_rebin_both_axes_and_check_draws():
    m = counts(
        ["A1", "A2", "A3", "B1", "B2", "B3", "off", "off"],
        ["A2", "A1", "off", "B3", "A1", "unknown", "A1", "unknown"],
    )
    assert score.collapsed_table(m) == [[2, 0, 1, 0], [1, 1, 0, 1], [1, 0, 0, 1]]
    with pytest.raises(ValueError, match="Unexpected zone"):
        score.row("C2")
    with pytest.raises(ValueError, match="Differences"):
        score.difference([1] * 30, 14)
    assert score.difference([1] * 30, 30)["interval"] == [0.5, 0.5]


def test_camera_counts_and_person_resampling_against_archive():
    s = score.verify(ROOT)
    assert s["all"]["changes"] == [[39, 0, 0], [0, 2, 1], [6, 2, 10]]
    assert s["change"]["net"] == 6
    assert s["change"]["interval"] == [0.033333, 0.183333]
    assert s["camera"][1]["direct"]["false_shelf"] == 3
    assert s["camera"][0]["direct"]["false_shelf"] == 0
