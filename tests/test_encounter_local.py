"""Exercise the local lane offline, including decoding and real optical flow."""

from types import SimpleNamespace

import av
import cv2
import numpy as np
import pytest

from sightline.contracts import AnalysisError
from sightline.encounters import local
from sightline.encounters.models import sample_times
from sightline.encounters.motion import CameraCheck
from sightline.sampling import Step

HEAD = (0.10, 0.20, 0.30, 0.60)
OTHER = (0.58, 0.20, 0.78, 0.60)


def image(index=0):
    rgb = np.random.default_rng(9).integers(0, 256, (180, 320, 3), dtype=np.uint8)
    rgb[0, 0, 0] = index
    return rgb


def answer(x=52, y=23, strength=0.7, inside=0.9):
    heat = np.zeros((64, 64))
    heat[y, x] = strength
    return heat, inside


def install(monkeypatch, detect=lambda rgb: [HEAD], gaze=lambda rgb, head: answer()):
    detector = SimpleNamespace(predict=detect)
    model = SimpleNamespace(device="CPU", backend="Test", predict=gaze)
    monkeypatch.setattr(local.detector, "get_detector", lambda: detector)
    monkeypatch.setattr(local.provider, "_load", lambda: model)


def frames(path, times):
    for i, ms in enumerate(times):
        rgb = image(i)
        if i == 7:
            rgb[36:108, 32:96] = 128
        yield Step(av.VideoFrame.from_ndarray(rgb, format="rgb24"), 12, ms, [ms])


@pytest.mark.parametrize("every_frame", [False, True])
def test_shared_clock_normalized_coordinates_no_events_or_remote_cost(
    monkeypatch, tmp_path, every_frame
):
    path = tmp_path / "short.mp4"
    with av.open(str(path), mode="w") as out:
        stream = out.add_stream("libx264", rate=12)
        stream.codec_context.width, stream.codec_context.height = 320, 180
        stream.codec_context.pix_fmt = "yuv420p"
        for i in range(24):
            rgb = image(i)
            rgb[-32:, :32] = 10 * i
            out.mux(stream.encode(av.VideoFrame.from_ndarray(rgb, format="rgb24")))
        out.mux(stream.encode())

    seen = []
    updates = []

    def predict(rgb, head):
        seen.append(round(rgb[-16:, :16].mean() / 10))
        return answer()

    install(monkeypatch, gaze=predict)
    ticks = sample_times(2000, every_frame=every_frame)
    result = local.analyze(path, ticks, lambda p, label: updates.append(p))
    result.checked(2000, "local", every_frame=every_frame)
    if every_frame:
        assert seen == list(range(24))
    assert seen == [round(t * 12 / 1000) for t in ticks]
    assert seen[0] == 0 and seen[-1] == 23
    assert [sample.ms for sample in result.gaze] == ticks
    assert all(sample.state == "target" and sample.head == HEAD for sample in result.gaze)
    assert all((sample.x, sample.y) == (52.5 / 64, 23.5 / 64) for sample in result.gaze)
    assert result.frames == len(ticks) and result.events is None
    assert result.cost_usd is None and result.requests == 0
    assert result.model == "Gaze-LLE" and result.camera_moved is False
    assert "head pose" in " ".join(result.warnings)
    assert updates == sorted(set(updates)) and updates[-1] == 100


def test_only_isolated_misses_with_two_matching_tracks_get_a_box(monkeypatch):
    inferred = []
    detections = {
        0: [],
        2: [],
        4: [HEAD, OTHER],
        5: [(0.1, 0.1, 0.15, 0.2)],
        6: [(0.0, 0.0, 0.2, 0.4)],
        11: [],
    }

    def predict(rgb, head):
        index = rgb[0, 0, 0]
        inferred.append(index)
        if index == 3:
            return answer(inside=0.4)
        if index == 8:
            return answer(strength=0.12)
        if index == 9:
            return answer(x=12, y=16)
        return answer()

    monkeypatch.setattr(local, "display_frames", frames)
    install(monkeypatch, lambda rgb: detections.get(rgb[0, 0, 0], [HEAD]), predict)
    result = local.analyze(None, sample_times(1000), lambda *_: None)
    assert inferred == [1, 2, 3, 8, 9, 10]
    assert "tracked" in result.gaze[2].reason
    assert result.gaze[2].head == pytest.approx(HEAD)
    assert "Multiple" in result.gaze[4].reason and result.gaze[4].head is None
    assert "too small" in result.gaze[5].reason and "cut off" in result.gaze[6].reason
    assert "detail" in result.gaze[7].reason
    assert "too weak" in result.gaze[8].reason and "on the head" in result.gaze[9].reason
    for i, sample in enumerate(result.gaze):
        if i in (1, 2, 10):
            assert sample.state == "target"
        else:
            assert sample.state == ("away" if i == 3 else "unclear")
            assert sample.x is None and sample.y is None and sample.reason


@pytest.mark.parametrize("before,after", [([HEAD], [OTHER]), ([], [HEAD]), ([HEAD], [HEAD, OTHER])])
def test_no_box_from_disagreement_or_ambiguous_neighbors(monkeypatch, before, after):
    monkeypatch.setattr(local, "display_frames", frames)
    install(monkeypatch, lambda rgb: {1: before, 2: [], 3: after}.get(rgb[0, 0, 0], [HEAD]))
    result = local.analyze(None, sample_times(1000), lambda *_: None)
    assert result.gaze[2].state == "unclear" and result.gaze[2].head is None


