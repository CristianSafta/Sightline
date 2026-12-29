"""Exercise the independent photo counter with only the five public files."""

import json
import subprocess
import sys
from shutil import copyfile

import pytest

from scripts.photo_recount import ROOT, verify


@pytest.fixture
def archive(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    for name in (
        "referent.json",
        "referent-stress.json",
        "referent-sensitivity.json",
        "referent-protocol.md",
        "referent-stress-protocol.md",
    ):
        copyfile(ROOT / "docs" / name, docs / name)
    return tmp_path


def test_recount_without_site_packages(archive):
    scripts = archive / "scripts"
    scripts.mkdir()
    copyfile(ROOT / "scripts/photo_recount.py", scripts / "photo_recount.py")
    output = subprocess.check_output(
        [sys.executable, "-B", "-S", "-m", "scripts.photo_recount"], cwd=archive
    )
    result = verify(archive)
    assert json.loads(output) == result
    assert result["audited"] == result["presentations"] == 396
    photo, detail, trimmed = (result[key] for key in ("photo", "face_detail", "without_protected"))
    assert [row["pairs"] for row in (photo, detail, trimmed)] == [36, 18, 17]
    assert photo["solved"] == dict(photo=30, close=33, examples=36)
    assert photo["examples_vs_close"] == dict(both=33, gained=3, lost=0, neither=0)
    assert detail["solved"] == dict(native=14, half=13, quarter=1, eyes=0, lower=16)
    assert trimmed["solved"] == dict(native=13, half=13, quarter=1, eyes=0, lower=15)
    for row, losses in ((detail, 16), (trimmed, 15)):
        assert row["eyes_vs_lower"] == dict(both=0, gained=0, lost=losses, neither=2)
        assert row["quarter_vs_native"] == dict(both=1, gained=0, lost=losses - 3, neither=4)


@pytest.mark.parametrize(
    ("suffix", "field", "replacement", "error"),
    [
        ("", "readings.0.audited", False, "first reply"),
        ("", "readings.0.raw", "B", "answer table"),
        ("-stress", "answers.native.02BB", "U", "answer table"),
        ("-stress", "readings.0.mode", "quarter", "case coverage"),
        ("", "readings.1.text", "0" * 64, "prompt hash"),
        ("-stress", "readings.0.png", "0" * 64, "packet"),
        ("", "sample.settings.01.refs.A", 2057, "example IDs"),
        ("", "sample.settings.01.ids.AB", 2060, "directed labels"),
        ("-stress", "sample.settings.01.ids", {"BA": 2059, "BB": 2058}, "reused setting"),
        ("-stress", "sample.settings.04.spacing", 3, "cell 04"),
        ("-stress", "sample.settings.13.protected", [], "protected tiles"),
        ("-stress", "sample.settings.13.lower.0", 328, "masks"),
        ("", "summary.close.views.front.eyes.tracks", 12, "close summary"),
        ("", "examples_vs_close.differences.03", 1, "examples_vs_close"),
        ("-stress", "summary.half.labels.09", "tracks", "half summary"),
        ("-stress", "comparisons.eyes_vs_lower.pictures.hit.unclear", 11, "eyes_vs_lower"),
        ("-stress", "without_protected.summary.native.tracks", 14, "native summary"),
        ("-stress", "without_protected.comparisons.quarter_vs_native.lost", 13, "quarter_vs_native"),
        ("-sensitivity", "directions.close_to_examples_by_target.R.UR", 2, "image directions"),
        ("-sensitivity", "nearest.crop.correct", 36, "archive digest"),
    ],
)
def test_mutation_is_detected(archive, suffix, field, replacement, error):
    path = archive / "docs" / f"referent{suffix}.json"
    data = target = json.loads(path.read_bytes())
    *parents, leaf = field.split(".")
    for key in parents:
        target = target[int(key) if isinstance(target, list) else key]
    target[int(leaf) if isinstance(target, list) else leaf] = replacement
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        verify(archive)


@pytest.mark.parametrize("suffix", ["", "-stress"])
def test_order_is_replayed_from_packet_codes(archive, suffix):
    path = archive / "docs" / f"referent{suffix}.json"
    data = json.loads(path.read_bytes())
    data["readings"].reverse()
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="presentation order"):
        verify(archive)


def test_assignment_balance_even_when_directed_labels_match(archive):
    path = archive / "docs/referent-stress.json"
    data = json.loads(path.read_bytes())
    data["sample"]["settings"]["01"].update(head="A", ids={"AA": 2348, "AB": 2349})
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="assignment balance"):
        verify(archive)


def test_condition_order(archive):
    path = archive / "docs/referent-stress.json"
    data = json.loads(path.read_bytes())
    data["answers"] = dict(reversed(data["answers"].items()))
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="condition order"):
        verify(archive)


def test_protocol_hash_ignores_crlf_only(archive):
    path = archive / "docs" / "referent-protocol.md"
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert verify(archive)["presentations"] == 396
    path.write_bytes(path.read_bytes().replace(b"Use A", b"Use B"))
    with pytest.raises(ValueError, match="protocol hash"):
        verify(archive)
