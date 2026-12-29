"""Load timed numeric records and decode one bounded frame per trial."""

import io
import math
from pathlib import Path

import av
import numpy as np

from tools.elevation.geometry import REQUIRED, select

SIZE = (1920, 1080)


def _array(path: Path) -> np.ndarray:
    """Only small, flat numeric NPY files. Avoid object payloads and external streams."""
    if not 8 < path.stat().st_size <= 2**20:
        raise ValueError("Unrecognized array size")
    data = io.BytesIO(path.read_bytes())
    version = np.lib.format.read_magic(data)
    if version != (1, 0):
        raise ValueError("Expected NumPy array v1.0")
    shape, _, dtype = np.lib.format.read_array_header_1_0(data)
    if (
        dtype.kind not in "iuf"
        or dtype.itemsize > 8
        or len(shape) not in (1, 2)
        or min(shape) < 1
        or math.prod(shape) * dtype.itemsize != len(data.getbuffer()) - data.tell()
    ):
        raise ValueError("Unexpected shape, length or type")
    data.seek(0)
    return np.load(data, allow_pickle=False)


def measure(folder: Path, *, anchor_ms: float = 0.0) -> dict:
    record = {k: _array(folder / f"{k}.npy") for k in REQUIRED if k != "blink_annotations"}
    blink = [_array(p) for p in sorted(folder.glob("blink_annotations_by_*.npy"))]
    if len(blink) not in (1, 2) or any(
        a.shape != record["rgb_timestamps"].shape or not np.isin(a, [0, 1, 2, 3]).all() for a in blink
    ):
        raise ValueError("Missing or invalid blink labels")
    record["blink_annotations"] = np.where(np.all(np.stack(blink) == 1, axis=0), 1, 2)
    return select(record, anchor_ms=anchor_ms) | {"annotators": len(blink)}


def decode(folder: Path, sample: dict) -> np.ndarray:
    """Require fixed-size MPEG-4 Part 2 with frames in presentation order matching the timestamp count."""
    path = folder / "rgb_video.mp4"
    if not 8 < path.stat().st_size <= 56 * 2**20:
        raise ValueError("Unexpected video size")
    with av.open(
        io.BytesIO(path.read_bytes()),
        format="mov",
        container_options={"protocol_whitelist": "pipe", "enable_drefs": "0", "use_absolute_path": "0"},
    ) as container:
        if len(container.streams.video) != 1:
            raise ValueError("Expected one video track")
        stream = container.streams.video[0]
        stream.codec_context.thread_count = 1
        count = sample["frame_count"]
        if (
            not 0 <= sample["frame_index"] < count <= 360
            or (stream.codec_context.width, stream.codec_context.height) != SIZE
            or stream.frames != count
            or stream.codec_context.name != "mpeg4"
        ):
            raise ValueError("Unexpected stream or timestamps")
        rgb, last, seen = None, None, 0
        for frame in container.decode(stream):
            if (
                (frame.width, frame.height) != SIZE
                or frame.pts is None
                or (last is not None and frame.pts <= last)
                or frame.is_corrupt
                or seen >= count
            ):
                raise ValueError("Invalid video frame sequence")
            if seen == sample["frame_index"]:
                rgb = frame.to_ndarray(format="rgb24")
            last = frame.pts
            seen += 1
        if seen != count or rgb is None:
            raise ValueError("Video and numeric frame counts differ")
        return rgb
