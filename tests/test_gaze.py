"""Offline integration of sampling, spatial classification and resource handling."""

from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

import av
import cv2
import httpx
import numpy as np
import pytest

from scripts.setup_gaze import self_test
from sightline import gaze
from sightline.contracts import AnalysisError, Clip, Layout
from sightline.gaze import provider, weights
from sightline.gaze.estimate import MIN_SCORE, Peak, classify, peak_from
from sightline.gaze.tracking import HeadTrack

LAYOUT = Layout(
    head=(0.10, 0.25, 0.30, 0.65),
    corners=((0.40, 0), (1, 0), (1, 1), (0.40, 1)),
)


def image(offset: int = 0, hidden: bool = False) -> np.ndarray:
    pixels = np.full((160, 320), 80, np.uint8)
    if not hidden:
        patch = np.random.default_rng(14).integers(0, 256, size=(64, 64), dtype=np.uint8)
        pixels[40:104, 32 + offset : 96 + offset] = patch
    return pixels


def save_video(path: Path, frames: Iterator[np.ndarray]) -> None:
    with av.open(str(path), "w") as output:
        stream = output.add_stream("libx264", rate=12)
        stream.codec_context.width, stream.codec_context.height = 320, 160
        stream.codec_context.pix_fmt = "yuv420p"
        for gray in frames:
            frame = av.VideoFrame.from_ndarray(gray, format="gray")
            output.mux(stream.encode(frame))
        output.mux(stream.encode())


def test_last_partial_window_uses_nearest_frame_for_both_paths(tmp_path):
    from sightline.frames import decoded

    path = tmp_path / "short.mp4"
    save_video(path, (np.full((160, 320), i * 15, np.uint8) for i in range(14)))
    clip = Clip(path, 1167, LAYOUT)
    assert clip.times_ms()[-1] == 1083
    local = list(provider._samples(clip))[-1][0]
    at, actual, payload = list(decoded(clip))[-1]
    jpeg = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    assert at == actual == 1083
    assert abs(float(jpeg.mean()) - float(local.mean())) < 3
    assert abs(float(local.mean()) - 13 * 15) < 4


def test_heatmap_xy_order_and_cell_center():
    heat = np.zeros((4, 8))
    heat[3, 1] = 0.6
    peak = peak_from(heat, 0.8)
    assert peak.point == (1.5 / 8, 3.5 / 4)
    assert peak.score == pytest.approx(0.48)


@pytest.mark.parametrize(
    ("peak", "zone"),
    [
        (Peak((0.75, 0.2), 0.8, 1), "A2"),
        (Peak((0.88, 0.8), 0.8, 1), "B3"),
        (Peak((0.12, 0.1), 0.8, 1), "off"),
        (Peak((0.62, 0.8), 1, 0.25), "unknown"),
        (Peak((0.62, 0.8), MIN_SCORE * 0.5, 1), "unknown"),
        (Peak((0.2, 0.5), 1, 1), "unknown"),
    ],
)
def test_unknown_is_distinct_from_visible_off_bay(peak, zone):
    assert classify(peak, LAYOUT.head, LAYOUT)[0] == zone


def test_tracker_follows_motion_and_rejects_a_blank_occlusion():
    tracker = HeadTrack(image(), LAYOUT.head, 12)
    for distance in range(2, 64, 2):
        box = tracker.advance(image(distance))
        assert box is not None
        assert box[0] == pytest.approx(0.1 + distance / 320, abs=0.008)
        assert box[1] == pytest.approx(0.25, abs=0.008)
    assert tracker.advance(image(hidden=True)) is None
    assert tracker.advance(image(66)) is not None
    for _ in range(18):
        assert tracker.advance(image(hidden=True)) is None
    assert tracker.advance(image(66)) is None  # Long loss ends the track.


def test_tracker_rejects_a_stationary_untextured_box():
    frame = image(hidden=True)
    tracker = HeadTrack(frame, LAYOUT.head, 12)
    assert tracker.advance(frame) is None


