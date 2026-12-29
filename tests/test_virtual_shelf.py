"""Synthetic checks for pre-contact timing and paired accounting."""

import json

import pytest

from scripts import virtual_check as public
from tools.virtual_shelf import study

MS = study.MILLISECOND
A, B, C = "Sphere_Blue", "Cube_Green", "Cylinder_Red"


def choose(rows, end=1000, minimum=100):
    return study.choose([(t * MS, obj) for t, obj in rows], end * MS, minimum * MS)


def block(t, obj):
    return [(t + i, obj) for i in (0, 50, 100)]


def test_short_hit_cannot_use_final_or_later_sample():
    rows = block(900, A) + [(1040, A)]
    assert choose(rows) == ("", "", "")
    assert choose(rows, 1001) == (A, A, A)
    assert choose([(0, A), (50, A), (101, A)]) == ("", "", "")
    assert choose([(0, A), (50, A), (98, A)]) == ("", "", "")


def test_clock_nanosecond_precision_and_missing_ray():
    ns = study.clock("1970-01-01 00:01:00.000000007")
    assert ns - study.clock("1970-01-01 00:00:59.999999999") == 8
    assert study.clock("1970-01-01 00:00:05.3") == 5_300_000_000
    assert choose([(0, A), (35, A), (50, ""), (65, A), (100, A)]) == ("", "", "")


def test_distinguish_earliest_cumulative_and_most_recent():
    rows = block(0, A) + block(150, B) + block(300, B) + block(500, C)
    assert choose(rows) == (A, B, C)
    assert choose(rows, 551) == (A, B, B)
    assert choose(rows, 250) == (A, A, A)
    assert choose(block(0, A) + block(200, B)) == (A, B, B)
    assert choose(block(0, A) + [(101, "")] + block(115, A) + block(300, B)) == (A, A, B)


def test_prioritize_clock_and_pairing_errors():
    on = study.Trigger(True, False, A, "1_1", "")
    off = study.Trigger(False, True, A, "", "2_3")
    bad = study.Trigger(True, True, A, "1_1", "2_3")
    assert study.exclude([], [(0, on), (1, off)]) == ""
    assert study.exclude([], [(0, bad)]) == "simultaneous"
    assert study.exclude([], [(0, on)]) == "unpaired"
    assert study.exclude([], [(0, off), (1, on)]) == "unpaired"
    assert study.exclude([], [(0, on), (1, off._replace(name=B))]) == "different_object"
    assert study.exclude([], [(0, on), (1, off._replace(drop="9_1"))]) == "invalid_cell"
    tied = [study.Row(4, "", bad)] * 2
    assert study.exclude(tied, [(0, bad)]) == "tied_clock"


def test_shuffle_keeps_trials_and_abstentions_fixed():
    def event(trial, target, first, last):
        return study.Decision(1, trial, "easy", target, "", True, study.Prediction(first, last, last))

    result = study.summarize(
        [event(1, A, A, B), event(1, B, A, B), event(1, B, "", ""), event(2, C, B, C)]
    )
    assert result["answered"] == 3
    assert result["methods"]["first"] == dict(matches=1, expected=1.0)
    assert result["methods"]["last"] == dict(matches=2, expected=2.0)
    pair = result["paired"]["first_last"]
    assert pair["left_only"] == 1 and pair["right_only"] == 2
    assert pair["ci"] == [0.25, 0.25]


def report():
    return json.loads((public.ROOT / "docs/virtual-shelf.json").read_bytes())


def test_published_numbers_and_plan():
    assert public.verify() == dict(
        pickups=15516,
        answered=13559,
        matches=[3897, 7465, 9951],
        improvement=39.018,
        keep_later_observation=True,
    )


def test_corrupt_aggregates_fail():
    for key, new in [("n", 15515), ("answered", True), ("people", 49)]:
        data = report()
        data["settings"][0][key] = new
        with pytest.raises(ValueError):
            public.reconcile(data)
    data = report()
    data["groups"]["opening"]["paired"]["first_last"]["right_only"] += 1
    with pytest.raises(ValueError, match="Paired"):
        public.reconcile(data)
    data = report()
    data["settings"][0]["methods"]["first"]["expected"] = float("nan")
    with pytest.raises(ValueError, match="shuffle"):
        public.reconcile(data)
