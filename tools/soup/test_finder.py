"""Small deterministic tests. No weights, footage or downloads are required."""

import cv2
import numpy as np
import pytest

from tools.soup.finder import ColorFinder, DinoFinder, _overlap

BOX = {"left": 2, "top": 3, "w": 12, "h": 10}


def red(hue=0):
    hsv = np.zeros((40, 60, 3), dtype=np.uint8)
    hsv[3:13, 2:14] = [hue, 230, 160]
    return cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)


@pytest.mark.parametrize("hue,match", [(0, 179), (179, 0), (30, 32)])
def test_wraparound_and_independence(hue, match):
    model = ColorFinder(red(hue), BOX)
    query = np.roll(red(match), (12, 25), axis=(0, 1))
    observed = model.predict(query)
    assert observed.point is not None and observed.score == pytest.approx(1.0)
    x, y = observed.point
    assert 27 <= x < 39 and 15 <= y < 25
    assert model.predict(np.zeros_like(query)).point is None
    assert model.predict(red((hue + 90) % 180)).point is None
    assert model.predict(query) == observed


def test_area_gate_and_scale():
    reference = red()
    model = ColorFinder(reference, BOX)
    query = np.zeros_like(reference)
    query[22:26, 32:37] = reference[5, 5]
    assert model.predict(query).point is None
    query[22:26, 32:38] = reference[5, 5]
    assert model.predict(query).point is not None
    assert model.predict(
        cv2.resize(query, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    ).score == pytest.approx(0.20)


def test_largest_and_edge_distance():
    query = red()
    query[14:, 48:] = query[5, 5]
    got = ColorFinder(red(), BOX).predict(query)
    assert got.point is not None
    x, y = got.point
    assert 52 <= x < 56 and 18 <= y < 36


def test_reject_greys_and_bad_arrays():
    with pytest.raises(ValueError, match="saturated"):
        ColorFinder(np.full_like(red(), 128), BOX)
    for bad in (None, red()[..., 0], red().astype(float), red()[:7]):
        with pytest.raises(ValueError, match="RGB"):
            ColorFinder(red(), BOX).predict(bad)


@pytest.mark.parametrize(
    "bad", [{}, None, dict(BOX, w=-2), dict(BOX, h=0), dict(BOX, left=True), dict(BOX, top=31)]
)
def test_reject_invalid_reference_before_weights(bad):
    for finder in ColorFinder, DinoFinder:
        with pytest.raises(ValueError):
            finder(red(), bad)


def test_reference_overlap_includes_partial_cells():
    np.testing.assert_allclose(_overlap(4, 80, 15, 42), [5, 20, 2, 0])
    np.testing.assert_allclose(_overlap(3, 3, 2, 3), [0, 0, 1])


def test_local_argmax_with_abstention_and_clipped_neighbourhood():
    scores = np.full((DinoFinder.rows, DinoFinder.cols), -1.0, np.float32)
    model = DinoFinder.__new__(DinoFinder)
    model._scores = lambda _: scores
    assert model.predict(red()).point is None
    scores[0, 0] = 0.399
    assert model.predict(red()).point is None
    scores[0, 0] = 0.4
    assert model.predict(red()).point == (0, 0)
    scores[0, 0] = 0.8
    scores[0, 1] = 0.8
    scores[-1, -1] = 0.79
    result = model.predict(np.zeros((480, 640, 3), dtype=np.uint8))
    assert result.point == (20, 10)
    assert result.score == pytest.approx(0.8)
    scores[-1, -1] = 0.95
    x, y = model.predict(red()).point
    assert 58 <= x < 60 and 38 <= y < 40
