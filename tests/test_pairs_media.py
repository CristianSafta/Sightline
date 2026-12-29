"""Checks for the small offline comparison without an encode or browser install."""

import io

import av
import pytest

from scripts import pairs, pairs_media


def test_both_columns_keep_their_margins():
    data = pairs.facts()
    panels = data["examples"]
    assert data["count"] == 168 and data["fps"] == 24
    assert [x["choice"] for x in panels] == ["AAR", "ABR", "BBR", "BAR"]
    assert all(len(x["shots"]) == 5 for x in panels)
    assert all(x["shots"][0]["eye"] and x["shots"][0]["point"] for x in panels)
    assert all(s["eye"] is s["point"] is None for x in panels for s in x["shots"][1:])
    for i in (0, 2):
        assert panels[i]["shots"][0] == panels[i + 1]["shots"][0]
        assert panels[i]["shots"][1:] == panels[3 - i]["shots"][1:]


def test_changed_movie_cannot_pass_the_input_check(tmp_path, monkeypatch):
    original = pairs_media.INPUT
    monkeypatch.setattr(pairs_media, "INPUT", tmp_path)
    (tmp_path / "films.json").write_bytes((original / "films.json").read_bytes())
    (tmp_path / "visit-A-reachA.mp4").write_bytes(b"altered")
    with pytest.raises(ValueError, match="Changed visit"):
        next(pairs_media.sources())


def test_clock_requires_the_correct_tile_size():
    data = next(pairs_media.sources())
    with av.open(io.BytesIO(data)) as movie:
        with pytest.raises(ValueError, match="frame size"):
            next(pairs_media.timeline(movie, 704, 396))
    with av.open(io.BytesIO(data)) as movie:
        frame = next(pairs_media.timeline(movie, 1280, 720))
        y, u, v = pairs_media.planes(frame)
        assert y.shape == (720, 1280) and u.shape == v.shape == (360, 640)


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (b"", "Single clock"),
        (b' src="data:video/mp4;base64,AA==" ' * 2, "Single clock"),
        (b"x" * 4_000_000, "limit"),
    ],
)
def test_preview_constraints(payload, reason):
    with pytest.raises(ValueError, match=reason):
        pairs.verify(payload)
