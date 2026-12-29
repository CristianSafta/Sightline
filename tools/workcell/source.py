"""Pin the independent measurements and camera clock for the Argus example."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / ".local/argus16"
SOURCES = Path(__file__).with_name("sources.json")
PROTOCOL = "2efac6eb89ec61eaff9959ead6ba40b16ec2d4d2d75245e4e59c4b0aba7d0023"
MODEL = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
WEIGHTS = "hand_landmarker.task"
URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
FPS = 30
FIRST = 1814
COUNT = 517
FILES = ("records.parquet", "gaze.parquet", "workcell.mp4", "argus_gaze.json", "README.md")


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def require(condition, message: str):
    if not condition:
        raise ValueError(message)


def verify(fetch=False):
    require(checksum(ROOT / "docs/workcell-protocol.md") == PROTOCOL, "Changed timing protocol")
    sources = json.loads(SOURCES.read_bytes())
    base = f"https://huggingface.co/datasets/{sources['repo']}/resolve/{sources['revision']}/"
    files = {
        f["name"]: (base + path, f["sha256"])
        for path, f in sources["inputs"].items()
        if f["name"] in FILES
    }
    require(set(files) == set(FILES), "Missing input pin")
    files[WEIGHTS] = (URL, MODEL)
    for name, (url, digest) in files.items():
        path = DATA / name
        if fetch and not path.exists():
            from shutil import copyfileobj
            from urllib.request import urlopen

            DATA.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".part")
            with urlopen(url, timeout=120) as response, tmp.open("wb") as out:
                copyfileobj(response, out)
            require(checksum(tmp) == digest, f"Unexpected content for {name}")
            tmp.replace(path)
        require(path.is_file() and checksum(path) == digest, f"Check {name} or run with --fetch")


def frames():
    """Transfer only, with zero-based frame indices on the published frame clock."""
    import av

    seen = 0
    with av.open(str(DATA / "workcell.mp4")) as movie:
        stream = movie.streams.video[0]
        stream.codec_context.thread_count = 1
        require(stream.frames == FIRST + COUNT and stream.average_rate == FPS, "Unexpected clip")
        for i, frame in enumerate(movie.decode(stream)):
            require(
                (frame.width, frame.height) == (640, 360) and frame.pts * frame.time_base * FPS == i,
                "Camera clock changed",
            )
            if i >= FIRST:
                yield i - FIRST, frame.to_ndarray(format="rgb24")
                seen += 1
    require(seen == COUNT, "Incomplete transfer")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="Download the pinned data and hand model for this example"
    )
    verify(parser.parse_args().fetch)
