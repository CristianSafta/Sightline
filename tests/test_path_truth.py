"""The can reference must stay independent of any image-based tracker."""

import pytest

from tools.scene.transfer import path_truth as truth


def test_all_four_films_and_physical_events():
    data = truth.verify()
    assert truth.encode(data) == (truth.ROOT / "docs/can-path.json").read_bytes().replace(b"\r\n", b"\n")
    assert list(data["routes"]) == ["AA", "AB", "BA", "BB"]
    heights = {"A": 1432, "B": 1242}
    for route, indices in data["routes"].items():
        rows = [data["frames"][j] for j in indices]
        start, end = route
        assert len(rows) == 133
        assert [r["seat"] for r in rows] == 36 * [start] + 61 * [None] + 36 * [end]
        assert [i for i, r in enumerate(rows) if r["clear"]] == list(range(52, 81))
        assert [i for i, r in enumerate(rows) if r["pull_mm"] == 140] == list(range(56, 77))
        assert rows[0]["z_mm"] == heights[start] and rows[-1]["z_mm"] == heights[end]
        assert rows[56]["z_mm"] == heights[start] + 6.5 and rows[76]["z_mm"] == heights[end] + 6.5
        assert rows[66]["z_mm"] == (heights[start] + heights[end]) / 2 + 6.5
        if start == end:
            assert rows == rows[::-1]
            assert rows[56:77] == 21 * [rows[56]]


def test_partial_pull_and_full_body_centre_during_occlusion():
    frames = truth.load(truth.ROOT / "docs/can-path.json")["frames"]
    assert frames[32]["xy"] == frames[0]["xy"] == [785.675, 278.675]
    assert frames[32]["visible"] < 0.5 < frames[0]["visible"]
    assert frames[40]["seat"] is None and frames[40]["pull_mm"] == 0
    assert frames[48]["pull_mm"] == 70 and not frames[48]["clear"]
    assert frames[52]["pull_mm"] == 125.508 and frames[52]["clear"]
    assert frames[66]["xy"] == [696.66, 368.67]
    assert frames[66]["samples"] == [211, 443]
    assert frames[66]["visible"] == pytest.approx(211 / 443, abs=0.0000005)


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("seat", "A", "physical state"),
        ("clear", True, "physical state"),
        ("pull_mm", 114.8, "physical state"),
        ("z_mm", 1432, "physical state"),
        ("xy", [713.49, 281.71], "projection"),
        ("visible", 0.51, "visibility"),
        ("samples", [53, 0], "visibility"),
    ],
)
def test_semantic_check_catches_changes_between_anchors(key, value, reason):
    data = truth.load(truth.ROOT / "docs/can-path.json")
    data["frames"][51][key] = value
    with pytest.raises(ValueError, match=f"{reason} at frame 51"):
        truth.check(data, truth.load(truth.ROOT / "docs/can-films.json"))


def test_mapping_must_match_sampled_motion():
    data = truth.load(truth.ROOT / "docs/can-path.json")
    data["routes"]["BB"][66] = 66
    with pytest.raises(ValueError, match="route mapping"):
        truth.check(data, truth.load(truth.ROOT / "docs/can-films.json"))


def test_digest_checks_reject_changed_inputs(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    for filename, why in [("can-path.json", "reference"), ("can-films.json", "film manifest")]:
        raw = (truth.ROOT / "docs" / filename).read_bytes()
        (docs / filename).write_bytes(raw + b" ")
        with pytest.raises(ValueError, match=why):
            truth.verify(tmp_path)
        (docs / filename).write_bytes(raw)
    movies = tmp_path / "demo/transfer"
    movies.mkdir(parents=True)
    (movies / "route-AA.mp4").write_bytes(b"truncated")
    with pytest.raises(ValueError, match="movie AA"):
        truth.verify(tmp_path)
