"""Counterexamples and exact accounting for the comparison of two frame schedules."""

import itertools
from types import SimpleNamespace

import pytest

from scripts.encounter_selection import (
    ARMS,
    FRAMES,
    TIMES,
    covered,
    matched,
    measure,
    reading,
    source,
    summarize,
    windows,
)


def test_known_clip_and_old_stream_are_excluded_with_margin():
    n = 1981 + FRAMES - 1
    assert list(windows(n, 1831, [])) == [(1981, [])]
    assert list(windows(n - 1, 1831, [])) == []
    assert list(windows(2370, 2401, [])) == [(1831, [])]
    assert list(windows(2370, 2400, [])) == []


def test_windows_exclude_partial_reaches_and_keep_every_internal_event():
    a, b = 1831, 2370
    for span in [(a - 50, a - 6), (a - 100, a + 200), (b - 2, b + 8), (b + 6, b + 9)]:
        assert not list(windows(b, 3001, [span]))
    assert list(windows(b, 3001, [(a + 7, a + 10), (b - 8, b - 7)])) == [
        (a, [[a + 7, a + 10], [b - 8, b - 7]])
    ]


def test_one_to_one_and_timing_sensitivity():
    events = [(10, 40), (18, 20)]
    assert matched(events, [30, 19]) == {0, 1}
    assert matched(events, [19]) == {1}
    assert matched([(12, 13)], [10, 14], 6) == {0}
    assert matched([(12, 13)], [10, 14]) == set()
    assert matched([(12, 13), (20, 27)], [6, 33], 6) == {0, 1}


def test_earliest_deadline_matches_exhaustive_assignment_even_with_overlaps():
    spans = list(itertools.combinations_with_replacement(range(3), 2))
    for refs in itertools.combinations_with_replacement(spans, 3):
        for times in itertools.combinations_with_replacement(range(3), 3):
            for tol in (0, 1):
                expected = max(
                    sum(a - tol <= t <= b + tol for t, (a, b) in zip(times, order, strict=True))
                    for order in itertools.permutations(refs)
                )
                assert len(matched(refs, times, tol)) == expected


def test_frames_coverage_requires_a_prior_picture():
    assert source(1831, TIMES[0]) == 1831
    assert source(1831, TIMES[-1]) == 1831 + 537
    with pytest.raises(ValueError):
        source(1831, 17001)
    assert covered([(5, 20)], [5, 6, 7], 1) == 0
    assert covered([(5, 20)], [0, 5, 21], 2) == 0
    assert covered([(5, 20)], [0, 5, 20], 2) == 1
    assert covered([(5, 20)], [0, 5, 20], 1) == 1


def test_reach_count_does_not_use_contact_or_attempt():
    ref = {"start": 1801, "intervals": [(1801 + 10, 1801 + 16)]}
    items = [SimpleNamespace(kind=kind, ms=500) for kind in ("touch", "attempt", "lift")]
    assert reading(ref, items, TIMES)["reported"] == 0
    assert not reading(ref, None, [])["usable"]
    assert reading(ref, [], TIMES)["usable"]


def test_summary_has_failures_and_silent_people_in_denominator():
    ref = {"start": 10, "intervals": [(20, 30), (50, 60)]}
    events = [SimpleNamespace(kind="reach", ms=t) for t in (500, 583)]
    first = {"labeled": 2, "chosen": reading(ref, events, TIMES), "even": reading(ref, None, [])}
    silent = {"start": 10, "intervals": []}
    other = {"labeled": 0, **{arm: reading(silent, [], TIMES) for arm in ARMS}}
    rows = [first] + [other] * 7
    result = summarize(rows)
    assert result["chosen"]["exact"] == {"matched": 1, "missed": 1, "unmatched": 1, "f1": 0.5}
    assert result["even"]["exact"] == measure(2, 0, 0)
    assert result["even"]["usable"] == 7
    assert result["exact"]["people_chosen_more"] == 1
    assert result["exact"]["people_tied"] == 7
    assert result["exact"]["neither"] == 1
    assert measure(0, 0, 0)["f1"] is None
    with pytest.raises(ValueError):
        summarize(rows[:7])


def test_only_aggregate_counts_ship_and_the_two_schedules_reconcile():
    import json

    from scripts.encounter_selection import ROOT

    result = json.loads((ROOT / "docs" / "encounter-selection.json").read_bytes())
    assert set(result) == {"clips", "seconds_per_clip", "labeled", "chosen", "even", "exact", "tolerant"}
    assert result["clips"] == 8 and result["seconds_per_clip"] == 18
    n = result["labeled"]
    assert type(n) is int and n >= 0
    for arm in ARMS:
        block = result[arm]
        assert set(block) == {
            "selected",
            "usable",
            "reported",
            "covered",
            "two_inside",
            "exact",
            "tolerant",
        }
        assert 0 <= block["usable"] <= block["selected"] <= 8
        assert 0 <= block["two_inside"] <= block["covered"] <= n
        assert block["exact"]["matched"] <= block["tolerant"]["matched"]
        for mode in ("exact", "tolerant"):
            hits = block[mode]["matched"]
            assert 0 <= hits <= min(n, block["reported"])
            assert block[mode] == measure(n, block["reported"], hits)

    for mode in ("exact", "tolerant"):
        block = result[mode]
        assert set(block) == {
            "both",
            "chosen_only",
            "even_only",
            "neither",
            "people_chosen_more",
            "people_even_more",
            "people_tied",
        }
        assert all(type(k) is int and k >= 0 for k in block.values())
        assert block["both"] + block["chosen_only"] == result["chosen"][mode]["matched"]
        assert block["both"] + block["even_only"] == result["even"][mode]["matched"]
        assert block["both"] + block["chosen_only"] + block["even_only"] + block["neither"] == n
        assert block["people_chosen_more"] + block["people_even_more"] + block["people_tied"] == 8
