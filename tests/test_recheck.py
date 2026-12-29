"""No source photos or inference runtime needed to verify the headline intervals."""

import json

import numpy as np
import pytest

from scripts.recheck import DOCS, paired, share_errors, verify, verify_camera


def test_all_archived_paired_scores_reproduce():
    result, errors = verify()
    assert len(result) == 15
    assert result["full all"]["answered"] == 395
    assert result["detector on"]["astra_correct"] == 196
    assert result["flow off"]["valid_draws"] == 9986
    assert np.allclose(errors, [0.078765, 0.118209, 0.106335, 0.108892], atol=1e-6)


def test_no_shared_cases_and_invalid_units():
    blank = [[1, 0, 1, 0, 0, 0], [2, 2, 0, 0, 0, 0]]
    assert paired(blank, "off")["difference_ci"] is None
    assert paired(blank, "all")["difference_ci"] == [-1.0, 1.0]
    with pytest.raises(ValueError):
        paired([[0, 1, 1, 0, 0, 0]], "on")
    with pytest.raises(ValueError):
        paired([[1.0, 1, 1, 0, 0, 0]], "on")
    with pytest.raises(ValueError):
        share_errors([[0, 0, 0, 0, 0]])
    with pytest.raises(ValueError):
        share_errors([[1, 3, 0, 0, 1]])


def test_sessions_have_equal_weight_even_when_sample_counts_differ():
    actual = share_errors([[1, 2, 2, 2, 2], [20, 0, 0, 0, 0]])
    assert np.allclose(actual, 1 / 6)


def test_camera_check_is_independent_of_model_runtime_and_raw_inputs(tmp_path):
    actual = verify_camera()
    assert actual["selected"] == 78
    assert actual["interval"] == [-0.0375, 0.3]
    original = json.loads((DOCS / "camera-results.json").read_bytes())
    original["cameras"][0]["astra"]["matrix"]["off"]["B1"] += 1
    (tmp_path / "camera-results.json").write_text(json.dumps(original))
    with pytest.raises(ValueError, match="camera counts"):
        verify_camera(tmp_path)
