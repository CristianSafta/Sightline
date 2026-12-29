"""Keep the output timeline independent of the last camera frame rate."""

from fractions import Fraction
from io import BytesIO

import av
import numpy as np
import pytest

from sightline.media import FPS, normalize


def source(rate, times):
    buf = BytesIO()
    with av.open(buf, "w", format="mp4") as stream:
        video = stream.add_stream("libx264", rate=rate)
        video.codec_context.width = video.codec_context.height = 128
        video.codec_context.pix_fmt = "yuv420p"
        video.codec_context.max_b_frames = 0
        video.codec_context.thread_count = 1
        for t in times:
            pixels = np.full((128, 128, 3), (t % 10) * 20 + 20, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts = t
            frame.time_base = Fraction(1, rate)
            for packet in video.encode(frame):
                stream.mux(packet)
        for packet in video.encode():
            stream.mux(packet)
    buf.seek(0)
    return buf


@pytest.mark.parametrize(
    "count,rate,total",
    [
        (31, 30, 12),
        (62, 60, 12),
        (25, 24, 12),
        (50, 48, 12),
        (32, 30, 13),
        (64, 60, 13),
        (27, 24, 13),
        (54, 48, 13),
    ],
)
def test_last_tick_uses_duration_not_final_frame_start(tmp_path, count, rate, total):
    path = tmp_path / "clip.mp4"
    movie = normalize(source(rate, range(count)), path)
    assert movie.duration_ms == round(1000 * total / FPS)
    with av.open(path) as data:
        assert len(list(data.decode(video=0))) == total


def test_variable_rate_preserves_frame_at_each_tick_start(tmp_path):
    times = [
        0,
        1,
        8,
        11,
        13,
        14,
        17,
        22,
        28,
        30,
        39,
        41,
        42,
        48,
        51,
        54,
        59,
        61,
        69,
        76,
        84,
        86,
        93,
        99,
        104,
        109,
        115,
        119,
        121,
        123,
    ]
    stream = source(120, times)
    path = tmp_path / "variable.mp4"
    movie = normalize(stream, path)
    assert movie.duration_ms == 1000
    with av.open(path) as data:
        frames = list(data.decode(video=0))
        assert len(frames) == 12
        for i, frame in enumerate(frames):
            last = max(t for t in times if t <= i * 10)
            assert frame.pts * frame.time_base == Fraction(i, FPS)
            assert frame.to_ndarray(format="rgb24").mean() == pytest.approx((last % 10) * 20 + 20, abs=7)
