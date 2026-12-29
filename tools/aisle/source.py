"""Read selected photos from ShelfWise by FORM's SKUs_on_shelves_PL ZIP64 (CC BY 4.0)."""

from __future__ import annotations

import hashlib
import io
import json
import mmap
import shutil
import tempfile
import time
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from itertools import batched
from pathlib import Path

import httpx
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".local/aisle"
REVISION = "38c0bf53dcc6cd7c0ea18559596eec0daea38fc5"
URL = (
    "https://huggingface.co/datasets/shelfwise-by-form/SKUs_on_shelves_PL/"
    f"resolve/{REVISION}/SKUs_on_shelves_PL.zip"
)
SIZE = 11_422_094_803
CENTRAL = 11_420_313_965
METADATA = 23_177_519
ROWS = 2_054_882
CHUNK = 4 * 1024**2
WORKERS = 3
SHA256 = {
    "central.bin": "fc73b2eff47f9ea6f7cda4c67e2a9b7997c7f7208668aff323cf56e44c6efadd",
    "metadata.bin": "d80e15962d3b0f56c2c8c9035c35b38d247e93ee7c27554d42e3525a45e48785",
    "data.json": "442ed6fc3ca0fa4618efea8638dbcc692019e1339e3d30f6a787c5708191a857",
    "catalog.json": "d204463b3c22a331d412346659586fc193d5e232cf859d222ee651188f52d15a",
    "boxes.npy": "2bffd97903d6f1c7d43dc04e9f70cb5e3896df173cf5aae6f100158d0395807d",
}


def _check(path: Path, name: str) -> None:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256[name]:
            raise ValueError(f"Wrong SHA-256 for {name}")


@contextmanager
def _stage(path: Path):
    """Only publish a file after its producer and integrity checks finish."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".partial", delete=False) as tmp:
        part = Path(tmp.name)
    try:
        yield part
        if path.name in SHA256:
            _check(part, path.name)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def _fetch(client: httpx.Client, start: int, end: int) -> bytes:
    """Fetch one bounded half-open interval. Resume short replies at the first missing byte."""
    if not (0 <= start < end <= SIZE and end - start <= CHUNK):
        raise ValueError("Invalid archive interval")
    buf = bytearray()
    for attempt in range(4):
        pos = start + len(buf)
        try:
            with client.stream(
                "GET",
                URL,
                params={"start": pos, "end": end},
                headers={"Range": f"bytes={pos}-{end - 1}", "Accept-Encoding": "identity"},
                follow_redirects=True,
                timeout=50,
            ) as response:
                response.raise_for_status()
                if (
                    response.status_code != 206
                    or response.headers.get("content-range") != f"bytes {pos}-{end - 1}/{SIZE}"
                    or response.headers.get("content-encoding", "identity") != "identity"
                ):
                    raise ValueError("Expected an exact archive range")
                for chunk in response.iter_bytes(64 * 1024):
                    if len(buf) + len(chunk) > end - start:
                        raise ValueError("Oversized archive range")
                    buf.extend(chunk)
            if len(buf) == end - start:
                return bytes(buf)
            raise OSError("Short archive range")
        except (httpx.HTTPError, OSError) as exc:
            if attempt == 3 or len(buf) == end - start:
                raise OSError(f"Could not read bytes {start} through {end - 1}") from exc
            time.sleep(2**attempt)


def _cached(client: httpx.Client, name: str, start: int, end: int) -> Path:
    path = OUT / name
    if path.exists():
        _check(path, name)
    else:
        with _stage(path) as part, part.open("wb") as stream:
            for pos in range(start, end, CHUNK):
                stream.write(_fetch(client, pos, min(end, pos + CHUNK)))
    return path


class _Window:
    """Give zipfile absolute offsets into just the directory or one complete local member."""

    def __init__(self, client: httpx.Client):
        self.bind(CENTRAL, _cached(client, "central.bin", CENTRAL, SIZE).read_bytes())

    def bind(self, start: int, data: bytes):
        self.start = start
        self.stream = io.BytesIO(data)

    def tell(self):
        return self.start + self.stream.tell()

    def seek(self, offset, whence=0):
        return self.start + self.stream.seek(offset - self.start if whence == 0 else offset, whence)

    def seekable(self):
        return True

    def read(self, size=-1):
        return self.stream.read(size)


def _split(data: Path, catalog: Path, boxes: Path) -> None:
    """Parse bounded batches of the pinned COCO JSON. Keep the publisher's box coordinates."""
    with data.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        marker = b', "annotations": ['
        boundary = raw.find(marker)
        if boundary < 0:
            raise ValueError("Missing annotations")
        if not catalog.exists():
            with _stage(catalog) as part:
                part.write_bytes(raw[:boundary] + b"}")
        if boxes.exists():
            return
        values = np.empty((ROWS, 7), dtype="<i4")
        first = boundary + len(marker)
        count = 0
        while first < len(raw) - 2:
            last = raw.find(b'}, {"id":', first + 4_000_000)
            stop = last + 1 if last >= 0 else len(raw) - 2
            batch = json.loads(b"[" + raw[first:stop] + b"]")
            values[count : count + len(batch)] = [
                (r["id"], r["image_id"], r["category_id"], *r["bbox"]) for r in batch
            ]
            count += len(batch)
            first = stop + 2
        if count != ROWS:
            raise ValueError("Unexpected annotation count")
        with _stage(boxes) as part, part.open("wb") as stream:
            np.save(stream, values, allow_pickle=False)


