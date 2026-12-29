"""Artificial intervals exercise the adjacency rules with no need for the private archive."""

import json

import pytest

from scripts.chains_check import ROOT, check, verify
from tools.merl.chains import INSIDE, PRODUCT, REACH, SHELF, WITHDRAW, window


def events(labels, differences=None):
    # Ten-frame intervals make it possible to test overlaps and shared endpoints.
    if differences is None:
        differences = [1] * (len(labels) - 1)
    end = 0
    result = []
    for delta, label in zip([1, *differences], labels, strict=True):
        start = end + delta
        end = start + 9
        result.append((start, end, label))
    return result


@pytest.mark.parametrize("edge", range(4))
@pytest.mark.parametrize(
    ("delta", "strict", "shared"), [(-1, 0, 0), (0, 0, 1), (1, 1, 1), (30, 1, 1), (31, 0, 0)]
)
def test_bounds_apply_to_each_transition(edge, delta, strict, shared):
    diffs = [1, 1, 1, 1]
    diffs[edge] = delta
    seq = events([SHELF, REACH, INSIDE, WITHDRAW, PRODUCT], diffs)
    for lo, expect in ((1, strict), (0, shared)):
        w = window([seq], lo, 30)
        assert w["product"] == expect
        assert w["linked"] == (expect if edge == 0 else 1)
        assert w["all_product"] == (1 if edge == 0 else expect)
        assert w["other"] == w["linked"] - expect


def test_repeated_shelf_inspection_and_separate_takes():
    runs = [
        events([SHELF, REACH, WITHDRAW, SHELF, REACH, INSIDE, WITHDRAW, PRODUCT]),
        events([REACH, WITHDRAW, PRODUCT]),
        [(1, 4, SHELF), (5, 9, REACH)],
        [(10, 14, WITHDRAW), (15, 22, PRODUCT)],
        [(1, 23, SHELF)],
        [(24, 31, REACH)],
    ]
    assert window(runs, 1, 30) == dict(
        min=1,
        max=30,
        linked=3,
        product=1,
        shelf=1,
        other=1,
        all_product=2,
        all_shelf=1,
        all_other=2,
    )


@pytest.mark.parametrize(
    "middle", [[], [INSIDE], [INSIDE, INSIDE, WITHDRAW], [PRODUCT, WITHDRAW], [WITHDRAW, INSIDE]]
)
def test_no_skipping_or_imputing_labels(middle):
    w = window([events([SHELF, REACH, *middle, PRODUCT])], 1, 30)
    assert w["linked"] == w["other"] == w["all_other"] == 1
    assert w["product"] == w["shelf"] == 0


def test_no_wrapping_from_end_to_start():
    assert window([events([REACH, WITHDRAW, SHELF])], 1, 30)["linked"] == 0


def test_release_lock_and_normalized_line_endings(tmp_path):
    expected = verify()
    target = tmp_path / "docs/action-chains.json"
    target.parent.mkdir()
    source = (ROOT / "docs/action-chains.json").read_bytes().replace(b"\r\n", b"\n")
    target.write_bytes(source.replace(b"\n", b"\r\n"))
    assert verify(tmp_path) == expected
    target.write_bytes(source + b" ")
    with pytest.raises(ValueError, match="summary"):
        verify(tmp_path)


@pytest.mark.parametrize("field", ["linked", "all_shelf", "other", "min", "max", "product", "shelf"])
def test_count_or_rule_drift(field):
    data = json.loads((ROOT / "docs/action-chains.json").read_bytes())
    data["windows"][2][field] += 1
    with pytest.raises(ValueError):
        check(data)


def test_boundary_exclusions_are_counted_twice():
    data = json.loads((ROOT / "docs/action-chains.json").read_bytes())
    reasons = data["excluded_1_30"]
    reasons["other"] += 1
    reasons["shared"] -= 1
    with pytest.raises(ValueError, match="exclusions"):
        check(data)


def test_larger_window_keeps_complete_paths():
    data = json.loads((ROOT / "docs/action-chains.json").read_bytes())
    wider = data["windows"][3]
    wider["product"] -= 10
    wider["other"] += 10
    with pytest.raises(ValueError, match="lost"):
        check(data)
