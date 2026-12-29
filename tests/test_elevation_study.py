"""Synthetic inputs only. Keep the two interpretations of every pair explicit."""

import hashlib
import io
import json
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from tools.elevation import (
    crop,
    design,
    measure,
    ov_gaze,
    packets,
    readings,
    scales,
    turn,
    weights,
    window,
)
from tools.elevation.ov_gaze import SetupError


def test_locked_materials():
    question = packets.instructions()
    assert question.endswith("exactly one capital letter.\n")
    assert (
        hashlib.sha256(packets.MASKS.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        == packets.MASK_LOCK
    )
    assert (
        hashlib.sha256(scales.PROTOCOL.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == scales.LOCK
    )
    labels = json.loads(packets.MASKS.with_name("window.json").read_bytes())
    assert hashlib.sha256(window.encode(labels)).hexdigest() == window.PIN
    masks = json.loads(packets.MASKS.read_bytes())
    assert set(labels) == set(masks) == {f"{n:02}-{p}" for n in range(1, 51) for p in design.POSES}
    assert Counter(labels.values()) == {"opposed": 15, "aligned": 90, "variable": 45}
    for a, b, c, d in masks.values():
        assert 0 < a < c and 0 < b < d
        assert d - b >= 60 and c - a >= 150


def test_display_positions_and_repeated_measures():
    cases = design.design()
    assert list(cases.values()) == list(design.design().values())
    assert len(set(cases)) == 150
    for pose in design.POSES:
        answers = Counter(row["answer"] for (_, p), row in cases.items() if p == pose)
        assert answers == {"A": 25, "B": 25}
    for person in design.PEOPLE:
        trio = [cases[person, pose] for pose in design.POSES]
        assert len({v["group"] for v in trio}) == 1
        assert len({v["answer"] for v in trio}) == 2
        assert sum("control" in v for v in trio) == 1
    selected = [v for v in cases.values() if "control" in v]
    assert Counter(v["answer"] for v in selected) == {"A": 25, "B": 25}
    assert Counter(v["control"]["marker"] for v in selected) == {"h2": 25, "h5": 25}
    assert Counter(v["control"]["later"] for v in selected) == {"A": 25, "B": 25}
    assert [Counter(v["pose"] for v in selected)[k] for k in design.POSES] == [17, 17, 16]
    assert len(set(design.sequence({str(k) for k in range(550)}))) == 550
    with pytest.raises(ValueError):
        design.sequence({"a", "b"})


@pytest.mark.parametrize(
    "m", [np.array([[1]], dtype=object), np.array([1 + 3j]), np.zeros((2, 2, 2)), np.zeros((0,))]
)
def test_bad_array_never_used(m, tmp_path):
    path = tmp_path / "input.npy"
    np.save(path, m)
    with pytest.raises(ValueError):
        measure._array(path)


def test_annotators_must_both_label_open(monkeypatch, tmp_path):
    for k in measure.REQUIRED:
        np.save(tmp_path / (k + ".npy"), np.arange(4))
    np.save(tmp_path / "blink_annotations_by_eray.npy", [1, 2, 1, 0])
    second = tmp_path / "blink_annotations_by_berk.npy"
    np.save(second, [1, 1, 3, 1])
    monkeypatch.setattr(
        measure,
        "select",
        lambda record, anchor_ms: {
            "time": anchor_ms,
            "open": (record["blink_annotations"] == 1).tolist(),
        },
    )
    assert measure.measure(tmp_path, anchor_ms=750) == dict(
        time=750, open=[True, False, False, False], annotators=2
    )
    np.save(second, [1, 2, 3, 4])
    with pytest.raises(ValueError, match="blink"):
        measure.measure(tmp_path)
    np.save(second, [1, 1])
    with pytest.raises(ValueError, match="blink"):
        measure.measure(tmp_path)


def test_declared_frame_count_cannot_hide_bad_pts(tmp_path, monkeypatch):
    path = tmp_path / "rgb_video.mp4"
    path.write_bytes(bytes(20))
    frames = [
        SimpleNamespace(
            width=1920,
            height=1080,
            pts=t,
            is_corrupt=False,
            to_ndarray=lambda format: f"selected-{format}",
        )
        for t in (0, 1, 2)
    ]
    stream = SimpleNamespace(
        codec_context=SimpleNamespace(name="mpeg4", width=1920, height=1080), frames=3
    )

    class Source:
        streams = SimpleNamespace(video=[stream])

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def decode(self, _):
            return iter(frames)

    def fake(data, format, container_options):
        assert format == "mov" and isinstance(data, io.BytesIO)
        assert container_options["protocol_whitelist"] == "pipe"
        assert container_options["enable_drefs"] == "0"
        return Source()

    monkeypatch.setattr(measure.av, "open", fake)
    request = {"frame_index": 1, "frame_count": 3}
    assert measure.decode(tmp_path, request) == "selected-rgb24"
    frames[2].pts = 1
    with pytest.raises(ValueError, match="sequence"):
        measure.decode(tmp_path, request)
    frames.pop()
    with pytest.raises(ValueError, match="counts"):
        measure.decode(tmp_path, request)


def test_camera_down_uses_inverse_camera_rotation():
    sample = dict(camera_rotation=np.eye(3), eye_world_m=[1, 0, 1], target_world_m=[2, 0, 0])
    assert packets._camera_down(sample) == pytest.approx(45)
    sample["camera_rotation"] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
    assert packets._camera_down(sample) == pytest.approx(-45)


def test_paired_crop_and_matching_masks():
    a = (840, 0, 1100, 440)
    b = (860, 8, 1160, 470)
    area = crop.frame(a, b)
    assert area == crop.frame(b, a) and area[1] == 0
    assert crop.frame((1700, 800, 1900, 1080), (1750, 810, 1920, 1080))[2:] == (1920, 1080)
    eyes = [(905, 121, 973, 189), (1010, 119, 1079, 188), (902, 125, 974, 197), (1011, 119, 1078, 186)]
    for points in (eyes, None):
        relative = crop.propose((a, b), points)
        bands = crop.band_boxes(area, relative)
        x, y, x2, y2 = bands["eyes"]
        assert bands["lower"] == (x, y2 + 8, x2, y2 + 8 + (y2 - y))
    for rect in [(-1, 0, 1, 1), (0, 10, 100, 520), (1, 2, 1, 2), (0, 0, 200, 300)]:
        with pytest.raises(ValueError):
            crop.band_boxes(area, rect)


def test_displays_have_common_framing_and_exact_pixels():
    a, b = [np.full((1080, 1920, 3), v, dtype=np.uint8) for v in (17, 233)]
    area = (100, 260, 116, 276)
    band = (103, 264, 112, 269)
    for side, expected in [("A", (233, 17)), ("B", (17, 233))]:
        png = crop.encode([a, b], area, side, band)
        with Image.open(io.BytesIO(png)) as image:
            assert not image.info and image.size == (48, 16)
            pixels = np.asarray(image)
        assert np.all(pixels[:, 16:32] == 128)
        for i, value in enumerate(expected):
            part = pixels[:, i * 32 : i * 32 + 16]
            truth = np.full((16, 16, 3), value, dtype=np.uint8)
            truth[4:9, 3:12] = 128
            assert np.array_equal(part, truth)
    with pytest.raises(ValueError, match="band"):
        crop.encode([a, b], area, "A", (100, 200, 106, 266))


@pytest.mark.parametrize("scale", scales.FACTORS)
def test_block_means_are_exact_and_rounded_half_up(scale):
    rng = np.random.default_rng(197443)
    image = rng.integers(0, 256, (24, 32, 3), dtype=np.uint8)
    image[:8, :8, :] = 255
    image[8:16, :, 0] = np.arange(32) % 2
    reduced = scales.reduce_rgb(image, scale)
    for y, x in np.ndindex(reduced.shape[:2]):
        block = image[y * scale : y * scale + scale, x * scale : x * scale + scale]
        assert np.array_equal(reduced[y, x], np.floor(block.mean(axis=(0, 1)) + 0.5))


def test_estimator_sees_scaled_box_once_per_size():
    seen = []

    def predict(rgb, box):
        seen.append((rgb.shape[:2], box))
        return (
            dict(status="ok", down_deg=3)
            if len(seen) < 3
            else dict(status="unresolved", reason="no_face")
        )

    rgb = np.zeros((32, 48, 3), np.uint8)
    calls = scales.sample_at_scales(SimpleNamespace(predict=predict), rgb, [1, 2, 40, 24])
    assert calls == [3, 3, "no_face", "no_face"]
    assert seen[-1] == ((4, 6), [0.125, 0.25, 5.0, 3.0])


@pytest.mark.parametrize(
    ("a", "b", "value"),
    [
        (1.0, 1.0, "UUU"),
        (2.0, 0.0, "AAU"),
        (5.0, 0.0, "AAA"),
        (0.0, -1.99, "AUU"),
        (0.0, 6.0, "BBB"),
        ("no_face", 1.0, "XXX"),
    ],
)
def test_turn_cutoffs(a, b, value):
    assert turn.calls(a, b) == value


def test_answer_direction_and_control_have_different_meanings():
    row = dict(markers="25", calls=["ABU", "XXX"])
    assert [turn.outcome(row, 0, j) for j in range(3)] == ["wrong", "right", "U"]
    assert turn.outcome(row, 1, 1) == "X"
    assert turn.outcome(row | {"markers": "52"}, 0, 1) == "wrong"
    assert turn.outcome(row | {"markers": "22"}, 0, 1) == "direction"


def test_unavailable_and_exactly_at_two_degree_cutoff():
    off = readings._local(dict(status="unresolved", failures={"a": "no_face"}))
    assert set(off) == set(readings.ESTIMATES) and set(off.values()) == {"U"}
    pair = dict(down_deg=[-0.5, 1.5], a_minus_b_deg=-2.0, steeper="b")
    r = readings._local({"status": "ok", **dict.fromkeys(readings.MODES_LOCAL, pair)})
    assert [r["gaze"], r["gaze2"], r["gaze5"]] == ["B", "B", "U"]
    with pytest.raises(ValueError, match="Inconsistent"):
        readings._local({"status": "ok", **dict.fromkeys(readings.MODES_LOCAL, pair | {"steeper": "a"})})
    with pytest.raises(ValueError):
        readings._choice(float("nan"))


def test_offline_weight_check_is_explicit_and_pinned(tmp_path, monkeypatch):
    good = b"model-test"
    key = "test.bin"
    entries = {key: (len(good), hashlib.sha384(good).hexdigest())}
    monkeypatch.setattr(weights, "FILES", entries)
    monkeypatch.setattr(ov_gaze, "FILES", entries)
    urls = []

    def fetch(url, size):
        urls.append(url)
        return good

    monkeypatch.setattr(weights, "_request", fetch)
    with pytest.raises(SetupError):
        weights.verify(tmp_path)
    assert not urls
    assert weights.verify(tmp_path, download=True) == len(good)
    assert urls == [weights.STORE + "/test/FP32/test.bin"]
    (tmp_path / key).write_bytes(b"bad-existing")
    with pytest.raises(SetupError):
        weights.verify(tmp_path, download=True)
    assert (tmp_path / key).read_bytes() == b"bad-existing" and len(urls) == 1