def metadata() -> tuple[dict, np.ndarray]:
    """Return the catalogue and int32 columns id, image_id, category_id, x, y, width, height."""
    data, catalog, boxes = (OUT / name for name in ("data.json", "catalog.json", "boxes.npy"))
    for path in (data, catalog, boxes):
        if path.exists():
            _check(path, path.name)
    with httpx.Client() as client:
        window = _Window(client)
        member = _cached(client, "metadata.bin", 0, METADATA)
        if not data.exists():
            with zipfile.ZipFile(window) as archive:
                window.bind(0, member.read_bytes())
                with (
                    _stage(data) as part,
                    archive.open("annotations.json") as src,
                    part.open("wb") as dst,
                ):
                    shutil.copyfileobj(src, dst)
    if not catalog.exists() or not boxes.exists():
        _split(data, catalog, boxes)
    return json.loads(catalog.read_bytes()), np.load(boxes, allow_pickle=False)


def _photo(content: bytes, info: zipfile.ZipInfo, image: dict) -> None:
    if len(content) != info.file_size or zlib.crc32(content) != info.CRC:
        raise ValueError(f"Wrong size or CRC for {info.filename}")
    with Image.open(io.BytesIO(content), formats=["JPEG"]) as photo:
        if photo.size != (image["width"], image["height"]) or photo.width * photo.height > 13_000_000:
            raise ValueError(f"Unexpected dimensions for {info.filename}")
        photo.load()


def acquire(image_ids: list[int]) -> dict[int, Path]:
    """Stage only requested originals. Check cached photos against the same directory and catalogue."""
    if not image_ids:
        return {}
    images = metadata()[0]["images"]
    if any(type(i) is not int or not 0 <= i < len(images) for i in image_ids):
        raise ValueError("Unknown image ID")
    paths = {i: OUT / "photos" / f"{i}.jpeg" for i in image_ids}
    with httpx.Client() as client:
        window = _Window(client)
        with zipfile.ZipFile(window) as archive:
            pending = []
            for i, path in paths.items():
                if images[i]["id"] != i or images[i]["file_name"] != path.name:
                    raise ValueError("Inconsistent image catalogue")
                info = archive.getinfo(path.name)
                if path.exists():
                    if path.stat().st_size != info.file_size:
                        raise ValueError(f"Wrong file size for {path.name}")
                    _photo(path.read_bytes(), info, images[i])
                else:
                    pending.append(i)

            def download(i):
                info = archive.getinfo(paths[i].name)
                # All local headers in this release have ASCII filenames and no extra fields.
                size = 30 + len(info.filename) + info.compress_size
                return _fetch(client, info.header_offset, info.header_offset + size)

            # Only HTTP reads run concurrently. zipfile has one movable window and checks each CRC.
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                for group in batched(pending, WORKERS):
                    for i, raw in zip(group, pool.map(download, group), strict=True):
                        info = archive.getinfo(paths[i].name)
                        window.bind(info.header_offset, raw)
                        content = archive.read(info)
                        _photo(content, info, images[i])
                        with _stage(paths[i]) as part:
                            part.write_bytes(content)
    return paths
