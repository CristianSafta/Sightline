"""Synthetic placement errors and aggregate accounting. No source images."""

from copy import deepcopy
from itertools import product

import pytest

from scripts import hand_check, windows_check
from tools.merl import clock_score
from tools.merl import hand_timing as sim


def test_nearest_earliest_and_range_limit():
    grid = [1, 3, 6, 8, 11, 13, 16, 18]
    assert sim.nearest(grid, 9, 1, 5) == 1
    assert sim.nearest(grid, 9, 2, 4) == 2
    assert sim.snap(grid, 0, 60) == (2, 5)
    assert sim.snap(grid, 26, 9) == (5, 5)
    with pytest.raises(ValueError):
        sim.snap([0, 1, 2, 2, 4], 2, 4)


def test_every_reservation_is_strict_even_with_overlapping_marks():
    for n in (5, 6, 11, 19, 34):
        grid = sim_grid(n)
        for a, b in product(range(-8, n * 3 + 6, 4), repeat=2):
            x, y = sim.snap(grid, a * 2, b * 2)
            i, j, k, later, m = sim.expected(grid, (x, y))
            assert i == 0 and m == n - 1 and i < j < x <= k <= y < later < m
            assert abs(grid[j] - (grid[x] - 12)) == min(abs(t - grid[x] + 12) for t in grid[i + 1 : x])
            assert abs(grid[later] - (grid[y] + 12)) == min(
                abs(t - grid[y] - 12) for t in grid[y + 1 : m]
            )


def sim_grid(n):
    return [11 + (5 * i + 1) // 2 for i in range(n)]


def test_simulation_one_mark_and_two_for_pause_only():
    grid = sim_grid(23)
    marks = sim.cues(grid, grid[5], grid[17])
    assert len(marks) == 31
    assert marks[0] == (11, 11)
    assert marks[0, 0] == (5, 17)
    assert marks[-9, 9] == (2, 20)
    slots = ["prior"] + ["reach"] * 5 + ["inside"] * 11 + ["withdraw"] * 5 + ["following"]
    sample = dict(frames=grid, marks=marks, slots=slots)
    selected = [sim.expected(grid, m) for m in marks.values()]
    result = sim.score(sample | dict(inside=True), selected)["scores"]
    direct = sim.score(sample | dict(inside=False), selected)["scores"]
    assert result["pause"] == result["two"] and result["two"]["both"]
    assert direct["pause"] == direct["one"] and not direct["one"]["both"]
    selected[0][0] = 2
    with pytest.raises(ValueError, match="integer"):
        sim.score(sample | dict(inside=True), selected)


def test_synthetic_clock_matches_the_timestamp_and_keeps_subframe_precision():
    case = [0, 33333, 100000, 133333, 200000, 233333, 300000, 333333, 400000, 500000, 600000]
    assert clock_score.microseconds(case, (2, 6)) == [0, 1, 4, 9, 10]
    valid = [[j, round(j * 1e6 / 30)] for j in range(6)]
    assert clock_score.check_grid(6, valid)[0] == list(range(6))
    invalid = deepcopy(valid)
    invalid[2][1] += 2
    with pytest.raises(ValueError, match="Clock"):
        clock_score.check_grid(6, invalid)


def test_verified_measures_match_the_previous_editing_experiment():
    a = hand_check.verify()
    assert a["pooled"]["two"]["both"] == 545
    assert a["contexts"]["pause"]["two"]["both"] == 197
    assert a["contexts"]["pause"]["one"]["both"] == 40
    assert a["every_edit"]["two"] == 136
    assert a["shifts"]["all200"] == 509
    assert a["shifts"]["all300"] == 473


@pytest.mark.parametrize(
    "change",
    [
        "wrong_clip",
        "shifts",
        "pairs",
        "partition",
        "nonmonotone",
        "opening",
        "source",
        "ceiling",
        "all_edits",
        "placement",
    ],
)
def test_inconsistent_reports_rejected(change):
    a = hand_check.verify()
    if change == "wrong_clip":
        a["events"] += 1
    elif change == "shifts":
        a["shifts"]["two"][4][3] -= 1
    elif change == "pairs":
        a["comparisons"]["one"]["cases"]["method"] += 1
    elif change == "partition":
        a["contexts"]["isolated"]["middle"]["both"] += 1
    elif change == "nonmonotone":
        a["shifts"]["all300"] = 530
    elif change == "opening":
        a["pooled"]["one"]["prior"] -= 1
    elif change == "source":
        a["labels"] = "different"
    elif change == "ceiling":
        a["pooled"]["two"]["both_inside"] = 202
    elif change == "all_edits":
        a["every_edit"]["two"] = 138
    else:
        a["simulated"] = False
    with pytest.raises(ValueError):
        hand_check.check(a, windows_check.verify())
