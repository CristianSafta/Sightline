import json

import pytest

from tools.soup.diagnostic import COUNT, FILE, ROOT, expand, spans, summarize, verify


def test_print_reports_are_confined_to_the_start():
    assert verify() == dict(
        frames=1420,
        reports=163,
        last=162,
        reported_on_visible_masks=163,
        visible=1228,
        visible_after_last=1065,
        possible=644,
        possible_without_report=481,
    )
    for rows in [[], [[0, COUNT]], [[0, 1], [3, 7], [COUNT - 1, COUNT]]]:
        assert spans(expand(rows)) == rows


@pytest.mark.parametrize(
    "invalid",
    [
        [[0, 2], [1, 3]],
        [[8, 12], [0, 4]],
        [[1, 2], [2, 3]],
        [[0, COUNT + 1]],
        [[1, 1]],
        [[-1, 1]],
        [[True, 4]],
    ],
)
def test_invalid_intervals(invalid):
    with pytest.raises(ValueError):
        expand(invalid)


def test_no_credit_when_flags_are_off():
    report = json.loads((ROOT / FILE).read_bytes())
    report["possible_surface"] = [[0, COUNT]]
    with pytest.raises(ValueError, match="both visibility flags"):
        summarize(report)