def test_rotation_does_not_push_the_track_onto_the_background():
    # Textured ellipse on a second, static texture. The true center is known on
    # every frame, so this checks accumulated drift in addition to continuity.
    width, height = 540, 320
    size = np.array([width, height])
    center = np.array([156.0, 110.0])
    radius = np.array([43, 50])
    box = (*((center - radius) / size), *((center + radius) / size))
    rng = np.random.default_rng(1080)
    background = cv2.GaussianBlur(rng.integers(0, 256, (height, width), np.uint8), (3, 3), 0.75)
    patch = cv2.GaussianBlur(rng.integers(0, 256, (height, width), np.uint8), (5, 5), 1.1)
    region = cv2.ellipse(np.zeros_like(background), (156, 110), (43, 50), 0, 0, 360, 255, -1)
    tracker = HeadTrack(np.where(region > 0, patch, background), box, 12)
    for frame in range(1, 97):
        t = frame * 1.75 / 12
        delta = np.array([75 * np.sin(t * 0.71), 20 * np.sin(t * 1.34)])
        transform = cv2.getRotationMatrix2D((156, 110), 30 * np.sin(t * 1.3), 1 + 0.1 * np.sin(2.1 * t))
        transform[:, 2] += delta
        transformed = cv2.warpAffine(patch, transform, (width, height))
        inside = cv2.warpAffine(region, transform, (width, height)) > 0
        result = tracker.advance(np.where(inside, transformed, background))
        assert result is not None
        predicted = (np.array(result[:2]) + result[2:]) * size / 2
        assert np.linalg.norm(predicted - (center + delta)) < 8


class StubModel:
    device = "CPU"
    backend = "stub"

    def predict(self, rgb, head):
        assert rgb.shape == (160, 320, 3)
        assert head[0] < 0.4
        heat = np.zeros((64, 64))
        heat[8, 45] = 0.8
        return heat, 0.9


def test_decode_track_abstain_resume_and_short_final_window(tmp_path, monkeypatch):
    path = tmp_path / "example.mp4"
    save_video(path, (image(i * 2, hidden=8 <= i <= 11) for i in range(20)))
    clip = Clip(path, 1667, LAYOUT)
    monkeypatch.setattr(provider, "_load", StubModel)
    updates = []
    result = gaze.analyze(clip, updates.append)
    assert updates == sorted(updates)
    assert updates[0] == 1 and updates[-1] == 100
    assert result.check(clip) is result
    assert [o.zone for o in result.observations] == ["A2", "unknown", "A2", "A2"]
    assert result.observations[0].head[0] == pytest.approx(0.1 + 6 / 320, abs=0.005)
    assert result.observations[1].point is result.observations[1].head is None
    assert result.observations[-1].end_ms == 1667
    assert result.metadata["inferred_frames"] == 3


def test_cancellation_releases_video(tmp_path, monkeypatch):
    path = tmp_path / "example.mp4"
    save_video(path, (image(i) for i in range(12)))
    monkeypatch.setattr(provider, "_load", StubModel)

    def cancel(progress):
        if progress > 10:
            raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        gaze.analyze(Clip(path, 1000, LAYOUT), cancel)
    path.unlink()


def test_detector_uses_only_first_head_and_never_fills_missing_frame(tmp_path, monkeypatch):
    from sightline.gaze import detector

    class Locator:
        index = 0

        def predict(self, rgb):
            self.index += 1
            return [] if self.index == 3 else [LAYOUT.head]

    model = Locator()
    monkeypatch.setattr(detector, "get_detector", lambda: model)
    monkeypatch.setattr(provider, "_load", StubModel)
    path = tmp_path / "detect.mp4"
    save_video(path, (image(i) for i in range(12)))
    result = gaze.analyze_detection(Clip(path, 1000, LAYOUT), lambda _: None)
    assert model.index == 9
    assert result.metadata["tracking"] == "detector"
    assert result.metadata["tracked_samples"] == 1
    assert result.observations[0].zone == "unknown" and result.observations[0].head is None
    assert result.observations[1].zone == "A2" and result.observations[1].head == LAYOUT.head


