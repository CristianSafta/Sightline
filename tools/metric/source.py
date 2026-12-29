"""Fetch only the frozen METRIC members. Never open or extract the whole ZIP."""

from __future__ import annotations

import argparse
import os
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

import httpx

from tools.metric.plan import (
    ARCHIVE,
    INDEX_SHA,
    PANELS,
    RIGS,
    ROOT,
    SIZE,
    VISIBLE,
    check_plan,
    folder,
    require,
)

CACHE = ROOT / ".local/marker-field"
TAIL = 6_285_949
LIMIT = 8_000_000


class Window:
    """Seekable view of a ZIP64 file backed by one explicit byte range at a time."""

    def __init__(self, start: int, data: bytes):
        self.load(start, data)
        self.pos = 0

    def load(self, start, data):
        self.start, self.data = start, data

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, SIZE)[whence] + offset
        return self.pos

    def read(self, count=-1):
        end = SIZE if count < 0 else min(SIZE, self.pos + count)
        require(self.start <= self.pos <= end <= self.start + len(self.data), "Read outside ZIP window")
        result = self.data[self.pos - self.start : end - self.start]
        self.pos = end
        return result


def request(client, first, stop):
    """Bound the body before reading it, even on a server ignoring the Range header."""
    require(0 <= first < stop <= SIZE and stop - first <= LIMIT, "Invalid METRIC interval")
    span = f"{first}-{stop - 1}"
    with client.stream(
        "GET", ARCHIVE, headers={"Range": f"bytes={span}", "Accept-Encoding": "identity"}
    ) as r:
        r.raise_for_status()
        require(
            r.status_code == 206 and r.headers.get("content-range") == f"bytes {span}/{SIZE}",
            "Expected the requested partial response",
        )
        body = bytearray()
        for data in r.iter_raw():
            require(len(body) + len(data) <= stop - first, "Oversized response")
            body.extend(data)
        require(len(body) == stop - first, "Incomplete METRIC range")
        return bytes(body)


def cached(client, path: Path, first, stop):
    if not path.exists():
        require(client is not None, f"Missing {path.name}. Run tools.metric.source --download first.")
        for attempt in range(5):
            try:
                data = request(client, first, stop)
                break
            except (httpx.TransportError, httpx.HTTPStatusError) as error:
                if attempt == 4:
                    raise
                wait = 2 ** (attempt + 1)
                if isinstance(error, httpx.HTTPStatusError):
                    if error.response.status_code not in (429, 500, 502, 503, 504):
                        raise
                    retry = error.response.headers.get("retry-after", "")
                    if retry.isdecimal():
                        wait = max(wait, int(retry))
                time.sleep(wait)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
            pending.write(data)
        os.replace(pending.name, path)
    require(path.stat().st_size == stop - first, f"Unexpected cached size for {path.name}")
    return path


def directory(client=None):
    tail = cached(client, CACHE / "index.bin", SIZE - TAIL, SIZE).read_bytes()
    require(sha256(tail).hexdigest() == INDEX_SHA, "METRIC index changed")
    return Window(SIZE - TAIL, tail)


def ranges(archive, *, visible=False):
    """Adjacent images can share one request. Pose files in a directory occupy about 85 kB."""
    infos = sorted(archive.infolist(), key=lambda f: f.header_offset)
    bounds = {
        a.filename: (a.header_offset, b.header_offset)
        for a, b in zip(infos[:-1], infos[1:], strict=True)
    }
    for panel, indices in (VISIBLE if visible else PANELS).items():
        for rig in RIGS:
            prefix = folder(panel, rig)
            calibration = prefix + "intrinsic_pars_file.yaml"
            yield *bounds[calibration], [calibration]
            poses = [prefix + f"pose/{i:04d}.csv" for i in indices]
            yield min(bounds[p][0] for p in poses), max(bounds[p][1] for p in poses), poses
            photos = sorted(
                (bounds[prefix + f"image/{i:04d}.png"], prefix + f"image/{i:04d}.png") for i in indices
            )
            first = stop = 0
            group = []
            for (a, b), name in photos:
                if group and (a != stop or b - first > LIMIT):
                    yield first, stop, group
                    group = []
                if not group:
                    first = a
                group.append(name)
                stop = b
            yield first, stop, group


def batch(part, client=None):
    first, stop, _ = part
    return cached(client, CACHE / "ranges" / f"{first}-{stop}.bin", first, stop)


def download(*, visible=False):
    check_plan(visible=visible)
    with httpx.Client(timeout=60) as client, zipfile.ZipFile(directory(client)) as archive:
        parts = list(ranges(archive, visible=visible))
        total = TAIL + sum(b - a for a, b, _ in parts)
        require(total < (500_000_000 if visible else 840_000_000), "Unexpected download size")
        print(f"{total:,} bytes in {len(parts) + 1} ranges including ZIP directory", flush=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            for i, _ in enumerate(pool.map(lambda part: batch(part, client), parts), start=1):
                if i % 20 == 0 or i == len(parts):
                    print(f"{i}/{len(parts)} member ranges cached", flush=True)


def members(*, visible=False):
    """Only cached ranges. ZipFile checks member headers, compressed streams and CRCs."""
    check_plan(visible=visible)
    window = directory()
    with zipfile.ZipFile(window) as archive:
        for part in ranges(archive, visible=visible):
            first, _, names = part
            window.load(first, batch(part).read_bytes())
            for name in names:
                require(0 < archive.getinfo(name).file_size <= 5_000_000, "Invalid member size")
                yield name, archive.read(name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download", action="store_true", help="Opt into the selected public byte ranges"
    )
    parser.add_argument("--visible", action="store_true", help="Use the disjoint-photo follow-up only")
    args = parser.parse_args()
    if args.download:
        download(visible=args.visible)
    print(f"{sum(1 for _ in members(visible=args.visible))} verified source members")
