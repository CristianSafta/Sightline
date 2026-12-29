"""Read only the requested YCBMultiTrack sequence from the publisher's 8.95 GB ZIP64."""

from __future__ import annotations

import argparse
import hashlib
import io
import time
import zipfile
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".local/ycb"
CAN = "005_tomato_soup_can"
SERIES = {
    "solo": (CAN, 1420),
    "easy": (CAN + "_008_pudding_box_easy", 1181),
    "hard": (CAN + "_008_pudding_box_hard", 1587),
}
VERSION = "a2c55bf57fbbe7820275a0c34af4b88276448580"
URL = (
    f"https://huggingface.co/datasets/tzuyuanlin/YCBMultiTrack/resolve/{VERSION}/YCBMultiTrack-Real.zip"
)
SIZE = 8948348612
INDEX = 8933435591
INDEX_SHA = "cbb521fb70bcb12157384c53ab1dfdb737ad07bf9df9953307a2a7df15c25b7d"
CHUNK = 24 * 1024**2


def need(condition, problem):
    if not condition:
        raise ValueError(problem)


def fetch(path: Path, a: int, b: int):
    if not path.is_file():
        path.parent.mkdir(exist_ok=True, parents=True)
        for attempt in range(4):
            try:
                with httpx.stream(
                    "GET",
                    URL,
                    headers={"Range": f"bytes={a}-{b - 1}", "Accept-Encoding": "identity"},
                    follow_redirects=True,
                    timeout=55,
                ) as response:
                    response.raise_for_status()
                    need(
                        response.status_code == 206
                        and response.headers.get("content-range") == f"bytes {a}-{b - 1}/{SIZE}",
                        "Archive did not serve requested range",
                    )
                    part = path.with_suffix(".partial")
                    count = 0
                    with part.open("wb") as stream:
                        for data in response.iter_bytes(256 * 1024):
                            count += len(data)
                            need(count <= b - a, "Unexpected response length")
                            stream.write(data)
                    need(count == b - a, "Truncated response")
                    part.replace(path)
                    break
            except httpx.HTTPError as error:
                if attempt == 3:
                    raise OSError(f"Range {a} to {b - 1} unavailable") from error
                time.sleep(2**attempt)
    need(path.stat().st_size == b - a, "Corrupt range cache")


class Segments(io.RawIOBase):
    """Address cached chunks by absolute offset. Missing ranges never trigger network reads."""

    def __init__(self, root=CACHE):
        self.root = root
        self.index = (root / "index.zip").read_bytes()
        need(hashlib.sha256(self.index).hexdigest() == INDEX_SHA, "Wrong release index")
        self.offset = 0
        self.chunk = None
        self.data = b""

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.offset

    def seek(self, n, whence=0):
        self.offset = n + (0, self.offset, SIZE)[whence]
        need(0 <= self.offset <= SIZE, "Bad offset")
        return self.offset

    def read(self, n=-1):
        end = SIZE if n < 0 else min(SIZE, self.offset + n)
        data = []
        while self.offset < end:
            if self.offset >= INDEX:
                data.append(self.index[self.offset - INDEX : end - INDEX])
                self.offset = end
                break
            at = self.offset // CHUNK * CHUNK
            if self.chunk != at:
                self.data = (self.root / "ranges" / f"{at}.bin").read_bytes()
                self.chunk = at
            stop = min(at + len(self.data), end)
            need(stop > self.offset, "Incomplete range")
            data.append(self.data[self.offset - at : stop - at])
            self.offset = stop
        return b"".join(data)


def prefix(tag):
    return "YCBMultiTrack-Real/" + SERIES[tag][0] + "/"


def acquire(tag, root=CACHE):
    fetch(root / "index.zip", INDEX, SIZE)
    with Segments(root) as stream, zipfile.ZipFile(stream) as archive:
        rows = archive.infolist()
        need(
            len(rows) == 104989
            and all(i.header_offset < j.header_offset for i, j in zip(rows, rows[1:], strict=False)),
            "Changed archive order",
        )
        parts = [r for r in rows if r.filename.startswith(prefix(tag))]
        begin = parts[0].header_offset
        end = next((r.header_offset for r in rows if r.header_offset > parts[-1].header_offset), INDEX)
        for i in range(begin // CHUNK * CHUNK, end, CHUNK):
            fetch(root / "ranges" / f"{i}.bin", i, min(i + CHUNK, INDEX))
            print(tag, round(100 * (min(i + CHUNK, end) - begin) / (end - begin)), "%", flush=True)
        # The pinned directory supplies each member's name, CRC and size. Also
        # record a digest of the actual bytes read, including delimiters.
        digest = hashlib.sha256()
        for member in parts:
            content = archive.read(member)
            digest.update(member.filename.encode() + b"\0" + hashlib.sha256(content).digest())
        print(tag, len(parts), digest.hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sequence", choices=SERIES)
    acquire(parser.parse_args().sequence)
