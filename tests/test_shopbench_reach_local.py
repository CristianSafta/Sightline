"""Paired gaze re-test. No inference, network calls or held-out reference reads."""

import copy

import pytest

from scripts import shopbench_hand as hand
from scripts import shopbench_reach_local as local
from sightline.encounters.models import Sample


def visit():
    times = [0, 83, 167, 250, 333]
    case = dict(shopper="a", scenario="stop_short", frames=len(times), duration_ms=417)
    truth = dict(
        first_look="apple",
        first_reach="berry",
        products=[{"id": "apple"}, {"id": "berry"}],
        events=[dict(kind="attempt", product="berry", start_ms=83, end_ms=250)],
        tracks=[dict(wrist=[0, 0, 0], grip=None) for _ in times],
        gaze=[dict(state="target", product="apple", x=0.2, y=0.5, ms=t) for t in times],
    )
    truth["gaze"][-1] = dict(ms=333, state="ignore")
    return {"a": (case, truth)}


def test_shared_targets_windows_and_missing_visibility():
    old = visit()
    new = copy.deepcopy(old)
    new["a"][1]["tracks"][1]["wrist"][0] = 0.04
    new["a"][1]["gaze"][2]["state"] = "ignore"
    frames = local.matched_frames(old, new)
    before = {"a": {t: Sample(state="away", ms=t) for _, t in frames}}
    after = copy.deepcopy(before)
    before["a"][0] = Sample(ms=0, state="target", x=0.2, y=0.5)
    for t in (83, 167, 333):
        after["a"][t] = Sample(ms=t, state="target", x=0.2, y=0.5)
    result = local.paired(frames, before, after)
    total = result["overall"]
    assert total["eligible"] == 3 and total["ignored"] == total["changed_label"] == 1
    assert total["gained"] == total["lost"] == 1 and total["delta"] == 0
    assert total["original_mapped"] == total["corrected_mapped"] == 1
    assert total["original_false_away"] == total["corrected_false_away"] == 2
    assert total["lost_to_away"] == 1 and not total["lost_to_unclear"]
    assert total["changed_prediction"] == 2 and total["ci95"] is None
    assert result["opening"]["lost"] == 1
    assert result["attempt_window"]["scheduled"] == 2  # The right boundary is excluded.
    assert result["attempt_window"]["eligible"] == result["attempt_window"]["gained"] == 1
    assert result["changed_wrist"]["delta"] == 1
    assert result["same_wrist"]["gained"] == 0
    del after["a"][0]
    with pytest.raises(ValueError, match="clocks"):
        local.paired(frames, before, after)


def test_mismatched_motion_or_window_fails_closed():
    old = visit()
    new = visit()
    new["a"][1]["tracks"][3]["grip"] = "apple"
    with pytest.raises(ValueError, match="grip"):
        local.matched_frames(old, new)
    new["a"][1]["events"][0]["start_ms"] = 0
    with pytest.raises(ValueError, match="event"):
        local.matched_frames(old, new)
    with pytest.raises(ValueError, match="IDs"):
        local.matched_frames(old, {})


def test_corrected_peak_is_a_paired_timestamp_inside_one_attempt():
    rows = visit()
    frames = local.matched_frames(rows, rows)
    peak = {"id": "a", "peak": 1}
    local.mark_peaks([peak], rows, frames)
    assert [key for key, row in frames.items() if "corrected_peak" in row[-1]] == [("a", 83)]
    for invalid in ([], [peak, peak], [dict(peak, peak=3)], [dict(peak, peak=-1)]):
        with pytest.raises(ValueError):
            local.mark_peaks(invalid, rows, local.matched_frames(rows, rows))


@pytest.mark.skipif(not (local.DATA / "manifest.json").exists(), reason="ShopBench bundle absent")
def test_same_development_short_reaches_and_hand_clocks():
    _, rows = local.cohort(local.DATA)
    assert len(rows) == 42 and sum(c["frames"] for c, _ in rows.values()) == 5741
    assert all(c["split"] == "dev" for c, _ in rows.values())
    assert sum(e["kind"] == "attempt" for _, truth in rows.values() for e in truth["events"]) == 60
    result = hand.study(case_ids=list(rows))
    assert result["visits"] == 42 and result["phases"]["opening"]["samples"] == 42
    assert result["phases"]["attempt"]["samples"] == 72
    with pytest.raises(ValueError, match="nonempty"):
        hand.study(case_ids=[])
