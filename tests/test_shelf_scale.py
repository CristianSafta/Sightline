import json
from hashlib import sha256
from pathlib import Path

import pytest

from scripts import shelf_scale_check as public
from tools.shelf_scale import study

REPORT = public.ROOT / "docs/shelf-scale.json"


def test_public_shelf_scale():
    assert public.verify() == {
        "pictures": 10,
        "readings": 4,
        "plateGrams": {"visit": -111.101, "earlier": -0.241},
    }
    data = json.loads(REPORT.read_bytes())
    visit, earlier = data["cases"].values()
    assert [(c["pair"], c["sequence"]) for c in (visit, earlier)] == [("NY", "OY"), ("NY", "NY")]
    assert [c["scale"]["shelf"] for c in (visit, earlier)] == [-113.391, -0.723]
    assert list(map(public.center, visit["scale"]["grams"])) == [1191.504, 1080.403]


def test_frozen_source_record():
    payload = REPORT.read_bytes().replace(b"\r\n", b"\n")
    assert (
        sha256(payload).hexdigest() == "c2b2d60e6093b76076a7d77da1d56e26672f9f4ead5f625117d842aa784b108e"
    )
    data = json.loads(payload)
    assert data["schema"] == "sightline-shelf-scale/1"
    assert data["source"] == "https://doi.org/10.5281/zenodo.4300738"
    assert data["license"] == "https://creativecommons.org/licenses/by/4.0/"
    assert data["fileHashes"] == study.DIGESTS
    assert data["origin"] == study.ORIGIN == 1587514313
    assert data["crop"] == list(study.BOX) == [1060, 0, 2020, 540]
    assert data["reference"] == {
        "gondola": 3,
        "shelf": 5,
        "plate": 10,
        "name": "Chex Mix Traditional",
        "grams": 110,
    }
    assert public.READINGS == study.READINGS
    for case, (times, short, full, starts) in study.SLOTS.items():
        assert times == [p["ms"] for p in data["cases"][case]["pictures"]]
        assert public.CASES[case] == (times[0], short, full, list(starts))


def substitute(monkeypatch, path, content):
    original = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda p: content if p == path else original(p))


@pytest.mark.parametrize(
    ("keys", "replacement", "message"),
    [
        (("pair",), "OY", "pair answer"),
        (("sequence",), "NY", "sequence answer"),
        (("pictures", 1, "ms"), 9600, "Picture order"),
        (("pictures", 2, "file"), "snack-10000.png", "Picture order"),
        (("scale", "starts"), [4, 9], "Sensor windows"),
        (("scale", "grams", 0), [1] * 119, "120 finite"),
        (("scale", "grams", 0, 0), None, "120 finite"),
        (("scale", "grams", 1), [1100] * 120, "Plate median"),
        (("scale", "delta"), 111.101, "Plate median"),
        (("scale", "changes", 9), -110, "Plate median"),
        (("scale", "changes", 0), 0.5, "Shelf sum"),
        (("scale", "grams", 0, 0), 1192, "Shared window"),
        (("scale", "grams", 1, 0), 1081, "Public scale record changed"),
    ],
)
def test_report_corruption(monkeypatch, keys, replacement, message):
    report = json.loads(REPORT.read_bytes())
    target = report["cases"]["visit"]
    for key in keys[:-1]:
        target = target[key]
    target[keys[-1]] = replacement
    substitute(monkeypatch, REPORT, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
    with pytest.raises(ValueError, match=message):
        public.verify()


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("tools/shelf_scale/readings.json", "Archived readings"),
        ("demo/shelf-scale/snack-09600.png", "Changed snack"),
    ],
)
def test_corrupt_evidence(monkeypatch, name, message):
    path = public.ROOT / name
    substitute(monkeypatch, path, path.read_bytes() + b".")
    with pytest.raises(ValueError, match=message):
        public.verify()


@pytest.mark.parametrize("key", ["credit", "scope", "source", "originSource", "fileHashes", "reference"])
def test_provenance_changes(monkeypatch, key):
    data = REPORT.read_bytes()
    altered = data.replace(f'"{key}":'.encode(), b'"missing":', 1)
    substitute(monkeypatch, REPORT, altered)
    with pytest.raises(ValueError, match="Public scale record changed"):
        public.verify()
