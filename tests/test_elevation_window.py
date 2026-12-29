"""Checks for the optional all-open-frame sensitivity calculation."""

from itertools import product
from math import inf, nan

import numpy as np
import pytest

from tools.elevation import window


def test_strict_signs_match_cartesian_product():
    rng = np.random.default_rng(93724)
    for _ in range(500):
        a = rng.integers(-8, 9, size=rng.integers(1, 7))
        b = rng.integers(-8, 9, size=rng.integers(1, 7))
        direct = [y - x for x, y in product(a, b)]
        assert window.bounds(a, b) == (min(direct), max(direct))
        result = window.classify(*window.bounds(a, b))
        expected = (
            "aligned"
            if all(d > 0 for d in direct)
            else "opposed"
            if all(d < 0 for d in direct)
            else "variable"
        )
        assert result == expected


@pytest.mark.parametrize(("low", "high"), [(0, 1), (-1, 0), (0, 0), (-1, 1)])
def test_ties_or_both_directions_never_count_as_stable(low, high):
    assert window.classify(low, high) == "variable"


@pytest.mark.parametrize(("low", "high"), [(1, -1), (nan, 0), (1, inf)])
def test_invalid_bounds_rejected(low, high):
    with pytest.raises(ValueError, match="pitch"):
        window.classify(low, high)


def test_tie_earlier_ten_ms_inclusive():
    stream = np.array([[10.0, 1], [20.0, 2]])
    times = np.array([0.0, 15.0, 15.001, 20.0, 30.0])
    assert window._match(stream, times, 2).ravel().tolist() == [1, 1, 2, 2, 2]
    with pytest.raises(ValueError, match="synchronized"):
        window._match(stream, np.array([30.001]), 2)


def fixtures(folder):
    def write(name, values):
        np.save(folder / f"{name}.npy", values, allow_pickle=False)

    times = np.array([-501, -500, -1, 0, 1, 500, 501], dtype=float) + 1_750_000_000_000
    write("rgb_timestamps", times)
    write("blink_annotations_by_a", [1, 1, 1, 2, 3, 1, 1])
    write("blink_annotations_by_b", [1, 1, 0, 1, 1, 1, 1])
    write("head_bboxes", [[10, 11, 20, 22, 1, i] for i in range(7)])
    faces = np.repeat(np.eye(4)[None, :, :], 7, axis=0)
    write("camera_poses", np.column_stack((times, faces.reshape(7, 16))))
    faces[1, :3, :3] = [[0.8, 0, 0.6], [0, 1, 0], [-0.6, 0, 0.8]]
    faces[-2, :3, :3] = [[0.8, 0, -0.6], [0, 1, 0], [0.6, 0, 0.8]]
    write("head_poses", np.column_stack((times, faces.reshape(7, 16))))
    write("eye_positions", np.column_stack((times, np.tile([1, 0, 1], (7, 1)))))
    write("target_positions", np.column_stack((times, np.tile([2, 0, 0], (7, 1)))))
    return write


def test_only_all_open_in_window_and_head_world_axis(tmp_path):
    fixtures(tmp_path)
    head, target = window.support(tmp_path)
    np.testing.assert_allclose(head, [36.86989765, -36.86989765])
    np.testing.assert_allclose(target, [45, 45])


def test_unsupported_frames_cannot_be_substituted(tmp_path):
    write = fixtures(tmp_path)
    write("blink_annotations_by_b", [1, 0, 2, 1, 1, 0, 1])
    with pytest.raises(ValueError, match="No open frame"):
        window.support(tmp_path)


def test_bad_annotator_value_is_rejected_before_merging(tmp_path):
    write = fixtures(tmp_path)
    write("blink_annotations_by_b", [1, 1, 1, 4, 1, 1, 1])
    with pytest.raises(ValueError, match="blink labels"):
        window.support(tmp_path)


def test_no_object_arrays(tmp_path):
    arr = tmp_path / "invalid.npy"
    np.save(arr, np.array([None], dtype=object))
    with pytest.raises(ValueError):
        window._read(arr)


def test_incomplete_panel_stops(tmp_path):
    with pytest.raises(ValueError, match="panel"):
        window.recalculate(tmp_path)
