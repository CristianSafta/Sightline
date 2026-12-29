"""Exercise the range reader with a tiny local archive, without accessing ShelfWise."""

import hashlib
import io
import json
import zipfile

import httpx
import numpy as np
import pytest
from PIL import Image

from tools.aisle import source


@pytest.fixture
def dataset(monkeypatch, tmp_path):
    photos, images, rows = {}, [], []
    for i in range(4):
        buf = io.BytesIO()
        Image.new("RGB", (12 + i, 20), (40 * i, 45, 90)).save(buf, format="JPEG")
        photos[i] = buf.getvalue()
        images.append(dict(id=i, file_name=f"{i}.jpeg", width=12 + i, height=20))
        rows.append(dict(id=i, image_id=i, category_id=0, bbox=[-i, 1, 2, 5], segmentation=[]))
    catalog = dict(info={}, licenses=[], images=images, categories=[dict(id=0, name="Test")])
    data = json.dumps(dict(catalog, annotations=rows)).encode()
    boxes = np.array([[i, i, 0, -i, 1, 2, 5] for i in photos], dtype="<i4")
    encoded = io.BytesIO()
    np.save(encoded, boxes, allow_pickle=False)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_BZIP2) as archive:
        archive.writestr("annotations.json", data)
        for i in photos:
            archive.writestr(f"{i}.jpeg", photos[i])
        offsets = [archive.getinfo(f"{i}.jpeg").header_offset for i in photos]
        offsets.append(buf.tell())
    raw = buf.getvalue()
    expected = {
        "central.bin": raw[offsets[-1] :],
        "metadata.bin": raw[: offsets[0]],
        "data.json": data,
        "catalog.json": json.dumps(catalog).encode(),
        "boxes.npy": encoded.getvalue(),
    }
    monkeypatch.setattr(
        source, "SHA256", {k: hashlib.sha256(v).hexdigest() for k, v in expected.items()}
    )
    monkeypatch.setattr(source, "SIZE", len(raw))
    monkeypatch.setattr(source, "CENTRAL", offsets[-1])
    monkeypatch.setattr(source, "METADATA", offsets[0])
    monkeypatch.setattr(source, "ROWS", len(rows))
    monkeypatch.setattr(source, "OUT", tmp_path)
    calls = []

    def serve(request):
        interval = request.headers["range"].removeprefix("bytes=")
        start, last = map(int, interval.split("-"))
        calls.append((start, last + 1))
        return httpx.Response(
            206, headers={"Content-Range": f"bytes {interval}/{len(raw)}"}, content=raw[start : last + 1]
        )

    client = httpx.Client
    monkeypatch.setattr(source.httpx, "Client", lambda: client(transport=httpx.MockTransport(serve)))
    return catalog, boxes, photos, offsets, calls


def test_metadata_and_selected_members(dataset):
    catalog, boxes, photos, offsets, calls = dataset
    m, a = source.metadata()
    assert m == catalog
    np.testing.assert_array_equal(a, boxes, strict=True)
    assert calls == [(source.CENTRAL, source.SIZE), (0, source.METADATA)]
    paths = source.acquire([3, 1, 3])
    assert {i: path.read_bytes() for i, path in paths.items()} == {1: photos[1], 3: photos[3]}
    assert sorted(calls[2:]) == [(offsets[1], offsets[2]), (offsets[3], offsets[4])]
    calls.clear()
    assert source.acquire([1, 3]) == paths
    assert not calls
    assert not list(source.OUT.rglob("*.partial"))


@pytest.mark.parametrize("name", list(source.SHA256))
def test_corrupt_metadata_is_rejected(dataset, name):
    source.metadata()
    (source.OUT / name).write_bytes(b"broken")
    with pytest.raises(ValueError, match="SHA-256"):
        source.metadata()


def test_invalid_ids_and_cached_photo_crc(dataset):
    assert not source.acquire([])
    for i in (-1, 4, True, "../0"):
        with pytest.raises(ValueError, match="ID"):
            source.acquire([i])
    path = source.acquire([1])[1]
    path.write_bytes(b"!" + path.read_bytes()[1:])
    with pytest.raises(ValueError, match="CRC"):
        source.acquire([1])


def test_dimension_mismatch_is_not_published(dataset, monkeypatch):
    catalog, boxes, *_ = dataset
    catalog["images"][0]["height"] += 1
    monkeypatch.setattr(source, "metadata", lambda: (catalog, boxes))
    with pytest.raises(ValueError, match="dimensions"):
        source.acquire([0])
    assert not (source.OUT / "photos/0.jpeg").exists()


def test_resume_truncated_range(monkeypatch):
    monkeypatch.setattr(source.time, "sleep", lambda _: None)
    calls = []

    def serve(request):
        interval = request.headers["range"].removeprefix("bytes=")
        calls.append(interval)
        data = b"bc" if len(calls) == 1 else b"de"
        return httpx.Response(
            206, headers={"Content-Range": f"bytes {interval}/{source.SIZE}"}, content=data
        )

    with httpx.Client(transport=httpx.MockTransport(serve)) as client:
        assert source._fetch(client, 1, 5) == b"bcde"
    assert calls == ["1-4", "3-4"]


@pytest.mark.parametrize("status,interval", [(200, "1-3"), (206, "0-2"), (206, "1-3")])
def test_wrong_or_oversized_reply(monkeypatch, tmp_path, status, interval):
    monkeypatch.setattr(source, "OUT", tmp_path)

    def serve(_request):
        return httpx.Response(
            status, headers={"Content-Range": f"bytes {interval}/{source.SIZE}"}, content=b"abcd"
        )

    with httpx.Client(transport=httpx.MockTransport(serve)) as client, pytest.raises(ValueError):
        source._cached(client, "metadata.bin", 1, 4)
    assert not list(tmp_path.iterdir())
