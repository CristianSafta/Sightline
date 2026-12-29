"""Box decoding and association can be tested without a detector installation."""

import numpy as np
import pytest

from sightline.contracts import AnalysisError
from sightline.gaze.detector import SpatialTrack, boxes, overlap

HEAD = (0.1, 0.3, 0.3, 0.55)
FAR = (0.75, 0.7, 0.95, 0.99)


def test_decode_rejects_bad_predictions_and_merges_duplicates():
    scores = np.zeros((1, 300, 1))
    raw = np.zeros((1, 300, 4))
    scores[0, :7, 0] = [0.65, 0.9, 0.5, 0.99, 0.75, 0.18, float("nan")]
    raw[0, :7] = [
        [0.2, 0.4, 0.19, 0.21],
        [0.2, 0.4, 0.2, 0.2],
        [0.9, 0.7, 0.3, 0.17],
        [0.5, 0.7, 0.001, 0.2],
        [float("nan"), 0.2, 0.4, 0.3],
        [0.7, 0.2, 0.2, 0.2],
        [0.6, 0.5, 0.3, 0.3],
    ]
    left, right = boxes(scores, raw)
    assert left == pytest.approx((0.1, 0.3, 0.3, 0.5))
    assert right == pytest.approx((0.75, 0.615, 1, 0.785))
    assert overlap(left, left) == pytest.approx(1)
    assert overlap(left, right) == 0
    with pytest.raises(AnalysisError):
        boxes(scores[0], raw)


def test_no_extrapolation_or_switch_on_ties_and_long_gaps():
    subject = SpatialTrack(HEAD, 10)
    assert subject.advance([FAR]) is None
    assert subject.advance([HEAD, FAR]) == HEAD
    assert subject.advance([(0.05, 0.3, 0.25, 0.55), (0.15, 0.3, 0.35, 0.55)]) is None
    assert subject.advance([HEAD]) == HEAD
    for _ in range(9):
        assert subject.advance([]) is None
    assert subject.advance([HEAD]) is None


def test_detections_follow_a_scale_change_but_reject_an_implausible_jump():
    subject = SpatialTrack(HEAD, 12)
    for i in range(1, 10):
        new = (0.1 + 0.02 * i, 0.3 - 0.01 * i, 0.3 + 0.03 * i, 0.55 + 0.01 * i)
        assert subject.advance([FAR, new]) == new
    assert subject.advance([(0.01, 0.01, 0.98, 0.96)]) is None
    assert subject.advance([new]) == new
