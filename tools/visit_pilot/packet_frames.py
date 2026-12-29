"""Frozen sampling and pixel-only reader archives. No audio or camera metadata."""

from __future__ import annotations

import hashlib
import re
from fractions import Fraction
from io import BytesIO
from itertools import pairwise
from statistics import median
from zipfile import ZipFile, ZipInfo

import av
from PIL import Image

from .study import require

TARGETS = (500, 2250, 2750, 3750, 5500)
ROLE_TIMES = {
    "opening": TARGETS[:1],
    "hand": TARGETS[1:],
    "view": TARGETS[1:],
    "later": TARGETS[1:2],
    "head": TARGETS[:1],
}
TOLERANCE_MS = 42
MAX_BYTES = 80 * 1024 * 1024


def _select(video):
    require(len(video.streams.video) == 1, "Expected exactly one video track.")
    stream = video.streams.video[0]
    codec = stream.codec_context
    require(codec.name in {"h264", "hevc", "mpeg4"}, "Use an H.264, HEVC or MPEG-4 video track.")
    width, height = codec.width, codec.height
    require(
        min(width, height) > 0 and max(width, height) <= 4096 and width * height <= 4096 * 2304,
        "Invalid or oversized frame.",
    )
    require(not stream.sample_aspect_ratio or stream.sample_aspect_ratio == 1, "Use square pixels.")
    require(stream.metadata.get("rotate", "0") in {"0", "0.0"}, "Unsupported rotation.")
    codec.thread_count = 2
    times, selected = [], {}
    for index, frame in enumerate(video.decode(video=0)):
        require(index < 361, "Too many frames for a six-second clip at up to 60 fps.")
        require(
            (frame.width, frame.height) == (width, height)
            and not frame.is_corrupt
            and not getattr(frame, "decode_error_flags", 0)
            and not frame.interlaced_frame,
            "Changing, corrupt or interlaced frames.",
        )
        # Some PyAV versions iterate side data entries and others their type keys.
        require(
            frame.rotation == 0
            and not any(getattr(d, "type", d).name == "DISPLAYMATRIX" for d in frame.side_data),
            "Unsupported rotation or display transform. Export upright pixels.",
        )
        require(frame.pts is not None and frame.time_base, "Missing presentation time.")
        at = frame.pts * frame.time_base * 1000
        if not times:
            require(at == 0, "The first picture must have presentation time zero.")
        else:
            require(at > times[-1], "Presentation times must increase.")
        times.append(at)
        for target in TARGETS:
            error = abs(at - target)
            # Ascending PTS and a strict comparison break exact ties toward the earlier frame.
            if error <= TOLERANCE_MS and (target not in selected or error < selected[target][0]):
                selected[target] = error, index, frame
        tail = (frame.duration or 0) * frame.time_base * 1000
    require(len(times) >= 72, "Expected six seconds at 12 to 60 fps.")
    gaps = [b - a for a, b in pairwise(times)]
    period = median(gaps)
    require(
        Fraction(1000, 60) - 1 <= period <= Fraction(1000, 12) + 1
        and all(abs(g - period) <= 1 for g in gaps)
        and (not tail or abs(tail - period) <= 1),
        "Frame gap or irregular cadence. Use a continuous constant-rate recording.",
    )
    end = times[-1] + (tail or period)
    require(abs(end - 6000) <= 10, "The decoded clip must cover six seconds.")
    require(len(selected) == len(TARGETS), "No sufficiently close picture for a requested time.")
    details = dict(width=width, height=height, frames=len(times), end_us=round(end * 1000), samples=[])
    pixels = hashlib.sha256()
    images = {}
    for target in TARGETS:
        _, i, frame = selected[target]
        details["samples"].append(dict(target_ms=target, index=i, actual_us=round(times[i] * 1000)))
        raw = frame.to_image().convert("RGB").tobytes()
        pixels.update(raw)
        images[target] = Image.frombytes("RGB", (width, height), raw)
    details["pixels_sha256"] = pixels.hexdigest()
    return details, images


def decode(path):
    """Use an in-memory MP4 demuxer with no external data references or URLs."""
    with path.open("rb") as source:
        blob = source.read(MAX_BYTES + 1)
    require(len(blob) <= MAX_BYTES and blob[4:8] == b"ftyp", "Expected a local MP4 up to 80 MiB.")
    options = {"protocol_whitelist": "pipe", "enable_drefs": "0", "fflags": "-genpts"}
    try:
        with av.open(BytesIO(blob), format="mov", container_options=options) as video:
            details, images = _select(video)
    except av.error.FFmpegError:
        raise ValueError("Could not decode this MP4.") from None
    details["source_sha256"] = hashlib.sha256(blob).hexdigest()
    return details, images


def _masked(image, box):
    require(box is not None, "A checked eye mask is required for each head estimate.")
    x, y, right, bottom = box
    require(
        0 <= x < right <= image.width
        and 0 <= y < bottom <= image.height
        and right - x >= 8
        and bottom - y >= 4,
        "Eye mask must be in bounds and at least 8 by 4 pixels.",
    )
    require(image.crop(box).getbbox() is not None, "Eye mask would not change any pixels.")
    result = image.copy()
    result.paste((0, 0, 0), box)
    require(result.getbbox() is not None, "Eye mask would blank the entire picture.")
    return result


def _png(image):
    data = BytesIO()
    image.save(data, format="PNG", compress_level=3)
    return data.getvalue()


def archive(role, alias, images, box=None, *, hand_pngs=None):
    """One role, one visit. ZIP entries have constant dates and contain clean RGB PNGs."""
    require(re.fullmatch(r"v[0-9a-f]{16}", alias), "Invalid role code.")
    data = BytesIO()
    with ZipFile(data, "w") as out:
        for i, target in enumerate(ROLE_TIMES[role], 1):
            image = images[target]
            if role == "head":
                payload = _png(_masked(image, box))
            elif role in {"hand", "view", "later"} and hand_pngs is not None:
                # The visibility reference and the two readers see identical hand pixels.
                if target not in hand_pngs:
                    hand_pngs[target] = _png(image)
                payload = hand_pngs[target]
            else:
                payload = _png(image)
            entry = ZipInfo(f"{alias}/{i}.png", (1980, 1, 1, 0, 0, 0))
            entry.create_system = 0
            out.writestr(entry, payload)
    return data.getvalue()
