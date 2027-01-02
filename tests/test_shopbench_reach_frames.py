"""Matched clips must preserve their answers while their frame picks may change."""

import pytest

from scripts.shopbench_reach_frames import delta, paired_windows, score
from tools.scene.shopbench.director import Visit, ms


def test_paired_changes_preserve_offsetting_gains_and_losses():
    assert delta([True, False, True], [False, True, True]) == dict(
        n=3, original=2, corrected=2, gained=1, lost=1
    )
    with pytest.raises(ValueError):
        delta([True], [])


def test_near_miss_windows_hold_the_clock_fixed_and_separate_retractions():
    visit = Visit(0, "two_misses")
    row = dict(
        id=visit.id,
        shopper=visit.shopper,
        scenario=visit.scenario,
        frames=visit.frames,
        duration_ms=ms(visit.frames),
        pair=None,
        sha256="old",
    )
    truth = dict(events=visit.events, tracks=[dict(ms=ms(i)) for i in range(visit.frames)])
    revised = dict(row, sha256="new")
    windows = paired_windows(row, revised, truth, truth)
    assert windows["before"][1] == windows["after"][0]
    assert windows["reversal"][0] < windows["attempt"][0]
    first, second = visit.actions
    images = [0, first.close, second.close, visit.frames - 1]
    for include_rest in (False, True):
        indices = sorted([*images, first.end if include_rest else second.release])
        hits = score({row["id"]: (row, windows)}, {row["id"]: {"key": indices}}, "key")
        assert hits["all_repeated"] == [True]
        assert hits["bracketed"] == [include_rest, include_rest]
    with pytest.raises(ValueError, match="Changed frames"):
        paired_windows(row, dict(revised, frames=visit.frames - 1), truth, truth)
    with pytest.raises(ValueError, match="labels changed"):
        paired_windows(row, revised, truth, dict(truth, events=[]))


def test_pair_level_counts_require_both_endings_and_separate_decision_evidence():
    clips = {}
    for clip in ("grip", "return"):
        row = dict(scenario="two_misses_" + clip, pair="pair")
        windows = dict(
            attempt=[{1}, {3}],
            reversal=[{1}, {3}],
            before=[{0}, {2}],
            after=[{2}, {4}],
            touch=[{5}],
            clearance=[{6}] if clip == "return" else [],
        )
        clips[clip] = row, windows
    picks = {"grip": {"key": [0, 1, 3, 5, 9]}, "return": {"key": [0, 1, 3, 5, 9]}}
    hits = score(clips, picks, "key")
    assert hits["matched_pairs"] == [True]
    assert hits["sequence_pairs"] == hits["ending_pairs"] == [False]
    picks["return"]["key"] = [0, 1, 3, 6, 9]
    assert score(clips, picks, "key")["sequence_pairs"] == [True]
    with pytest.raises(ValueError, match="Incomplete matched pair"):
        score({"grip": clips["grip"]}, picks, "key")