def test_no_target_from_stale_images_or_nonadjacent_support(monkeypatch):
    def source(path, times):
        for i, step in enumerate(frames(path, times)):
            if i == 1:
                yield Step(step.frame, step.fps, step.time_ms - 65, step.requests_ms)
            else:
                yield step

    monkeypatch.setattr(local, "display_frames", source)
    install(monkeypatch, lambda rgb: [] if rgb[0, 0, 0] == 2 else [HEAD])
    result = local.analyze(None, sample_times(1000), lambda *_: None)
    assert result.gaze[1].reason == "No frame at this time."
    assert result.gaze[2].reason == "No reliable head box."
    assert result.gaze[3].state == "target"


def test_missing_head_for_entire_clip_keeps_all_timestamps(monkeypatch):
    monkeypatch.setattr(local, "display_frames", frames)
    install(monkeypatch, lambda rgb: [], lambda *args: pytest.fail("Unexpected gaze inference"))
    result = local.analyze(None, sample_times(1000), lambda *_: None)
    assert [sample.ms for sample in result.gaze] == sample_times(1000)
    assert all(sample.head is sample.x is sample.y is None for sample in result.gaze)
    assert all(sample.state == "unclear" for sample in result.gaze)


def test_truncated_input_and_decode_errors_are_safe(monkeypatch, tmp_path):
    install(monkeypatch)
    with pytest.raises(AnalysisError, match="could not read") as exc:
        local.analyze(tmp_path / "private.mp4", sample_times(1000), lambda *_: None)
    assert "private" not in str(exc.value)
    monkeypatch.setattr(local, "display_frames", lambda path, times: frames(path, times[:-1]))
    with pytest.raises(AnalysisError, match="missing frames"):
        local.analyze(None, sample_times(1000), lambda *_: None)


def test_cancellation_stops_predictions_and_releases_the_reader(monkeypatch):
    released = []
    calls = []

    def source(path, times):
        try:
            yield from frames(path, times)
        finally:
            released.append(True)

    def progress(p, label):
        if p > 10:
            raise RuntimeError("cancelled by caller")

    monkeypatch.setattr(local, "display_frames", source)
    install(monkeypatch, gaze=lambda rgb, head: calls.append(head) or answer())
    with pytest.raises(RuntimeError, match="cancelled by caller"):
        local.analyze(None, sample_times(1000), progress)
    assert calls == [HEAD] and released == [True]


def test_flat_model_output_does_not_create_a_top_left_hotspot(monkeypatch):
    monkeypatch.setattr(local, "display_frames", frames)
    install(monkeypatch, gaze=lambda rgb, head: (np.full((64, 64), 0.4), 0.9))
    result = local.analyze(None, sample_times(1000), lambda *_: None)
    assert all(s.state == "unclear" and s.x is None and s.y is None for s in result.gaze)
    assert "No distinct target" in result.gaze[0].reason


@pytest.mark.parametrize(
    "invalid", [None, answer(strength=float("nan")), answer(inside=1.1), (np.ones((8, 8)), 0.9)]
)
def test_errors_do_not_leak_or_map_invalid_model_outputs(monkeypatch, invalid):
    def fail(rgb, head):
        if invalid is None:
            raise RuntimeError("private backend message")
        return invalid

    monkeypatch.setattr(local, "display_frames", frames)
    install(monkeypatch, gaze=fail)
    with pytest.raises(AnalysisError) as exc:
        local.analyze(None, sample_times(1000), lambda *_: None)
    assert "private" not in str(exc.value)


def test_camera_check_requires_background_evidence_and_repeated_displacement():
    checker = CameraCheck()
    rgb = image()
    for _ in range(12):
        checker.observe(np.zeros_like(rgb))
    assert checker.moved is None
    checker.observe(rgb)
    moving = rgb.copy()
    for offset in range(20, 200, 20):
        moving[:, offset : offset + 50] = rgb[:, :50]
        checker.observe(moving)
        moving = rgb.copy()
    assert checker.moved is False
    for shift in (24, 40):
        checker.observe(cv2.warpAffine(rgb, np.float32([[1, 0, shift], [0, 1, 0]]), (320, 180)))
        assert checker.moved is (None if shift == 24 else True)
    checker.observe(rgb)
    assert checker.moved is True


def test_camera_check_ignores_a_small_moving_object_on_a_plain_background():
    checker = CameraCheck()
    patch = image()[:140, :140]
    for x in range(80, 401, 40):
        rgb = np.zeros((480, 720, 3), np.uint8)
        rgb[80:220, x : x + 140] = patch
        checker.observe(rgb)
    assert checker.moved is None


def test_camera_check_cannot_confirm_a_stable_view_across_unrelated_images():
    checker = CameraCheck()
    rng = np.random.default_rng(51)
    for _ in range(12):
        checker.observe(rng.integers(0, 256, (180, 320, 3), dtype=np.uint8))
    assert checker.moved is None


def test_sustained_registration_loss_overrides_earlier_stability():
    checker = CameraCheck()
    a, b = np.random.default_rng(51).integers(0, 256, (2, 360, 640, 3), dtype=np.uint8)
    for _ in range(7):
        checker.observe(a)
    assert checker.moved is False
    checker.observe(b)
    checker.observe(a)
    assert checker.moved is False
    for _ in range(3):
        checker.observe(b)
    assert checker.moved is None
    checker.observe(a)
    assert checker.moved is None
