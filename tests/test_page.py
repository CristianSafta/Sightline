"""Verify PaGE contracts offline without requiring the optional weights or a GPU."""

from types import SimpleNamespace

import numpy as np
import pytest

from sightline.contracts import AnalysisError
from sightline.encounters import local
from sightline.encounters.models import Sample, sample_times
from sightline.gaze import page, page_intel


def test_page_uses_one_local_model_and_never_fills_action_fields(monkeypatch):
    model = SimpleNamespace(device="CPU", backend="Test")
    monkeypatch.setattr(local.detector, "get_detector", lambda: object())
    monkeypatch.setattr(page, "load", lambda: model)
    monkeypatch.setattr(local.provider, "_load", lambda: pytest.fail("Gaze-LLE was loaded"))

    def samples(path, times, detector, actual, camera):
        assert actual is model
        for t in times:
            yield Sample(ms=t, state="away")

    monkeypatch.setattr(local, "_samples", samples)
    times = sample_times(2000, every_frame=True)
    reading = local.analyze(None, times, lambda *_: None, local_model="page")
    reading.checked(2000, "local", every_frame=True)
    assert reading.model == "PaGE" and reading.version == page.VERSION
    assert reading.frames == 24 and reading.requests == 0 and reading.events is None


def test_processor_keeps_head_and_scene_coordinates_distinct():
    rgb = np.zeros((100, 200, 3), dtype=np.uint8)
    rgb[25:75, 100:150] = (255, 0, 0)
    scene, head, box = page_intel._inputs(rgb, (0.5, 0.25, 0.75, 0.75))
    assert scene.shape == (1, 3, 512, 512) and head.shape == (1, 3, 256, 256)
    assert head[0, 0].min() > 2 and scene[0, 0, 0, 0] < 0
    np.testing.assert_array_equal(box, [[8, 16, 24, 24]])
    for invalid in [(0, 0, 0, 0), (0, 0, 0.0001, 1), (-1, 0, 1, 1), (0, 0, np.inf, 1)]:
        with pytest.raises(AnalysisError):
            page.images(rgb, invalid)


def test_modified_model_source_never_runs(tmp_path):
    (tmp_path / "reference.py").write_text("raise AssertionError('unverified code executed')")
    with pytest.raises(AnalysisError, match="verification"):
        page._implementation(tmp_path)


def test_gpu_manifest_requires_matching_files(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGHTLINE_DEVICE", "intel-gpu")
    (tmp_path / f"{page_intel.GRAPH}.json").write_text("{}")
    assert not page_intel.enabled(tmp_path)
