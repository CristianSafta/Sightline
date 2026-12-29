"""Offline transport and integrity checks for the fixed four-video sample."""

import hashlib
import io
import json
import zlib
from dataclasses import replace
from types import SimpleNamespace

import pytest

from tools.angles import source

DATA = b"\x00\x00\x00\x18ftypisom12345678"


def response(request, content=None, *, status=206, interval=None, encoding="identity"):
    requested = request.get_header("Range").removeprefix("bytes=")
    lo, hi = map(int, requested.split("-"))
    reply = io.BytesIO(DATA[lo - 161 : hi - 160] if content is None else content)
    reply.status = status
    reply.headers = {
        "Content-Range": f"bytes {interval or requested}/{source.ARCHIVES['P07_P08'][0]}",
        "Content-Encoding": encoding,
    }
    return reply


@pytest.fixture
def fixture(monkeypatch, tmp_path):
    item = replace(
        source.MEMBERS[0],
        last=160 + len(DATA),
        sha256=hashlib.sha256(DATA).hexdigest(),
        crc=zlib.crc32(DATA),
    )
    calls = []

    def serve(request, timeout):
        assert timeout > 0 and request.get_header("Accept-encoding") == "identity"
        assert request.full_url == "https://zenodo.org/api/records/7895500/files/P07_P08.zip/content"
        calls.append(request.get_header("Range"))
        return response(request)

    opener = SimpleNamespace(open=serve)
    monkeypatch.setattr(source, "MEMBERS", (item,))
    monkeypatch.setattr(source, "OUT", tmp_path)
    monkeypatch.setattr(source, "CHUNK", 9)
    monkeypatch.setattr(source.urllib.request, "build_opener", lambda *_: opener)
    monkeypatch.setattr(source.time, "sleep", lambda _: None)
    return item, calls, opener


def test_pinned_members():
    assert [(m.pair, m.camera) for m in source.MEMBERS] == [
        (pair, camera) for pair in ("P07_P08", "P17_P18") for camera in (1, 2)
    ]
    assert sum(m.size for m in source.MEMBERS) == 290_198_328 < source.LIMIT
    for m in source.MEMBERS:
        assert 0 <= m.first < m.last < source.ARCHIVES[m.pair][0]
        assert len(bytes.fromhex(m.sha256)) == 32
        assert (
            m.metadata()["archive_member"]
            == f"{m.pair}/Kinect_{m.camera}/{m.pair}_multiple_shelving.mp4"
        )


def test_inclusive_ranges_and_offline_replay(fixture):
    item, calls, _ = fixture
    source.acquire()
    assert calls == ["bytes=161-169", "bytes=170-178", "bytes=179-180"]
    assert item.path.read_bytes() == DATA
    assert json.loads((source.OUT / "downloads.json").read_bytes())["files"] == [item.metadata()]
    calls.clear()
    source.acquire()
    assert not calls
    item.path.write_bytes(DATA[:-1] + b"!")
    with pytest.raises(ValueError, match="CRC32"):
        source.acquire()
    assert not calls


def test_interrupted_transfer_resumes_exactly(fixture):
    item, calls, opener = fixture

    def serve(request, timeout):
        calls.append(request.get_header("Range"))
        if len(calls) == 1:
            return response(request, DATA[:3])
        if len(calls) == 2:
            raise TimeoutError
        return response(request)

    opener.open = serve
    assert source._range(opener, item, 161, 169) == DATA[:9]
    assert calls == ["bytes=161-169", "bytes=164-169", "bytes=164-169"]


@pytest.mark.parametrize("lo,hi", [(160, 161), (180, 181), (161, 170), (162, 161)])
def test_rejects_out_of_bounds_before_request(fixture, lo, hi):
    item, calls, opener = fixture
    with pytest.raises(ValueError, match="Outside"):
        source._range(opener, item, lo, hi)
    assert not calls


@pytest.mark.parametrize("change", [{"status": 200}, {"interval": "0-8"}, {"encoding": "gzip"}])
def test_reject_response_before_body(fixture, change):
    item, _, opener = fixture

    def serve(request, timeout):
        reply = response(request, **change)
        reply.read = lambda *_: pytest.fail("Read a disallowed response body")
        return reply

    opener.open = serve
    with pytest.raises(ValueError, match="exact"):
        source.acquire()
    assert not item.path.exists() and not list(source.OUT.rglob("*.partial"))


@pytest.mark.parametrize("content,error", [(b"", OSError), (DATA, ValueError)])
def test_reject_empty_or_oversized_reply(fixture, content, error):
    item, _, opener = fixture
    opener.open = lambda req, timeout: response(req, content)
    with pytest.raises(error):
        source.acquire()
    assert not item.path.exists() and not list(source.OUT.rglob("*.partial"))


@pytest.mark.parametrize("change,error", [({"crc": 0}, "CRC32"), ({"sha256": "0" * 64}, "SHA-256")])
def test_reject_bad_checksums_before_publish(fixture, change, error):
    item, _, opener = fixture
    with pytest.raises(ValueError, match=error):
        source._download(opener, replace(item, **change))
    assert not item.path.exists() and not list(source.OUT.rglob("*.partial"))


def test_fixed_budget(fixture, monkeypatch):
    _, calls, _ = fixture
    monkeypatch.setattr(source, "LIMIT", 10)
    with pytest.raises(ValueError, match="budget"):
        source.acquire()
    assert not calls
