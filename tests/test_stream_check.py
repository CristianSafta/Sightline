"""Synthetic audit cases with the same workload and no action footage."""

from copy import deepcopy

import pytest

from scripts.stream_check import check
from scripts.stream_metrics import Candidate, Stream, compare


@pytest.fixture(scope="module")
def results():
    records = []
    for j in range(12):
        items = tuple(
            Candidate(
                60 + 90 * i, 30 + i * 4, "reach" if i % 3 else "unknown", "shelf" if i % 3 else "reach"
            )
            for i in range(11 + int(j < 5))
        )
        records.append(Stream((((44, 80), (200, 246), (540, 587), (1730, 1840)), (), (), (), ()), items))
    return compare(records)


def test_workload(results):
    check(results)


@pytest.mark.parametrize(
    "path",
    [
        "methods.gate.fp_per_minute",
        "methods.five.calls",
        "methods.confirm_two.images",
        "methods.two.fn",
        "grid.mean",
        "whole_event.strict.precision",
        "contrasts.gate_to_two.recall_pp.low",
        "methods.rescue_five.alerts",
        "methods.gate.errors.reach",
        "resamples",
        "proposals",
    ],
)
def test_reject_count_change(results, path):
    data = deepcopy(results)
    row = data
    *steps, name = path.split(".")
    for field in steps:
        row = row[field]
    row[name] = 999_999
    with pytest.raises(ValueError):
        check(data)


def test_reject_switch(results):
    changed = deepcopy(results)
    changed["outcome"] = "larger_test" if results["outcome"] == "miss" else "miss"
    with pytest.raises(ValueError):
        check(changed)
