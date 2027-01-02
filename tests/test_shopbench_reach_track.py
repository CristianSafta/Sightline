"""The corrected reach comparison never credits a later lift to a stopped hand."""

import json

import pytest

from scripts import shopbench_reach_track as replay


def test_prefix_attempt_isolated_from_later_action_and_gaps():
    ref = dict(
        products=[dict(id="a"), dict(id="b")],
        tracks=[dict(ms=i * 100, grip=None, units={"a": {"xyz": [0, 0, 0]}}) for i in range(9)],
        events=[
            dict(kind="attempt", product="a", start_ms=100, end_ms=400),
            dict(kind="attempt", product="a", start_ms=400, end_ms=700),
            dict(kind="lift", product="a", start_ms=700, end_ms=900),
        ],
    )
    point = [80, 90]
    result = dict(
        tracks=[
            dict(points=[point, point, "missing", point, [96, 90], point, point, [125, 90], point]),
            dict(points=[[160, 90]] + [[200, 90]] * 8),
        ]
    )
    decision = dict(rule="return", peak=7, selected5=[0, 4, 5, 6, 8])
    first, second = replay.attempts(ref, result, decision)
    assert first["frames"] == second["frames"] == 3
    assert first["gap"] and first["observed"] == 2
    assert not first["false_shift"] and second["false_shift"]
    assert not first["selected"] and second["selected"]
    assert not first["false_return"] and not second["false_return"]
    decision["peak"] = 4
    first, second = replay.attempts(ref, result, decision)
    assert not first["false_return"] and second["false_return"]
    ref["tracks"][3]["grip"] = "a"
    with pytest.raises(ValueError, match="stationary"):
        list(replay.attempts(ref, result, decision))


def test_reject_unpaired_or_nondev_cases_before_tracking(tmp_path):
    original = replay.track.DATA
    with pytest.raises(ValueError, match="42 development"), replay.dataset(tmp_path):
        data = dict(
            version=1,
            fps=12,
            width=960,
            height=540,
            cases=[dict(id="one", split="dev"), dict(id="two", split="test")],
        )
        (tmp_path / "manifest.json").write_text(json.dumps(data))
        replay.corrected(tmp_path, {"one": None})
    assert replay.track.DATA == original


def test_incompatible_cache_is_rejected(tmp_path):
    stamp = replay.track.identity("old")
    path = tmp_path / "case.json"
    path.write_text(json.dumps(dict(id="case", stamp=stamp, result={})))
    with pytest.raises(ValueError, match="Incompatible"):
        replay.measurements("corrected", {"case": None}, tmp_path, 1, cached=True)
