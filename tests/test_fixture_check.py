import json
import math
import re
from itertools import combinations
from pathlib import Path
from statistics import median

import pytest

from scripts.fixture_check import ROOT, verify
from tools.fixtures.reproduce import valid_suffix

PUBLISHED = ROOT / "docs/fixtures.json"


def test_offline_replay():
    summary = verify()
    assert (summary["views"], summary["boxes"], summary["comparisons"]) == (12, 524, 66)
    groups = summary["by_sticker"]
    assert [groups[k]["pairs"] for k in ("same", "different", "unreadable")] == [3, 42, 21]
    assert groups["same"]["raw_nearest"] == 36
    assert groups["same"]["projected_nearest"] == groups["same"]["shared"] == 129
    assert groups["different"]["all_shared_labels_equal"] == 13
    assert groups["different"]["projected_nearest"] == groups["different"]["shared"] == 1785


def test_anonymous_coverage_and_controls():
    data = json.loads(PUBLISHED.read_bytes())
    views = data["views"]
    numbered = {s for row in data["rows"] for s in row}
    assert len(numbered) == 53
    assert data["never_annotated"] == [13, 22, 30, 36, 37, 38, 39]
    assert [v["sticker"] for v in views.values()] == [
        "A",
        "B",
        "B",
        "C",
        None,
        "D",
        "E",
        "E",
        "D",
        None,
        "F",
        "G",
    ]
    assert {k: v["chassis"] for k, v in views.items() if v["chassis"]} == {
        "V06": "M1",
        "V07": "M2",
        "V09": "M1",
        "V12": "M3",
    }
    for view in views.values():
        assert set(view) == {"sticker", "chassis", "unannotated", "boxes"}
        annotated = {b["slot"] for b in view["boxes"]}
        assert len(annotated) == len(view["boxes"])
        assert sorted(numbered - annotated) == view["unannotated"]
        for box in view["boxes"]:
            assert set(box) == {"slot", "label", "x", "y"}
            assert re.fullmatch(r"P[0-9]{2}", box["label"])
            assert 0 < box["x"] < 1 and 0 < box["y"] < 1
    pairs = {tuple(p["views"]): p for p in data["comparisons"]}
    repeat = pairs["V06", "V09"]
    other = pairs["V09", "V12"]
    assert repeat["sticker"] == "same" and repeat["only_second"] == [44]
    assert other["sticker"] == "different" and not (other["only_first"] or other["only_second"])
    assert not (repeat["different_labels"] or other["different_labels"])
    assert repeat["shared"] == 43 and other["shared"] == 44
    assert pairs["V05", "V10"]["sticker"] == "unreadable"


def test_plotted_coordinates_reproduce_every_pair():
    data = json.loads(PUBLISHED.read_bytes())
    w, h = data["size"]
    views = {view: {b["slot"]: b for b in info["boxes"]} for view, info in data["views"].items()}
    pairs = data["comparisons"]
    assert [tuple(p["views"]) for p in pairs] == list(combinations(views, 2))
    for pair in pairs:
        a, b = pair["views"]
        first, second = views[a], views[b]
        shared = sorted(first.keys() & second.keys())
        assert len(shared) == pair["shared"]
        assert sorted(first.keys() - second.keys()) == pair["only_first"]
        assert sorted(second.keys() - first.keys()) == pair["only_second"]
        assert [s for s in shared if first[s]["label"] != second[s]["label"]] == pair["different_labels"]
        assert [s for s, _, _ in pair["projected"]] == shared
        assert all(0 < x < 1 and 0 < y < 1 for _, x, y in pair["projected"])
        before = {s: (first[s]["x"] * w, first[s]["y"] * h) for s in shared}
        after = {s: (x * w, y * h) for s, x, y in pair["projected"]}
        target = {s: (b["x"] * w, b["y"] * h) for s, b in second.items()}
        for mode, points in (("raw", before), ("projected", after)):
            misses, errors = [], []
            for slot, point in points.items():
                distances = {s: math.dist(point, xy) for s, xy in target.items()}
                if min(distances, key=distances.get) != slot:
                    misses.append(slot)
                errors.append(distances[slot])
            assert misses == pair[mode + "_misses"]
            assert len(shared) - len(misses) == pair[mode + "_nearest"]
            # 0.05 px median rounding plus 0.0029 px maximum display quantization.
            assert abs(median(errors) - pair[mode + "_median_px"]) < 0.053


@pytest.mark.parametrize("name", ["manifest.json", "measurements.json", "fixtures.json"])
def test_changed_inputs_or_report_fail(monkeypatch, name):
    read = Path.read_bytes

    def altered(path):
        raw = read(path)
        if path.name == name:
            return (
                raw.replace(b'"shared": 43', b'"shared": 42') if name == "fixtures.json" else raw + b" "
            )
        return raw

    monkeypatch.setattr(Path, "read_bytes", altered)
    with pytest.raises(ValueError, match="Changed fixture"):
        verify()


def test_original_file_checked_before_decode(tmp_path):
    manifest = json.loads((ROOT / "tools/fixtures/manifest.json").read_bytes())
    stem = manifest["inputs"]["V01"]["stem"]
    with pytest.raises(ValueError, match="Cannot read V01 jpg"):
        verify(originals=tmp_path)
    (tmp_path / f"{stem}.jpg").write_bytes(b"invalid")
    with pytest.raises(ValueError, match="Changed original V01 jpg"):
        verify(originals=tmp_path)


def test_check_digit_and_suffix_shape():
    assert valid_suffix("12345670")
    assert not valid_suffix("12345671")
    assert not valid_suffix("123")
    assert not valid_suffix("1234567a")
