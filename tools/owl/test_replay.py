"""Geometry, score boundaries and negative controls, without any optional reader packages."""

import math

import numpy as np
import pytest

from tools.owl.method import CUTOFF, center, crop, decision, fingerprint_sha
from tools.owl.replay import ALGORITHM, block, scored, summary
from tools.owl.weights import check
from tools.soup.score import grade, stored_mask


def winner(logit=3.0, x=0.5, y=0.375):
    return {"patch": 22, "logit": logit, "box": [x, y, 0.2, 0.25]}


def example(kind, logit=3.0, x=0.5, y=0.375, ns=1):
    raw = winner(logit, x, y)
    measurement = dict(key="a", query="b", ns=ns, image=raw, text=raw)
    mask = np.zeros((480, 640), np.uint8)
    mask[240, 320] = 1
    location = [320, 240] if kind == "target" else None
    truth = dict(
        scene="scene",
        frame=42,
        key="a",
        query="b",
        kind=kind,
        reference=None if kind == "distractor" else {"mask": stored_mask(mask)},
        answers={"astra": dict(point=location, grade=grade(location, kind, mask))},
    )
    return measurement, truth


def test_reader_frozen_and_wrong_reference_rejected():
    assert fingerprint_sha() == ALGORITHM
    with pytest.raises(ValueError, match="Wrong first frame"):
        crop(b"irrelevant bytes")


def test_wrong_bytes_even_when_length_matches(tmp_path):
    path = tmp_path / "config.json"
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="byte count"):
        check(path, path.name)
    path.write_bytes(b"x" * 414)
    with pytest.raises(ValueError, match="digest"):
        check(path, path.name)


def test_square_padding_boundary_no_clipping():
    assert center(winner()["box"]) == [320, 240]
    assert center(winner(x=0, y=0)["box"]) == [0, 0]
    assert center(winner(x=639.9 / 640, y=479.9 / 640)["box"]) == [639, 479]
    assert center(winner(y=0.75)["box"]) is None
    assert center(winner(x=1.0)["box"]) is None
    for mode in CUTOFF:
        assert decision(mode, winner(logit=1000, y=0.85))["point"] is None


def test_occluded_center_does_not_move_to_visible_edge():
    observation, truth = example("target")
    mask = np.zeros((480, 640), np.uint8)
    mask[220:260, 300:340] = 1
    mask[220:260, 316:325] = 0  # A hand covers the middle of this synthetic product.
    truth["reference"]["mask"] = stored_mask(mask)
    for mode in CUTOFF:
        answer = scored(observation, truth)["answers"][mode]
        assert answer["point"] == [320, 240] and answer["grade"] == "off"


def test_use_absolute_sigmoid_before_rounding():
    assert decision("text", winner(logit=0))["point"] == [320, 240]
    assert decision("image", winner(logit=0))["point"] is None
    assert decision("image", winner(logit=0))["score"] == 0.5
    for mode, threshold in CUTOFF.items():
        boundary = math.log(threshold / (1 - threshold))
        low = decision(mode, winner(logit=boundary - 1e-11))
        high = decision(mode, winner(logit=boundary + 1e-11))
        assert low["score"] == high["score"] == threshold
        assert low["point"] is None and high["point"] == [320, 240]
        assert decision(mode, winner(logit=-1e6))["score"] == 0.0


@pytest.mark.parametrize(
    "invalid",
    [
        {"patch": True},
        {"patch": 3600},
        {"logit": math.nan},
        {"logit": math.inf},
        {"logit": True},
        {"box": [0.2, 0.2, 0.0, 0.1]},
        {"box": [0.1, -0.1, 0.2, 0.2]},
        {"box": [0.1, 0.5]},
        {"extra": "label"},
    ],
)
def test_invalid_evidence(invalid):
    with pytest.raises(ValueError):
        decision("image", winner() | invalid)


def test_visible_wrong_absent_and_excluded_are_distinct():
    rows = [
        scored(*example("target", ns=10)),
        scored(*example("target", x=0.49, ns=8)),
        scored(*example("target", logit=-5, ns=2)),
        scored(*example("excluded", ns=1)),
        scored(*example("distractor", ns=18)),
        scored(*example("distractor", logit=0, ns=4)),
    ]
    s = summary(rows)
    assert s["count"] == {"target": 3, "excluded": 1, "distractor": 2}
    assert s["runtime_ns"] == {"median": 6, "p95": 18}
    assert s["metrics"]["text"] == dict(
        hit=1,
        wrong=1,
        miss=1,
        false=2,
        absent=0,
        excluded_on=1,
        excluded_off=0,
        excluded_withheld=0,
        invalid=0,
    )
    assert s["metrics"]["image"]["false"] == 1
    assert s["pairs"]["target"]["image"] == dict(both=1, astra_only=2, local_only=0, neither=0)
    assert s["pairs"]["distractor"]["image"]["both"] == 1


def test_ties_cannot_beat_negative_and_padding_is_never_a_report():
    rows = [
        scored(*example("target", logit=3)),
        scored(*example("target", logit=4)),
        scored(*example("target", logit=5, y=0.9)),
        scored(*example("target", logit=6, x=0.49)),
        scored(*example("distractor", logit=3)),
        scored(*example("distractor", logit=9, y=0.85)),
        scored(*example("excluded", logit=20)),
    ]
    diagnostics = summary(rows)["diagnostics"]
    for mode in CUTOFF:
        assert diagnostics[mode] == dict(
            center_hit=2, center_wrong=1, center_outside=1, center_false=1, zero_false_ceiling=1
        )
        assert summary(rows[:4])["diagnostics"][mode]["zero_false_ceiling"] is None


def test_reject_incomplete_or_wrong_queue():
    measurement, truth = example("target")
    with pytest.raises(ValueError, match="Wrong pairing"):
        scored(measurement | {"key": "swapped"}, truth)
    with pytest.raises(ValueError, match="Wrong pairing"):
        scored(measurement | {"query": "altered"}, truth)
    with pytest.raises(ValueError, match="Wrong number"):
        block("held", [measurement], [truth, truth])
    with pytest.raises(ValueError, match="elapsed"):
        scored(measurement | {"ns": 0}, truth)
