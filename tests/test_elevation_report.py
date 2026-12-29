"""Grouped public counts, including the two orders used by the ledgers."""

from copy import deepcopy
from itertools import product

import numpy as np
import pytest

from scripts import elevation_check as audit
from tools.elevation import report, turn


def test_pairing_uses_every_cell_and_never_drops_an_unclear():
    rows = [dict(methods={"one": a, "two": b}, answer="B") for a, b in product("BAU", repeat=2)]
    paired = audit.paired(rows, "one", "two")
    assert paired == dict(matrix=[[1, 1, 1], [1, 1, 1], [1, 1, 1]], both=1, gain=2, loss=2, neither=4)
    plus = deepcopy(rows)
    plus.extend([rows[1], rows[1], rows[2]])
    assert audit.paired(plus, "one", "two")["gain"] == 5
    assert audit.paired(plus, "two", "one")["loss"] == 5


def test_swaps_are_relative_to_photograph_not_screen_side():
    rows = []
    for x, y in [("A", "B"), ("B", "A"), ("A", "A"), ("B", "U"), ("U", "U")]:
        rows.append(
            dict(
                methods={"visible": x},
                answer="A",
                audit=dict(
                    swapped=y,
                    same=x,
                    later="A",
                    withinDegree=True,
                    localSame=dict.fromkeys(audit.LOCAL, "U"),
                ),
            )
        )
    result = audit.controls(rows)
    assert result["stability"] == dict(same_picture=2, other_picture=1, one_unclear=1, two_unclear=1)
    assert result["swapped"] == [[1, 1, 0], [0, 1, 1], [0, 0, 1]]
    assert result["same"]["same"] == [2, 2, 1, 2]


def test_each_participant_block_is_drawn_as_a_whole():
    actual = report.resamples()
    assert actual.shape == (20000, 50)
    assert np.all(actual.sum(1) == 50)
    sample = np.arange(50) % 4
    draws = np.random.Generator(np.random.PCG64(931721)).choice(50, size=(20000, 50), replace=True)
    totals = sample[draws].sum(1)
    np.testing.assert_array_equal(actual @ sample, totals)
    expected = np.percentile(totals, [2.5, 97.5], method="linear") / 150
    assert report.bounds(sample, actual) == dict(
        count=sample.sum(), lower=round(expected[0], 8), upper=round(expected[1], 8)
    )
    delta = report.bounds(-sample, actual)
    assert delta["count"] < 0 and delta["upper"] == round(-expected[0], 8)


def test_turn_counted_by_two_independent_implementations():
    rows = audit.read("elevation-turn")["rows"]
    a = audit.turn_tallies(rows)
    assert a == turn.summary(rows)
    assert a["turnSame"]["1/2"] == dict(
        pairs=300,
        people=50,
        counts={"direction": 141, "U": 147, "X": 12},
        peopleWithDirection=44,
        transitions={},
    )
    assert a["turnSame_steady_close"]["1/2"]["counts"] == {"direction": 40, "U": 41, "X": 3}
    assert a["changed"]["8/2"]["transitions"] == {
        "right-right": 57,
        "U-U": 41,
        "X-X": 5,
        "U-wrong": 3,
        "wrong-wrong": 1,
        "U-right": 19,
        "right-U": 24,
    }
    assert a["changed"]["4/0"]["transitions"]["wrong-right"] == 5
    for table in a.values():
        assert len(table) == 12
        for key, r in table.items():
            assert sum(r["counts"].values()) == r["pairs"]
            assert sum(r["transitions"].values()) == (0 if key.startswith("1/") else r["pairs"])
            assert 0 <= r["peopleWithDirection"] <= min(r["people"], r["counts"].get("direction", 0))


def test_full_public_audit():
    results = audit.recount()
    rows = audit.read("elevation")["rows"]
    assert results["counts"]["all"]["head"] == [122, 28, 0]
    assert results["counts"]["opposed"]["gaze"] == [15, 0, 0]
    assert results["counts"]["omit_fallback"]["people"] == 49
    assert results["counts"]["smallPitch"]["pairs"] == 82
    evidence = report.verify()
    for k in audit.METHODS:
        assert sum(results["counts"]["all"][k]) == 150
        for i, z in enumerate(audit.LABELS):
            stat = evidence["intervals"][f"{k}.{z}"]
            assert stat["count"] == results["counts"]["all"][k][i]
            assert 0 <= stat["lower"] <= stat["upper"] <= 1
    for a, b in audit.PAIRINGS:
        diff = evidence["intervals"][f"{a}-{b}.right"]
        cells = results["contrasts"][a + "-" + b]
        assert diff["count"] == cells["gain"] - cells["loss"]
        assert sum(map(sum, cells["matrix"])) == 150
    assert evidence == report.intervals(rows[::-1])


@pytest.mark.parametrize(
    "change", ["marker", "duplicate", "orientation", "gain", "extra", "steady", "tail"]
)
def test_tampered_turn_records_are_rejected(change):
    main = audit.read("elevation")["rows"]
    cases = audit.read("elevation-turn")["rows"]
    c = next(r for r in cases if r["case"] == "changed" and r["calls"][0][0] == "B")
    if change == "marker":
        c["markers"] = "52"
    elif change == "duplicate":
        cases[0] = cases[1]
    elif change == "orientation":
        c["calls"][0] = "AAA"
    elif change == "gain":
        c["calls"][-1] = "UBB"
    elif change == "extra":
        c["file"] = "forbidden"
    elif change == "steady":
        c["steady"] = not c["steady"]
    else:
        cases.pop()
    with pytest.raises(ValueError):
        audit.check_turns(main, cases)


@pytest.mark.parametrize("change", ["window", "pose", "letter", "extra", "pilot", "audit", "fallback"])
def test_tampered_primary_records_are_rejected(change):
    main = audit.read("elevation")["rows"]
    r = next(x for x in main if "audit" in x)
    if change == "window":
        r["stability"] = "missing"
    elif change == "pose":
        r["pose"] = "absent"
    elif change == "letter":
        r["methods"]["visible"] = "?"
    elif change == "extra":
        r["file"] = "forbidden"
    elif change == "pilot":
        r["flags"]["pilot"] = not r["flags"]["pilot"]
    elif change == "audit":
        del r["audit"]
    else:
        next(x for x in main if x["flags"]["fallback"])["methods"]["pose_only"] = "A"
    with pytest.raises(ValueError):
        audit.check_pairs(main)
