"""Offline tests of the independent product-location sensitivity checks."""

import base64
import math
import zlib
from pathlib import Path

import numpy as np
import pytest

from tools.soup import robustness as audit


def test_edges_diagonals_and_shift_window():
    mask = np.ones((11, 13), dtype=bool)
    mask[7, 9] = False
    assert audit.margin_squared(mask, 6, 5) == 3**2 + 2**2
    assert audit.margin_squared(mask, 9, 7) == 0
    assert audit.margin_squared(mask, 12, 10) == 1
    assert audit.shift_hits(mask, 6, 5) == 120
    assert audit.shift_hits(mask, 0, 0) == 36
    assert audit.shift_hits(mask, 9, 7, radius=0) == 0


def test_overlap_is_inclusive_and_greedy_without_chaining():
    # B overlaps both A and C at exactly 90%. C cannot join A via B.
    b = np.ones((2, 5), dtype=bool)
    a, c = b.copy(), b.copy()
    a[0, 0] = c[1, 4] = False
    assert audit.overlap_groups([a, b, c]) == ([(0, 1), (1, 2)], [[0, 1], [2]])
    assert audit.overlap_groups([b, a, c]) == ([(0, 1), (0, 2)], [[0, 1, 2]])
    with pytest.raises(ValueError, match="nonempty"):
        audit.overlap_groups([~b])


@pytest.mark.parametrize(
    "text",
    [
        '{"x":0,"y":true}',
        '{"x":0,"y":480}',
        '{"x":null,"y":1}',
        '{"x":1,"x":2,"y":3}',
        '[["x",1],["y",2]]',
    ],
)
def test_reject_invalid_raw_coordinates(text):
    with pytest.raises(ValueError):
        audit.read_point(text)


def test_rows_are_scored_from_raw_answers_and_visibility():
    # One set bit at the right edge of the first byte verifies bit order and x/y convention.
    packed = b"\x01" + bytes(640 * 480 // 8 - 1)
    encoded = base64.b64encode(zlib.compress(packed)).decode()
    with pytest.raises(ValueError, match="packed"):
        audit.decode_mask(base64.b64encode(zlib.compress(packed[:-1])).decode())
    ref = dict(in_image=True, visible=True, mask=encoded)
    answer = '{"y":0,"x":7}'
    missing = '{"x":null,"y":null}'
    rows = [
        dict(scene="s", frame=0, reference=ref, raw=answer),
        dict(scene="s", frame=1, reference=ref, raw=missing),
        dict(scene="s", frame=2, reference={**ref, "visible": False}, raw=answer),
        dict(scene="s", frame=3, reference={**ref, "in_image": False}, raw=answer),
        dict(scene="t", frame=0, reference=None, raw=answer),
    ]
    result = audit.audit(rows[::-1])
    assert result["hits"] == result["representative_hits"] == 1
    assert result["visible"] == result["excluded"] == result["best_fixed_pixel_hits"] == 2
    assert result["hits_at_every_offset"] == result["withheld_on_distractors"] == 0
    assert result["distractors"] == result["hits_across_offsets"] == 1


def test_frozen_public_results_and_digest_check():
    result = audit.verify()
    assert result["hits"] == result["visible"] == result["hits_at_every_offset"] == 47
    assert result["withheld_on_distractors"] == result["distractors"] == 48
    assert result["excluded"] == 1
    assert result["offsets_per_view"] == 121
    assert result["hits_across_offsets"] == 47 * 121
    assert result["minimum_squared_px"] == 49
    assert result["minimum_px"] == 7
    assert result["median_px"] == math.sqrt(500)
    assert result["best_fixed_pixel_hits"] == 12
    assert result["pairs_iou_at_least_0_90"] == 15
    assert result["views_in_pairs"] == 18
    assert result["cross_recording_pairs"] == 0
    assert result["representatives"] == result["representative_hits"] == 36
    assert sorted(map(len, result["repeated_groups"])) == [2, 2, 2, 3, 3, 3, 3]
    scenes = result["by_recording"].values()
    assert [s["representatives"] for s in scenes if s["visible"]] == [11, 9, 9, 7]
    assert [s["withheld"] for s in scenes if s["distractors"]] == [8] * 6
    with pytest.raises(ValueError, match="report changed"):
        audit.verify(Path(__file__))
