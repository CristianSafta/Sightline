"""Scoring and integrity checks for the blind ShopBench browser capture."""

import json

import pytest

from scripts import shopbench_frames as timing


def event(kind, start, end, product="berry"):
    return dict(kind=kind, start_ms=start, end_ms=end, product=product)


def test_full_clearance_needs_the_right_unit_inside_each_lift_and_return():
    events = [
        event("lift", 100, 200),
        event("return", 500, 600),
        event("lift", 700, 800),
        event("return", 900, 1000),
    ]
    tracks = []
    for i in range(10):
        units = {
            "berry": dict(
                xyz=[0, 0.0675 if i == 2 else 0.06751, 1], pixels=79 if i in (1, 7, 8) else 80
            ),
            "apple": dict(xyz=[0, 0.2, 1], pixels=300),
        }
        tracks.append(dict(ms=i * 100, units=units))
    windows = timing.opportunities(dict(tracks=tracks, events=events))
    assert windows["lift"] == [{1}, {7}]
    assert windows["clearance"] == [{3, 4}, set()]
    found = timing.coverage("revisit_same_unit", windows, [0, 3, 4, 5, 9], unchanged=True)
    assert found["clearance"] == [True, False]
    assert found["unchanged"] == [False]
    events[-1]["product"] = "apple"
    with pytest.raises(ValueError, match="preceding lift"):
        timing.opportunities(dict(tracks=tracks, events=events))


def test_half_open_attempts_require_both_windows_and_distinguish_the_matched_family():
    tracks = [dict(ms=i * 100) for i in range(8)]
    events = [event("attempt", 100, 300), event("attempt", 400, 600), event("touch", 600, 700)]
    windows = timing.opportunities(dict(tracks=tracks, events=events))
    results = timing.coverage("two_misses_grip", windows, [0, 1, 2, 6, 7])
    assert results["attempt"] == [True, False]
    assert results["touch"] == [True]
    assert results["repeated"] == [False]
    indices = [0, 1, 4, 6, 7]
    assert timing.coverage("two_misses_return", windows, indices)["repeated"] == [True]
    assert "repeated" not in timing.coverage("two_misses", windows, indices)
    assert timing.coverage("two_misses", windows, indices)["all_repeated"] == [True]
    assert timing.coverage("browse", windows, [1, 2, 3, 4, 7])["original"] == [False]


def test_browser_picks_require_distinct_verified_indices_and_log_fallbacks():
    row = dict(id="a", frames=15, duration_ms=1250)
    picks = dict(
        id="a",
        verified_frames=15,
        warning="low-motion",
        fallback=True,
        even5=[0, 4, 7, 11, 14],
        even12=[round(i * 14 / 11) for i in range(12)],
        motion=[0, 3, 7, 10, 14],
        key=[0, 3, 7, 10, 14],
    )
    timing.check_selection(row, picks)
    for changes in (
        dict(fallback=False),
        dict(key=picks["even5"]),
        dict(key=[0, 3, 3, 10, 14]),
        dict(even5=picks["motion"]),
        dict(even12=[*range(11), 14]),
        dict(verified_frames=14),
    ):
        with pytest.raises(ValueError):
            timing.check_selection(row, picks | changes)


def test_published_development_selections_replay_when_bundle_is_present():
    saved = json.loads(timing.REPORT.read_bytes())
    assert saved["split"] == "dev" and saved["clips"] == 144 and saved["shoppers"] == 6
    assert saved["totals"]["clearance"] == 72 and saved["totals"]["repeated"] == 12
    clips = json.loads(timing.WINDOWS.read_bytes())
    assert clips["manifest_sha256"] == saved["manifest_sha256"]
    frames = json.loads(timing.CAPTURE.read_bytes())
    tracks = json.loads((timing.ROOT / "docs/shopbench-track.json").read_bytes())
    assert tracks["manifest_sha256"] == frames["manifest_sha256"] == saved["manifest_sha256"]
    assert len(clips["clips"]) == 144
    for row, selected in zip(clips["clips"], frames["cases"], strict=True):
        assert row["id"] == selected["id"]
        n = selected["verified_frames"]
        for ranges in row["windows"].values():
            assert all(0 <= start <= end < n for start, end in ranges)
        assert len(set(tracks["cases"][row["id"]]["selected5"])) == 5
    if (timing.DATA / "manifest.json").is_file():
        details = []
        assert timing.evaluate(timelines=details) == saved
        assert details == clips["clips"]


def test_intervals_separate_episodes_and_gaps_in_visibility():
    assert timing.intervals({"touch": [{3}, {4, 5}], "clearance": [{8, 9, 11, 12}]}) == {
        "touch": [[3, 3], [4, 5]],
        "clearance": [[8, 9], [11, 12]],
    }
