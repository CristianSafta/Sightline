"""Local replay keeps only the recorded Astra fields and verifies every input."""

from copy import deepcopy

import pytest

from scripts.elevation_check import read
from tools.customer.trial import sha
from tools.elevation import replay


def test_reuse_only_astra_fields():
    rows = read("elevation")["rows"]
    expected = replay.recorded(rows)
    assert len(expected) == 150
    assert (
        sum(set(v) == {"visible", "lower", "eyes", "swapped", "same"} for v in expected.values()) == 50
    )
    for row in rows:
        for key in row["methods"].keys() - set(replay.MODES):
            row["methods"][key] = None
        if "audit" in row:
            row["audit"]["localSame"] = None
        row["flags"] = None
    assert replay.recorded(rows) == expected
    with pytest.raises(ValueError, match="Repeated"):
        replay.recorded(rows + [deepcopy(rows[0])])
    with pytest.raises(ValueError, match="Missing"):
        replay.recorded(rows[:-1])


@pytest.mark.parametrize("file", ["read.txt", "1.png"])
def test_both_input_bytes_required(tmp_path, monkeypatch, file):
    folder = tmp_path / "images" / "a"
    folder.mkdir(parents=True)
    (folder / "read.txt").write_bytes(b"prompt")
    (folder / "1.png").write_bytes(b"image")
    records = {"a": {"text": sha(b"prompt"), "png": sha(b"image")}}
    monkeypatch.setattr(replay, "sequence", lambda r: list(r))
    replay.verify_frames(tmp_path, records, ["a"])
    with pytest.raises(ValueError, match="order"):
        replay.verify_frames(tmp_path, records, [])
    (folder / file).write_bytes(b"")
    with pytest.raises(ValueError, match="Changed"):
        replay.verify_frames(tmp_path, records, ["a"])