def test_missing_weights_give_actionable_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGHTLINE_DEVICE", "cpu")
    monkeypatch.setenv("SIGHTLINE_MODEL_DIR", str(tmp_path))
    assert not gaze.available()
    with pytest.raises(AnalysisError, match="setup_gaze"):
        gaze.analyze(Clip(tmp_path / "missing.mp4", 1000, LAYOUT), lambda _: None)


def test_bad_device_never_falls_back_to_cpu(monkeypatch):
    monkeypatch.setenv("SIGHTLINE_DEVICE", "mystery-gpu")
    info = gaze.status()
    assert not info["available"]
    assert info["device"] == "invalid"
    with pytest.raises(AnalysisError, match="SIGHTLINE_DEVICE"):
        provider._load()


def test_gpu_setup_explains_missing_runtime(tmp_path, monkeypatch):
    from sightline.gaze import intel

    monkeypatch.setenv("SIGHTLINE_DEVICE", "intel-gpu")
    monkeypatch.setenv("SIGHTLINE_MODEL_DIR", str(tmp_path))
    info = gaze.status()
    assert info == {"available": False, "device": "intel-gpu", "error": intel.SETUP}
    with pytest.raises(AnalysisError, match="--intel-gpu"):
        provider._load()


@pytest.mark.parametrize("shape, score", [((32, 32), 0.5), ((64, 64), float("nan")), ((64, 64), 1.1)])
def test_installation_check_rejects_bad_shapes_and_ranges(shape, score):
    class BrokenBackend:
        def predict(self, rgb, head):
            assert rgb.shape == (96, 160, 3) and rgb.dtype == np.uint8
            return np.zeros(shape), score

    with pytest.raises(AnalysisError, match="invalid output"):
        self_test(BrokenBackend())


def test_installation_check_detects_flat_or_shifted_maps():
    class ShiftedBackend:
        def predict(self, rgb, head):
            heat = np.full((64, 64), 0.020318)
            heat[45, 35] = 0.155871
            return heat, 0.535658

    with pytest.raises(AnalysisError, match="differs from the reference"):
        self_test(ShiftedBackend())


def test_intel_graph_requires_a_complete_matching_manifest(tmp_path):
    import json

    from sightline.gaze import intel

    assert not intel._verified(tmp_path)
    graph = tmp_path / f"{intel.GRAPH}.xml"
    weights_file = tmp_path / f"{intel.GRAPH}.bin"
    manifest = tmp_path / f"{intel.GRAPH}.json"
    graph.write_text("<graph/>", encoding="utf-8")
    weights_file.write_bytes(b"data")
    assert not intel._verified(tmp_path)
    manifest.write_text(json.dumps(intel._fingerprint(tmp_path)), encoding="utf-8")
    assert intel._verified(tmp_path)
    weights_file.unlink()
    assert not intel._verified(tmp_path)


def test_invalid_download_cannot_replace_an_existing_file(tmp_path, monkeypatch):
    good = b"correct"
    resource = weights.Resource("https://example.com/test.pt", len(good), sha256(good).hexdigest())
    path = tmp_path / resource.name
    path.write_bytes(b"old")
    for bad in (b"corrupt", b"much too big", b"x"):
        monkeypatch.setattr(httpx, "stream", lambda *a, data=bad, **kw: mock_download(data))
        with pytest.raises(ValueError, match="Unexpected|Verification"):
            resource.fetch(path)
        assert path.read_bytes() == b"old"
        assert list(tmp_path.iterdir()) == [path]
    monkeypatch.setattr(httpx, "stream", lambda *a, **kw: mock_download(good))
    resource.fetch(path)
    assert path.read_bytes() == good
    assert resource.verified(path)


def mock_download(data):
    from contextlib import nullcontext

    response = httpx.Response(200, content=data, request=httpx.Request("GET", "https://example.com"))
    return nullcontext(response)
