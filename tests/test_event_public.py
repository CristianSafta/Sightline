"""Corrupt each part of the public reconciliation without needing research videos."""

from __future__ import annotations

import pytest

from scripts import events_check as ec
from tools.shelf_events.browser_score import compare, native
from tools.shelf_events.cuts import boundaries


def test_public_arms_and_browser_cost():
    assert ec.verify() == {
        "full": {"offers": 421, "prior_both": 72},
        "cuts": {"offers": 381, "prior_both": 62},
        "chrome": {"offers": 323, "prior_both": 58},
    }


@pytest.mark.parametrize(
    "section,field",
    [("cost", "timely"), ("cost", "failed"), ("cost", "offers"), ("score", "without_reverse")],
)
def test_whole_rejects_unbalanced_totals(section, field):
    whole = ec.read(ec.ROOT, "shelf-events", ec.WHOLE)
    whole["arms"]["paired"][section][field] += 1
    with pytest.raises(ValueError):
        ec.continuous(whole)


def test_differences_and_both_times_use_all_gestures():
    whole = ec.read(ec.ROOT, "shelf-events", ec.WHOLE)
    browser = ec.read(ec.ROOT, "edge-browser", ec.BROWSER)
    browser["comparison"]["chrome-full"]["loss"] -= 1
    with pytest.raises(ValueError, match="Incomplete pair"):
        ec.short(browser, whole)
    browser["comparison"]["chrome-full"]["loss"] += 1
    browser["arms"]["cuts"]["intact"]["prior_both"] = 66
    with pytest.raises(ValueError, match="Intact"):
        ec.short(browser, whole)


@pytest.mark.parametrize(
    "frames,ranges",
    [
        (250, [(0, 250)]),
        (501, [(0, 250), (250, 501)]),
        (517, [(0, 250), (250, 517)]),
        (518, [(0, 500), (500, 518)]),
        (1009, [(0, 500), (500, 750), (750, 1009)]),
    ],
)
def test_boundaries_retain_every_frame(frames, ranges):
    assert boundaries(list(range(0, frames, 250)), frames) == ranges


def suggestion():
    return {
        "frames": [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 19],
        "suggestions": [{"picked": [4, 6, 8, 10, 12], "clipped": False}],
    }


def test_once_only_conversion_to_native_time():
    clip = {"start": 500, "count": 20, "file": "test"}
    row = suggestion()
    native_times = [round(f * 1e6 / 30) for f in row["frames"]]
    assert native(clip, dict(row, times=native_times)) == [
        {"cue": 507, "picked": [505, 507, 509, 511, 513], "backward": 511, "clipped": False}
    ]
    with pytest.raises(ValueError, match="Different image"):
        native(clip, dict(row, times=[t + 3 for t in native_times]))
    with pytest.raises(ValueError, match="Reused peak"):
        native(clip, dict(row, suggestions=row["suggestions"] * 2))
    row["frames"].remove(4)
    with pytest.raises(ValueError, match="not in sequence"):
        native(clip, row)


def test_same_set_different_clock_and_unreadable_case():
    clips = [{"start": 20 * i, "count": 20, "file": name} for i, name in enumerate(["ok", "bad"])]
    a = suggestion()
    b = suggestion()
    b["frames"].remove(16)
    b["checked"] = 5
    flags, cost, records = compare(
        clips, {"ok": b, "bad": {"unreadable": "no preview"}}, {"ok": a, "bad": a}
    )
    assert flags == {
        "clips": 2,
        "agreed": 1,
        "unreadable": 1,
        "clock_equal": 0,
        "fully_equal": 1,
        "reopened": 5,
    }
    assert cost["chrome"]["empty"] == 1 and cost["cuts"]["empty"] == 0
    assert len(records["chrome"]) == 1 and len(records["cuts"]) == 2
