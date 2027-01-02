"""Ground truth is generated independently, before loading any Astra predictions."""

from types import SimpleNamespace

import pytest

from scripts import shopbench_inspection_results as results
from tools.scene.shopbench import inspection
from tools.scene.shopbench.controls import PEOPLE, transfer
from tools.scene.shopbench.director import Visit


def tracks(n, distance=0.12, visible=80):
    return [
        dict(
            eye=[0, 0.4, 0.075],
            grip="apple",
            units={"apple": dict(xyz=[0, distance if i else 0, 0], pixels=visible)},
        )
        for i in range(n)
    ]


def test_close_requires_visible_held_motion_toward_shopper():
    assert inspection.close_window(tracks(2), "apple", 0, 1) == (1, 2)
    assert inspection.close_window(tracks(3, 0.04), "apple", 0, 2) is None
    assert inspection.close_window(tracks(3, visible=79), "apple", 0, 2) is None
    frames = tracks(2)
    frames[1]["grip"] = None
    assert inspection.close_window(frames, "apple", 0, 1) is None
    frames = tracks(2)
    frames[1]["eye"][1] += 0.12
    assert inspection.close_window(frames, "apple", 0, 1) is None


@pytest.mark.parametrize("person", PEOPLE)
def test_paired_transfers_control_for_actor_clock_ending_and_visibility(person):
    # A deterministic eye position lets the base install exercise the actual
    # transfer motion and label rule without a graphics context or rig cache.
    lateral, direct = (transfer(person, close=flag) for flag in (False, True))
    assert lateral.id != direct.id and lateral.pair == direct.pair
    assert lateral.rig == direct.rig and lateral.frames == direct.frames
    assert lateral.products == direct.products and lateral.events == direct.events
    assert lateral.split == direct.split == "control"
    assert lateral.fork == direct.fork

    def positions(visit):
        action = visit.actions[0]
        key = visit.key(action.row)
        frames = [
            {
                "eye": [0.56, 0.16, 1.6],
                "grip": key if action.close <= f <= action.release else None,
                "units": {key: {"xyz": action.movement(f)[0].tolist(), "pixels": 1000}},
            }
            for f in range(visit.frames)
        ]
        return frames, [e["kind"] for e in inspection.events(visit, frames)]

    before, negative = positions(lateral)
    after, positive = positions(direct)
    assert before[: lateral.fork] == after[: direct.fork]
    assert before[-1] == after[-1]
    assert negative == ["reach", "touch", "lift", "misplaced"]
    assert positive == ["reach", "touch", "lift", "inspect", "misplaced"]


@pytest.mark.parametrize(
    "turned,close,basis",
    [(True, True, "both"), (True, False, "turn"), (False, True, "close"), (False, False, None)],
)
def test_one_inspection_per_gesture(turned, close, basis):
    action = SimpleNamespace(
        kind="inspect" if turned else "hold",
        row=0,
        pull=0,
        back=4,
        events=lambda: [("lift", 1, 3)] + ([("inspect", 3, 5)] if turned else []),
    )
    visit = SimpleNamespace(
        actions=[action], events=[dict(kind="lift", start_ms=83)], key=lambda _: "apple"
    )
    result = inspection.events(visit, tracks(5, 0.1 if close else 0))
    assert [e.get("basis") for e in result[1:]] == ([basis] if basis else [])
    if basis:
        assert result[1]["kind"] == "inspect"
        assert result[1]["start_ms"] == (83 if close else 250)


def test_seated_adjustment_and_stopped_reach_remain_distinct():
    for name in ("straighten", "stop_short", "seated_grip"):
        visit = Visit(0, name)
        assert inspection.events(visit, []) == visit.events


def test_published_transitions():
    report = results.reach.load(results.REPORT)
    assert report["readings"] == 187 and report["extra_cost"] == 0
    for mode, values in report["methods"].items():
        a, b = values["before"], values["after"]
        assert a["path"] + len(values["gained"]) - len(values["lost"]) == b["path"]
        assert a["outcome"] == b["outcome"] == b["clips"]
        assert len(report["failures"][mode]) == b["clips"] - b["path"]
        assert report["shared"][mode]["before"]["clips"] == 24
    adaptive = report["methods"][results.phase.ADAPT]
    assert adaptive["lost"] == ["292810cb83ff"] and len(adaptive["gained"]) == 39
    assert adaptive["after"]["inspect"]["expected"] == 70


@pytest.mark.skipif(not (results.ROOT / "manifest.json").exists(), reason="Optional v1.2 release")
def test_reproduce_v12_from_videos_and_archives():
    assert results.rescore() == results.reach.load(results.REPORT)
