"""Small, data-free checks of omitted-class fitting, confidence and color features."""

import io

import numpy as np
import pytest
from PIL import Image

from tools.packs import classify


def test_refit_excludes_every_withheld_row_but_keeps_other_families():
    labels = np.array([30, 31, 32, 33, 31, 45, 30, 33])
    x = np.array([[3, 1], [0, 2], [1, 1], [-2, 1], [-1, 3], [0, 1], [4, 1], [1, 0]])
    paths = ["unused"] * len(x)
    z = np.array([[1, 0], [0, 1]])
    model = classify.build(paths, x, labels, color=False)
    actual = model.predict(paths[:2], z, 31)
    options = (30, 32, 33)

    # Independent primal solution using all remaining rows and all 31 outputs.
    keep = labels != 31
    train = x[keep] / np.linalg.norm(x[keep], axis=1, keepdims=True)
    targets = np.eye(31)[labels[keep] - 28]
    a = train - train.mean(0)
    b = targets - targets.mean(0)
    weights = np.linalg.solve(a.T @ a + 0.1 * np.eye(2), a.T @ b)
    scores = (z - train.mean(0)) @ weights + targets.mean(0)
    for pred, row in zip(actual, scores, strict=True):
        assert pred.candidates == options
        np.testing.assert_allclose(pred.scores, row[np.array(options) - 28], atol=1e-12)

    x[~keep] = [[5, 2], [-3, -3]]
    changed = classify.build(paths, x, labels, color=False)
    assert changed.predict(paths[:2], z, [31, 31]) == actual


def test_all_lists_preserve_query_order_and_ignore_patch_means():
    labels = np.arange(28, 59)
    vectors = np.eye(len(labels))
    packed = np.stack((vectors, vectors[::-1]), axis=1)
    paths = ["unread"] * len(labels)
    model = classify.build(paths, packed, labels, color=False)
    expected = {
        k: tuple(j for j in family if j != k)
        for family in (range(30, 34), range(34, 38), range(38, 42), range(53, 56))
        for k in family
    }
    withheld = np.array([53, 30, 55, *reversed(expected)])
    winners = [expected[k][-1] for k in withheld]
    ids = np.array(winners) - 28
    result = model.predict(paths[: len(ids)], vectors[ids], withheld)
    assert [p.guess for p in result] == winners
    for k, prediction in zip(withheld, result, strict=True):
        assert prediction.candidates == expected[k]
        assert prediction.accept
        assert prediction.gap == pytest.approx(1 / 1.1)
    assert model.predict(paths[: len(ids)], packed[ids], iter(withheld)) == result


def test_forced_guess_preserves_lowest_id_on_tie_and_accepts_exact_cutoff():
    tied = classify._rank((30, 31, 33), np.array([0.3, 0.4, 0.4]))
    assert tied.guess == 31 and tied.gap == 0 and not tied.accept
    assert classify.MIN_GAP == 0.35
    assert classify._rank((53, 55), np.array([0.0, classify.MIN_GAP])).accept
    below = np.nextafter(classify.MIN_GAP, 0.0)
    assert not classify._rank((53, 55), np.array([below, 0.0])).accept


def test_color_bins_center_before_full_and_no_joint_renormalization():
    # Central saturated green and a black border, supplied entirely in memory.
    pixels = np.zeros((4, 4, 3), dtype=np.uint8)
    pixels[1:3, 1:3, 1] = 255
    stream = io.BytesIO()
    Image.fromarray(pixels).save(stream, format="PNG")
    stream.seek(0)
    row = classify._features([stream], np.array([[3, 4]]), True)[0]
    expected = np.zeros(192)
    green = (4 * 4 + 3) * 2 + 1
    expected[[green, 96, 96 + green]] = [1, np.sqrt(0.75), 0.5]
    np.testing.assert_allclose(row[:2], [0.6, 0.8])
    np.testing.assert_allclose(row[2:], 0.25 * expected / np.sqrt(2), atol=1e-8)


@pytest.mark.parametrize("bad", [[], [31, 32], [29], [50], [31.0]])
def test_invalid_omissions_fail_closed(bad):
    model = classify.build(["x"] * 4, np.eye(4), [30, 31, 32, 33], color=False)
    with pytest.raises(ValueError, match="omitted"):
        model.predict(["x"], np.ones((1, 4)), bad)


def test_validation_rejects_missing_candidates_or_misaligned_inputs():
    paths = ["x"] * 3
    x = np.eye(3)
    with pytest.raises(ValueError, match="fine ID"):
        classify.build(paths, x, [30, 31, 59], color=False)
    with pytest.raises(ValueError, match="CLS vector"):
        classify.build(paths, x[:2], [30, 31, 32], color=False)
    model = classify.build(paths, x, [30, 31, 32], color=False)
    with pytest.raises(ValueError, match="Missing training"):
        model.predict(paths, x, 30)
    with pytest.raises(ValueError, match="CLS width"):
        model.predict(paths, np.ones((3, 2)), 33)
    with pytest.raises(ValueError, match="finite"):
        model.predict(paths, x * np.nan, 33)
    with pytest.raises(ValueError, match="nonzero"):
        model.predict(paths, x * 0, 33)
