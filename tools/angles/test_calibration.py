"""Use synthetic frames. Calibration should never request a second decoded frame."""

from contextlib import nullcontext
from fractions import Fraction
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from tools.angles import calibration, source


@pytest.mark.parametrize("member", source.MEMBERS, ids=lambda m: f"{m.pair}-k{m.camera}")
def test_mask_geometry_and_privacy(member):
    frame = np.full((1080, 1920, 3), (11, 157, 253), np.uint8)
    preview, report = calibration._preview(frame, member.pair, member.camera)
    polygons = np.int32(report["nominal_rows_xy"])
    assert polygons.shape == (3, 4, 2)
    assert np.all(polygons >= 0) and np.all(polygons < [1920, 1080])
    assert np.all(np.diff(polygons[:, :, 1].mean(axis=1)) > 0)
    nominal = np.zeros(frame.shape[:2], np.uint8)
    expected = np.zeros_like(nominal)
    for row, polygon in enumerate(polygons, 1):
        assert cv2.isContourConvex(polygon)
        patch = cv2.fillPoly(np.zeros_like(nominal), [polygon], 1)
        nominal += patch
        if member.camera == 1 and row == 3:
            patch[:, :1350] = 0
        if member.camera == 2 and row in {2, 3}:
            patch[:, 470 if row == 2 else 510 :] = 0
        assert patch.sum() == report["preview_pixels"][row - 1] > 0
        expected += patch
    assert nominal.max() == 1
    assert nominal.sum() == sum(report["nominal_pixels"])
    assert expected.sum() < nominal.sum()
    x, y, w, h = report["preview_crop_xywh"]
    assert preview.shape == (h, w, 3)
    np.testing.assert_array_equal(preview, (frame * expected[:, :, None])[y : y + h, x : x + w])


def test_one_frame_after_verification(monkeypatch):
    member = source.MEMBERS[0]
    calls = []
    first = SimpleNamespace(pts=0, rotation=0, width=1920, height=1080, to_ndarray=lambda format: format)

    def decode(stream):
        calls.append("first")
        yield first
        pytest.fail("Requested another decoded frame")

    stream = SimpleNamespace(average_rate=Fraction(30), time_base=Fraction(1, 15360), frames=10)
    container = SimpleNamespace(streams=SimpleNamespace(video=[stream]), decode=decode)
    monkeypatch.setattr(source, "verify", lambda *_: calls.append("verify"))
    monkeypatch.setattr(calibration.av, "open", lambda _: nullcontext(container))
    image, info = calibration._opening(member)
    assert image == "bgr24" and info["frame"] == info["pts"] == 0
    assert calls == ["verify", "first"]
    first.rotation = 90
    with pytest.raises(ValueError, match="Unexpected"):
        calibration._opening(member)
