"""Synthetic clips and aggregate checks. The optional source footage stays offline."""

from collections import Counter
from itertools import combinations

import numpy as np
import pytest

from scripts import windows_check
from tools.merl import windows as w


def actions():
    return [
        w.Action(1, 15, w.SHELF),
        w.Action(15, 26, w.REACH),
        w.Action(27, 34, w.INSIDE),
        w.Action(36, 43, w.WITHDRAW),
        w.Action(44, 70, w.PRODUCT),
        w.Action(73, 85, w.REACH),
    ]


def test_adjacent_chain_and_neighbour():
    events = actions()
    counts = Counter()
    edits = list(w.edits(170, events, counts))
    assert counts == {"events": 1, "reaches": 2, "no_shelf": 1}
    assert [e["neighbour"] for e in edits] == [False, True, False, True]
    assert all(e["clipped"] and e["inside"] and e["following"] for e in edits)
    t = edits[0]["target"]
    assert w.phases(events, t, [3, 14, 15, 16, 17, 25, 29, 33, 38, 41, 65, 76]) == [
        "prior",
        None,
        None,
        None,
        "reach",
        None,
        "inside",
        None,
        "withdraw",
        "withdraw",
        "following",
        None,
    ]


def test_wrong_event_and_extra_activity_cannot_score():
    events = actions()
    t = next(w.chains(events, Counter()))
    assert w.phases(events + [w.Action(18, 20, w.PRODUCT)], t, [17, 19, 21, 77]) == [
        "reach",
        None,
        "reach",
        None,
    ]
    assert not list(w.chains([*events[:2], w.Action(26, 27, w.SHELF), *events[2:]], Counter()))


def test_join_and_max_duration():
    events = actions()[:2]
    for start, end, reason in [
        (25, 72, "join"),
        (57, 72, "join"),
        (56, 465, "events"),
        (56, 466, "long"),
    ]:
        counts = Counter()
        list(w.chains(events + [w.Action(start, end, w.WITHDRAW)], counts))
        assert counts == {"reaches": 1, reason: 1}


def test_clock_uses_rounded_intervals_including_endpoints():
    assert w.grid(10, 20) == [10, 13, 15, 18, 20]
    assert w.grid(5, 605) == [5 + (5 * i + 1) // 2 for i in range(241)]
    for d in range(4, 601):
        frames = w.grid(1, d + 1)
        assert frames == sorted(set(frames)) and frames[0] == 1 and frames[-1] == 1 + d
    with pytest.raises(ValueError):
        w.grid(1, 602)


def test_hand_reader_cannot_use_first_picture():
    labels = ["reach", None, "inside", "withdraw", "following"]
    assert not w.coverage(labels)["both"]
    assert w.coverage([None, *labels], ceiling=True)["both"]


def test_grid_ceiling_agrees_with_exhaustive_selection():
    rng = np.random.default_rng(1104)
    for n in range(5, 11):
        for _ in range(12):
            labels = rng.choice([None, *w.Chain._fields], n).tolist()
            exact = [w.coverage(v) for v in combinations(labels, 5)]
            assert w.coverage(labels, ceiling=True) == {k: any(d[k] for d in exact) for k in w.MEASURES}


def test_duplicate_out_of_range_and_swapped_selections_fail():
    picks = [0, 1, 2, 3, 4]
    result = dict(even=picks, motion=picks, poses=picks, warning=None)
    w.verify_selection(result, 5)
    for bad in ([0, 1, 2, 2, 4], [0, 1, 2, 3, 5], [1, 0, 2, 3, 4], [0, 1, 3, 4]):
        with pytest.raises(ValueError):
            w.verify_selection({**result, "poses": bad}, 5)


def test_serial_decode_reuses_overlaps_and_keeps_invalid_boundaries_out():
    class Video:
        i = 0
        reads = 0

        def grab(self):
            self.i += 1
            return self.i <= 85

        def retrieve(self):
            self.reads += 1
            return True, np.full((680, 920, 3), self.i, np.uint8)

    def select(frames, cache):
        for i in frames:
            assert cache[i].shape == (237, 320, 4) and cache[i][0, 0].tolist() == [i, i, i, 255]
        picks = [((len(frames) - 1) * i + 2) // 4 for i in range(5)]
        return dict(even=picks, motion=picks, poses=picks, warning="low-motion")

    video = Video()
    events = actions()
    cuts = list(w.edits(85, events, Counter()))
    rows = list(w.replay(video, 85, events, cuts, select))
    assert len(rows) == 4 and all(r["warning"] == "low-motion" for r in rows)
    assert video.reads == len({i for cut in cuts for i in cut["frames"]})


def test_aggregates_balance_and_fail_closed():
    data = windows_check.verify()
    assert data["pooled"]["n"] == 552
    data["comparison"]["poses_minus_even"]["counts"]["neither"] += 1
    with pytest.raises(ValueError, match="paired"):
        windows_check.check(data)
