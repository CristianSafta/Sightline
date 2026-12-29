"""No data needed. Exercise every four-letter state and both orders."""

from collections import Counter
from itertools import product

import numpy as np
import pytest

from tools.turn_pairs import design as d
from tools.turn_pairs import readings, report
from tools.turn_pairs import score as s


def test_all_states():
    for letters in map("".join, product("ABUX", repeat=4)):
        values = s.vector(letters)
        t = letters[1:3]
        true = sum(x == y for x, y in zip(t, "BA", strict=True))
        false = sum(x == y for x, y in zip(t, "AB", strict=True))
        calls = sum(v in "AB" for v in letters[::3])
        assert values == dict(
            both=int(true == 2),
            strict=int(letters == "UBAU"),
            correct=true,
            opposite=false,
            direction=calls,
            gap=true + false - calls,
            signed=true - false,
            controlsWithheld=int(letters[::3] == "UU"),
            resolved=int(true + false == 2),
        )
        if "U" in t or "X" in t:
            assert s.classify(letters) == "incomplete"
        elif t[0] == t[1]:
            assert s.classify(letters) == "sameSide"
        elif t == "BA":
            assert s.classify(letters) == "both"
        else:
            assert s.classify(letters) == "reverse"
    with pytest.raises(ValueError):
        s.classify("ABU?")


def test_unusable_is_not_a_valid_abstention():
    rows = [dict(group="a", methods={"r": seq}) for seq in ("UBAU", "XBAU", "UBAX", "UABU", "XUXX")]
    v = s.tally(rows, "r")
    assert v["states"] == {"both": 3, "reverse": 1, "incomplete": 1, "sameSide": 0}
    assert v["strict"] == 1 and v["bothWithheld"] == 2
    assert v["changes"] == {"right": 6, "opposite": 2, "unclear": 1, "failed": 1}
    assert v["anyFailed"] == 3
    assert v["withAtLeastOne"] == {"both": 1, "strict": 1, "opposite": 1, "direction": 0}


def test_align_both_screen_sides_and_prior_ledger():
    # Chronological 22,25,52,55 expected earlier, later, earlier, withheld.
    for poses, earlier_left, old_pose in (
        ("ml", True, "lm"),
        ("ml", False, "lm"),
        ("lr", True, "lr"),
        ("mr", False, "mr"),
    ):
        source = []
        for markers, expected in zip(d.EDGES, "ABAU", strict=True):
            reversed_input = poses != old_pose
            old = dict(A="B", B="A", U="U")[expected] if reversed_input else expected
            source.append(
                dict(
                    group="01",
                    poses=old_pose,
                    markers=markers[::-1] if reversed_input else markers,
                    case="turnSame" if markers[0] == markers[1] else "turnChanged",
                    steady=True,
                    close=False,
                    calls=[old * 3] * 4,
                )
            )
        rows = [
            dict(
                group="01",
                poses=poses,
                earlierLeft=earlier_left,
                geometry=dict(close=[False] * 4, steady=[True] * 4, head="ABAU"),
                answers=dict(visible="ABAU" if earlier_left else "BABU"),
            )
        ]
        aligned = s.assemble(rows, source)
        assert set(aligned[0]["methods"].values()) == {"ABAU"}
        assert s.tally(aligned, "intel2")["states"]["both"] == 1
        with pytest.raises(ValueError):
            s.chrono(source * 2)


def test_all_disjoint_transitions_are_counted():
    rows = [dict(group="g", methods={"one": a * 4, "two": b * 4}) for a, b in product("ABUX", repeat=2)]
    out = s.transitions(rows, "one", "two")
    assert out["changes"] == out["controls"] == [[2] * 4] * 4
    assert out["resolved"] == [[4, 4], [4, 4]]
    assert out["controlsWithheld"] == [[1, 3], [3, 9]]
    assert sum(map(sum, out["states"])) == 16


def test_person_sampling_and_signed_intervals():
    people = ["01", "02", "03", "04"]
    sample = [
        dict(group=g, poses=p, methods=dict(x=sig))
        for p in d.PAIRS
        for g, sig in zip(people, ("UBAU", "UABU", "UUAU", "BABA"), strict=True)
    ]
    selected = np.random.Generator(np.random.PCG64(544)).integers(4, size=(500, 4))
    values = np.array([6, -6, 3, -6])
    actual = report.weights(4, 544, 500)
    assert np.all(actual.sum(axis=1) == 4)
    fields, by_person = report.totals(sample, ["x"])
    np.testing.assert_array_equal(by_person[:, 0, fields.index("signed")], values)
    expected = values[selected].sum(axis=1)
    np.testing.assert_array_equal(actual @ values, expected)
    lo, hi = np.quantile(expected / 24, (0.025, 0.975))
    assert report.interval(values, actual, 24) == dict(count=-3, denominator=24, lower=lo, upper=hi)
    with pytest.raises(ValueError):
        report.totals(sample[:-1], ["x"])


def test_ledger_unique_keys_and_invalid_replies():
    data = [
        dict(name=f"{g}-{p}-{e}", mode=mode, audited=True, raw=" A\n")
        for g, p, _, extra in d.plan()
        for e in d.EDGES
        for mode in (d.MODES if extra else ("visible",))
    ]
    assert len(data) == 984
    data[0]["audited"] = False
    data[1]["raw"] = "uncertain"
    data[2]["raw"] = "U"
    data[3]["raw"] = "X"
    predictions, issues = readings.parse(data)
    assert [v[2] for v in issues] == ["presentation", "format", "format"]
    assert Counter(predictions.values()) == {"A": 980, "U": 1, "X": 3}
    with pytest.raises(ValueError):
        readings.parse(data[1:])
    with pytest.raises(ValueError):
        readings.parse([*data, data[0]])
