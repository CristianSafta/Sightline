"""Acquire just the four preselected RGB members of Zenodo 7895500. See SOURCES.md."""

from __future__ import annotations

import hashlib
import json
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from http.client import IncompleteRead
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / ".local" / "second-view"
RECORD = "https://zenodo.org/api/records/7895500"
ARCHIVES = {
    # Size and MD5 of the entire ZIP as published. Only member CRC and SHA-256 are checked.
    "P07_P08": (4_268_176_649, "0994f8a84190985fe6e038f98b8d8224"),
    "P17_P18": (5_206_400_705, "eed5bb6e7fb75c31e988ec9ee1cbf864"),
}
CHUNK = 8 * 1024**2
LIMIT = 425_000_000


@dataclass(frozen=True)
class Member:
    pair: str
    camera: int
    first: int
    last: int  # Inclusive, after the 76-byte ZIP local header
    crc: int
    sha256: str

    @property
    def path(self) -> Path:
        return OUT / self.pair / f"k{self.camera}.mp4"

    @property
    def url(self) -> str:
        return f"{RECORD}/files/{self.pair}.zip/content"

    @property
    def size(self) -> int:
        return self.last - self.first + 1

    def metadata(self) -> dict:
        size, md5 = ARCHIVES[self.pair]
        return {
            "pair": self.pair,
            "camera": self.camera,
            "source": self.url,
            "archive_bytes": size,
            "published_archive_md5": md5,
            "archive_member": f"{self.pair}/Kinect_{self.camera}/{self.pair}_multiple_shelving.mp4",
            "range_inclusive": [self.first, self.last],
            "bytes": self.size,
            "crc32": f"{self.crc:08x}",
            "sha256": self.sha256,
            "local": self.path.relative_to(OUT).as_posix(),
        }


MEMBERS = (
    Member(
        "P07_P08",
        1,
        161,
        64_677_557,
        0x89E712DF,
        "5a949665871ef598fe080471f5845b55373d13cd67d01273128729a73c147f6f",
    ),
    Member(
        "P07_P08",
        2,
        2_290_752_051,
        2_365_269_211,
        0xCB68640E,
        "d29c063f50e5114c9cccc09dae3a3fa3fc76143a9422dcc0b3dd09067898bdd4",
    ),
    Member(
        "P17_P18",
        1,
        161,
        69_778_094,
        0xBFCADA5B,
        "f1278e80418bf76a5cf481484b1d4a24cf9f08db80031463b140e2f0826eb3c1",
    ),
    Member(
        "P17_P18",
        2,
        2_768_408_480,
        2_849_634_315,
        0xBB0D286B,
        "b67201e83d69165dcf7889368953cff5afc6f8c3ea07e598d4a20972ecd52cda",
    ),
)


class _Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _range(opener, member: Member, start: int, end: int) -> bytes:
    """Read an inclusive interval. Resume interrupted replies at the first missing byte."""
    total = ARCHIVES[member.pair][0]
    if not (0 <= member.first <= start <= end <= member.last < total and end - start < CHUNK):
        raise ValueError("Outside the selected member or chunk size")
    result = bytearray()
    for attempt in range(4):
        pos = start + len(result)
        request = urllib.request.Request(
            member.url, headers={"Range": f"bytes={pos}-{end}", "Accept-Encoding": "identity"}
        )
        try:
            with opener.open(request, timeout=90) as response:
                if (
                    response.status != 206
                    or response.headers.get("Content-Range") != f"bytes {pos}-{end}/{total}"
                    or response.headers.get("Content-Encoding", "identity") != "identity"
                ):
                    raise ValueError("Expected the exact unencoded archive range")
                while block := response.read(min(65_536, end - start + 2 - len(result))):
                    result.extend(block)
                    if len(result) > end - start + 1:
                        raise ValueError("Oversized archive range")
            if len(result) == end - start + 1:
                return bytes(result)
            raise OSError("Truncated archive range")
        except (OSError, IncompleteRead) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                exc.close()
                if exc.code not in {408, 429, 500, 502, 503, 504}:
                    raise
            if attempt == 3 or len(result) == end - start + 1:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("Retry limit exceeded")


def verify(member: Member, path: Path) -> None:
    """Check both the source's ZIP checksum and our independent replay pin."""
    if path.stat().st_size != member.size:
        raise ValueError(f"Wrong length for {path}")
    crc = 0
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        if stream.read(8)[4:] != b"ftyp":
            raise ValueError(f"Missing MP4 signature for {path}")
        stream.seek(0)
        while block := stream.read(1024**2):
            crc = zlib.crc32(block, crc)
            digest.update(block)
    if crc != member.crc:
        raise ValueError(f"Wrong ZIP CRC32 for {path}")
    if digest.hexdigest() != member.sha256:
        raise ValueError(f"Wrong SHA-256 for {path}")


def _download(opener, member: Member) -> None:
    path = member.path
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".partial", delete=False) as tmp:
        part = Path(tmp.name)
    try:
        with part.open("wb") as stream:
            for start in range(member.first, member.last + 1, CHUNK):
                end = min(start + CHUNK - 1, member.last)
                stream.write(_range(opener, member, start, end))
        verify(member, part)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def acquire() -> None:
    if len(MEMBERS) > 4 or sum(m.size for m in MEMBERS) > LIMIT:
        raise ValueError("Exceeds the four-video or byte budget")
    opener = urllib.request.build_opener(_Direct())
    for member in MEMBERS:
        if member.path.exists():
            verify(member, member.path)
        else:
            _download(opener, member)
        print(f"Verified {member.path.relative_to(OUT)} ({member.size:,} bytes)", flush=True)
    manifest = {
        "record": RECORD,
        "doi": "10.5281/zenodo.7895500",
        "authors": ["Alap Kshirsagar", "Raphael Fortuna", "Zhiming Xie", "Guy Hoffman"],
        "title": "Multi-sensor Dataset of Multiple Sequential Human-to-Human Object Handovers "
        "in Shelving and Un-shelving Tasks",
        "published": "2023-05-06",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "modifications": "Original RGB MP4 members extracted unchanged.",
        "files": [m.metadata() for m in MEMBERS],
    }
    (OUT / "downloads.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    acquire()
