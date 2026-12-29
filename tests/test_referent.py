"""Keep the two instructions, the same setting and the denominator together."""

from __future__ import annotations

import pytest

from tools.referent.score import compare_pairs, interpret, keys, outcomes, score


def test_follows_eyes():
    labels = {k: k[-1] for k in keys(["s", "t"])}
    row = outcomes(["s", "t"], labels)
    assert row["eyes"]["tracks"] == row["eyes"]["n"] == 4
    assert row["head"]["same"] == row["head"]["n"] == 4
    assert row["correct"] == row["answered"] == 8
    assert row["complete"] == 2
    assert row["follows_head"] == row["opposed"] == 4


def test_follows_head():
    labels = {k: k[-2] for k in keys(["s"])}
    row = outcomes(["s"], labels)
    assert row["eyes"]["same"] == 2
    assert row["head"]["tracks"] == 2
    assert row["correct"] == row["aligned"] == 2
    assert row["opposed"] == row["complete"] == 0


@pytest.mark.parametrize(
    ("raw", "valid", "expected"),
    [
        ("A", True, "A"),
        ("B", False, "U"),
        ("b", True, "U"),
        ("A.", True, "U"),
        ("A or B", True, "U"),
        ("U", True, "U"),
    ],
)
def test_incomplete(raw, valid, expected):
    assert interpret(dict(raw=raw, audited=valid)) == expected


def test_gain_and_loss_stay_paired():
    cases = keys(["s", "t"])
    a = dict(zip(cases, "ABABUABA", strict=True))
    b = dict(zip(cases, "BAABABAA", strict=True))
    change = compare_pairs(["s", "t"], a, b)
    assert change == dict(both=1, lost=1, gained=1, neither=1, differences={"s": -1, "t": 1})
    first = outcomes(["s", "t"], a)
    assert first["answered"] == 7
    assert first["eyes"] == dict(n=4, tracks=2, same=0, incomplete=1, reverse=1)


def test_missing_or_extra_choice():
    labels = {k: k[-2] for k in keys(["s"])}
    settings = {"s": {"view": "front", "spacing": 1}}
    methods = {m: labels.copy() for m in ("photo", "close", "examples")}
    group, _ = score(settings, methods)
    assert group["photo"]["views"]["front"]["correct"] == 2
    assert group["photo"]["spacing"]["1"]["n"] == 4
    methods["photo"]["sBB"] = "?"
    with pytest.raises(ValueError):
        score(settings, methods)
    del methods["photo"]["sBB"]
    with pytest.raises(ValueError):
        score(settings, methods)
