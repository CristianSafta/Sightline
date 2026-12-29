from pathlib import Path

import pytest
from pydantic import ValidationError

from sightline.contracts import Analysis, AnalysisError, Clip, Layout, Observation
from sightline.geometry import shelf_point, zone_at, zone_polygons
from sightline.metrics import summarize

GRID = [(0.1, 0.1), (0.8, 0.15), (1, 0.95), (0.4, 0.8)]
HEAD = (0, 0, 0.2, 0.2)


def test_geometry():
    for rows in range(1, 5):
        for cols in range(1, 5):
            layout = Layout(corners=GRID, head=HEAD, rows=rows, cols=cols)
            assert zone_at(layout, 0, 0.5) == "off"
            assert zone_at(layout, *GRID[2]) == layout.zones[-1]
            polygons = zone_polygons(layout)
            assert list(polygons) == layout.zones
            for i, zone in enumerate(layout.zones):
                r, c = divmod(i, cols)
                for d in (0.01, 0.5, 0.99):
                    point = shelf_point(layout, (c + d) / cols, (r + d) / rows)
                    assert zone_at(layout, *point) == zone
    with pytest.raises(ValidationError):
        Layout(corners=list(reversed(GRID)), head=HEAD)
    with pytest.raises(ValidationError):
        Layout(corners=GRID, head=[0.1, 0.1, 0.1, 0.3])


def test_unknown_is_neither_off_nor_correct():
    clip = Clip(Path("test"), 1111, Layout(corners=GRID, head=HEAD))
    assert clip.times_ms() == [250, 750, 1055]
    stats = summarize(clip, ["unknown"] * 3, ["off", "A2", "unknown"])
    assert stats["coverage"] == 0 and stats["accuracy"] is None
    assert stats["answered"] == 0 and stats["false_shelf"] == 0
    assert stats["durations"]["unknown"] == 1111
    result = summarize(clip, ["A1", "off", "A1"], ["off", "A2", "unknown"])
    assert result["false_shelf"] == 1 and result["coverage"] == 1
    assert sum(result["durations"].values()) == 1111
    assert result["accuracy"] == 0


def test_spatial_resolution_uses_the_same_windows_and_keeps_abstentions():
    clip = Clip(Path("test"), 2210, Layout(corners=GRID, head=HEAD))
    metrics = summarize(clip, ["A2", "B1", "unknown", "off", "A2"], ["A1", "A1", "B1", "off", "off"])
    assert metrics["resolution"] == {"exact": 1, "row": 2, "column": 2, "bay": 3}
    assert metrics["answered"] == 4
    assert metrics["predicted_ms"]["A2"] == 710
    assert metrics["reference_ms"]["off"] == 710
    assert metrics["matched_ms"] == 500
    assert metrics["scorable_ms"] == 2210


def test_reject_bad_output():
    clip = Clip(Path("test"), 500, Layout(corners=GRID, head=HEAD))
    for end, zone in [(499, "A2"), (500, "D2")]:
        with pytest.raises(AnalysisError):
            Analysis(
                model="test",
                version="test",
                observations=[Observation(start_ms=0, end_ms=end, zone=zone, reason="test")],
            ).check(clip)
