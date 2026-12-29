"""Derived diagnostics must retain missing views and cannot certify the mounting plane."""

import json

import numpy as np
import pytest

from scripts import scale_check as scale


def test_frozen_measurements_include_failures_and_both_axes():
    report = scale.verify()
    for group, total, read in (("earlier", 12, 9), ("new", 3, 3)):
        study = report[group]
        assert (study["cases"], study["measured"]) == (total, read)
        for name, result in study["axes"].items():
            expected = read * sum(factor != 1 for factor in scale.VARIANTS[name])
            assert result == dict(
                changed=expected, closer=expected, unchanged=2 * read - expected, flagged=0, ties=0
            )


def test_controls_include_cancellation_and_missed_mounting_error():
    controls = scale.verify()["controls"]
    small = controls["small"]
    for field in ("widthError", "heightError"):
        assert small["original"][field] < -4.5
        assert abs(small["larger"][field]) < 0.7
        assert abs(small["actualPrint"][field]) < 0.5
    mixed = controls["one-small"]["original"]
    assert max(abs(mixed[k]) for k in ("widthError", "heightError")) < 1 < 10 < mixed["worst"]
    assert controls["raised"]["original"]["worst"] < 1.5


def test_ideal_side_length_is_independent_of_angle_and_projective_view():
    theta = 0.53
    rot = np.array([[np.cos(theta), np.sin(theta)], [-np.sin(theta), np.cos(theta)]])
    rectangles = scale.BOARD[:, None, :] + (scale.UNIT[None, :, :2] - 0.5) @ rot * 126
    hom = np.concatenate((rectangles, np.ones((4, 4, 1))), axis=-1)
    projected = hom @ np.array([[0.00041, 0.00004, 0.0001], [-0.00003, 0.0007, -0.00004], [0.2, 0.1, 1]])
    view = projected[:, :, :2] / projected[:, :, 2:]
    points = scale.rectify(view)
    for pair in scale.VARIANTS.values():
        axes = scale.quantities(points * pair)[1]
        np.testing.assert_allclose(axes, np.tile(pair, (4, 1)) * 126, atol=0.001, rtol=0)


def test_rotated_damaged_and_missing_observations_cannot_be_silently_substituted():
    record = json.loads((scale.ROOT / "docs/card-scale.json").read_bytes())["records"][0]
    scale.check_one(record)
    record["edges"][0]["mm"][0] += 0.1
    with pytest.raises(ValueError, match="disagrees"):
        scale.check_one(record)
    with pytest.raises(ValueError, match="vertices"):
        scale.rectify(record["quads"][:3])
    with pytest.raises(ValueError, match="Degenerate"):
        scale.rectify(np.zeros((4, 4, 2)))
