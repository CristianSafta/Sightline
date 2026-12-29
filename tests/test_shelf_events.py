"""Exercise the whole-recording pickers using fake clocks and generated pixels only."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from tools.merl import stream_trigger as st
from tools.shelf_events import picker as pk
from tools.shelf_events.predict import specialist
from tools.shelf_events.video import luma, visit_grid


def test_reversal_recomputes_directional_features():
    rng = np.random.default_rng(32211)
    frames = rng.integers(0, 256, (7, 680, 920, 3), dtype=np.uint8)
    sampled = np.stack([pk.gray_tick(f) for f in frames])
    for order, gray in ((frames, sampled), (frames[::-1], sampled[::-1])):
        direct = st.Descriptor()
        assert np.array_equal(np.stack([direct.push(f) for f in order]), pk.features(gray))
    assert not np.array_equal(pk.features(sampled), pk.features(sampled[::-1])[::-1])


def test_reverse_uses_only_the_last_multiple_of_three():
    votes = [17] * 12
    assert pk.triggers(votes) == ([18], 0)
    assert pk.triggers(votes, reverse=True) == ([21], 0)
    assert pk.triggers([0] * 5) == ([], 0)
    with pytest.raises(ValueError):
        pk.triggers([49])


def test_earliest_valid_return_and_fallback_do_not_steal_next_cue():
    f = [4, 22, 80, 601]
    b = [9, 20, 22, 27, 31, 531, 603]
    rows = pk.bracket(f, b, 606)
    assert [item.backward for item in rows] == [20, 31, None, None]
    assert rows[0].clipped and rows[0].picked == (1, 4, 12, 20, 50)
    assert rows[2].picked == (50, 80, 95, 110, 140)
    assert pk.even(rows[2]).picked == (50, 73, 95, 118, 140)
    assert rows[-1].clipped and rows[-1].picked[-1] == 606
    assert pk.bracket([1], [2], 5)[0].picked == (1, 2, 3, 4, 5)
    assert pk.bracket([1, 10], [10], 50)[0].backward is None
    assert pk.bracket([1], [451], 456)[0].backward == 451
    assert pk.bracket([1], [452], 456)[0].backward is None
    for bad in ([40, 40], [2, 1], [0], [101]):
        with pytest.raises(ValueError):
            pk.bracket(bad, [], 100)


def test_outer_context_and_training_controls():
    item = pk.bracket([120], [203], 380)[0]
    assert item.picked == (90, 120, 161, 203, 233)
    assert pk.padded(item, 380, lead=75, tail=75).picked == (45, 120, 161, 203, 278)
    assert pk.bracket([120], [], 380, fallback=43)[0].picked == (90, 120, 141, 163, 193)


def test_specialist_no_unknown_bridging():
    classes = ["reach", None, "withdraw", "reach", "reach", "inside", "withdraw", "withdraw"]
    (row,) = pk.specialist_packets(classes, 180)
    assert row.cue == 55 and row.picked == (28, 55, 73, 91, 118)
    assert not pk.specialist_packets(["reach", "product", "withdraw"], 110)
    assert not pk.specialist_packets(["reach"] + ["inside"] * 38 + ["withdraw"], 510)


def test_specialist_checks_all_phases_and_flags_tail():
    calls = []

    def reply(p, s, frame, n):
        calls.append(frame)
        j = len(calls) - 1
        votes = [SimpleNamespace(tied=k == 4 and j == 1) for k in range(8)]
        return SimpleNamespace(
            row=j + 39,
            length_warning="long_unlisted_tail",
            all_covered=True,
            possible_rows=(j + 39,),
            label=["reach", "inside", "withdraw"][j],
            variants=votes,
        )

    ref = SimpleNamespace(
        sessions={(1, 1): SimpleNamespace(last_thumbnail=21, first_row=39)}, predict=reply
    )
    offers, info = specialist(ref, (1, 1), 200)
    assert not offers
    assert info == dict(chunks=3, unknown=1, warnings=["long_unlisted_tail"], extra=156)
    assert calls == [13, 25, 37]


def test_gray_preview_and_grid():
    bgr = np.zeros((680, 920, 3), np.uint8)
    bgr[:, :, 1] = 255
    preview = luma(bgr)
    assert preview.shape == (118, 160) and preview.min() == preview.max() == 128
    assert visit_grid(11) == [1, 4, 6, 9, 11]
