"""Check the four-picture results directly against screen-side letters."""

import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.turn_check import read_rows, recount
from tools.turn_pairs.report import verify

ROOT = Path(__file__).resolve().parents[1]


def ledger():
    return json.loads((ROOT / "docs/turn-pairs.json").read_bytes())


def direct_counts(blocks, reader):
    counts = Counter()
    pairs = {"25": Counter(), "52": Counter()}
    for row in blocks:
        a, b, c, d = row["answers"][reader]
        earlier, later = ("A", "B") if row["earlierLeft"] else ("B", "A")
        counts["both"] += int(b == later and c == earlier)
        counts["strict"] += int(b == later and c == earlier and a == d == "U")
        counts["correct"] += (b == later) + (c == earlier)
        counts["opposite"] += (b == earlier) + (c == later)
        counts["direction"] += (a in "AB") + (d in "AB")
        counts["controlsWithheld"] += a == d == "U"
        counts["resolved"] += int(b in "AB" and c in "AB")
        for key, x in (("25", b), ("52", c)):
            pairs[key]["A" if x == earlier else "B" if x == later else x] += 1
    counts["gap"] = counts["correct"] + counts["opposite"] - counts["direction"]
    counts["signed"] = counts["correct"] - counts["opposite"]
    return counts, pairs


def test_reverse_the_display_directly_from_the_letters():
    data = ledger()
    summary, intervals = recount(), verify()
    assert sum(4 * len(r["answers"]) for r in data["rows"]) == 984
    for group, readers in [
        ("all", ["visible"]),
        ("detail", ["visible", "eyes", "lower", "quarter", "eighth"]),
    ]:
        blocks = [r for r in data["rows"] if group == "all" or "eyes" in r["answers"]]
        assert len(blocks) == (150 if group == "all" else 24)
        for reader in readers:
            direct, pairs = direct_counts(blocks, reader)
            measured = intervals[group][reader]
            assert set(measured) == set(direct)
            assert {k: v["count"] for k, v in measured.items()} == dict(direct)
            tally = (summary["groups"]["all"] if group == "all" else summary["detail"])[reader]
            assert tally["states"]["both"] == direct["both"]
            assert tally["strict"] == direct["strict"]
            for key, counts in pairs.items():
                assert Counter(tally["byMarker"][key]) == counts


def test_paired_intervals_keep_the_same_denominators():
    report = verify()
    for sample in ("all", "detail"):
        data = report[sample]
        for diff in [k for k in data if "-" in k]:
            first, second = diff.split("-")
            for name, estimate in data[diff].items():
                a, b = data[first][name], data[second][name]
                assert estimate["count"] == a["count"] - b["count"]
                assert estimate["denominator"] == a["denominator"] == b["denominator"]
                assert -2 <= estimate["lower"] <= estimate["upper"] <= 2


def test_changed_byte_rejected_but_windows_line_endings_survive(tmp_path):
    import shutil

    (tmp_path / "docs").mkdir()
    for path in (
        "turn-pairs.json",
        "turn-pairs-protocol.md",
        "turn-calibration.md",
        "turn-calibration.json",
        "elevation-turn.json",
        "elevation-turn-protocol.md",
    ):
        shutil.copyfile(ROOT / "docs" / path, tmp_path / "docs" / path)
    target = tmp_path / "docs/turn-pairs.json"
    target.write_bytes(target.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert read_rows(tmp_path) == read_rows(ROOT)
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(ValueError, match="ledger"):
        read_rows(tmp_path)
