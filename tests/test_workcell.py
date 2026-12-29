import json
import math
import random

import av
import numpy as np
import pytest

from scripts import workcell_check as public
from tools.workcell import timing as t
from tools.workcell.replay import CLIP, REPORT, compact, cursor


def test_public_transfer():
    assert public.verify() == {"moves": 4, "gaze": 501, "timed": {"image": 1, "video": 4}}
    data = json.loads(REPORT.read_bytes())
    assert data["transfer"]["moves"][3]["hands"]["image"][0]["bracket"] == [409, 412]
    for m in data["transfer"]["moves"]:
        assert all(gate["sensitivity"][0] > 0 for gate in m["hands"]["video"])


def test_frame_clock_and_crop():
    with av.open(str(CLIP)) as movie:
        assert len(movie.streams) == 1
        for i, f in enumerate(movie.decode(video=0)):
            assert f.pts * f.time_base * 30 == i
            assert (f.width, f.height) == (256, 168)
        assert i + 1 == 517


def test_changed_overlay_and_unrealistic_timing():
    s = json.loads(REPORT.read_bytes())
    s["overlay"][91][1] = None
    with pytest.raises(ValueError, match="Hand counts"):
        public.audit(s)
    s = json.loads(REPORT.read_bytes())
    s["transfer"]["moves"][1]["hands"]["image"][0]["status"] = "timed"
    with pytest.raises(ValueError, match="Hand times"):
        public.audit(s)


@pytest.mark.parametrize(
    "field", ["docs/workcell.json", "docs/workcell-protocol.md", "demo/workcell/table.mp4"]
)
def test_check_blocks_mutation(tmp_path, field):
    for name in ("docs/workcell.json", "docs/workcell-protocol.md", "demo/workcell/table.mp4"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes((public.ROOT / name).read_bytes() + (b"." if name == field else b""))
    with pytest.raises(ValueError, match="changed"):
        public.verify(tmp_path)


def test_head_angles():
    origin = [1.0, 0, 0, 0, 0, 0, 1]
    seq = np.array(
        [
            origin,
            [1, 0, 0, 0, 0, 0, -1],
            [1, 0, 0, 0, 0, math.sqrt(2), math.sqrt(2)],
            [1, 1, 1, 0, 0, 0, 0],
            [1, 1, float("nan"), 0, 0, 0, 1],
        ]
    )
    assert np.allclose(t.pose_delta(seq, 0), [0, 0, 90, np.nan, np.nan], equal_nan=True)
    with pytest.raises(ValueError, match="Invalid first"):
        t.pose_delta(seq, 3)


def test_hold_time_and_no_gaze():
    assert t.arrival([2] * 8 + [3, 3, -1, 3, 3] + [2] * 6, 3, 2) is None
    assert t.arrival([2] * 8 + [3, 3, 3, 2, 2, -1] + [2] * 6, 3, 2) == 14
    assert t.timing([[230, 200], None, [330, 200]], 0, 3, 1, 292, None) == {
        "status": "timed",
        "bracket": [0, 2],
    }


def test_bracket_follows_last_reversal():
    x = [256, 294, 303, 292, 295, 301, 315, 230, 305]
    both = [[v, 151] for v in x]
    assert t.crossing(both, 0, len(x), 1, 292) == {"status": "timed", "bracket": [3, 4]}
    assert t.crossing(both, 0, 6, 1, 292) == {"status": "no arrival", "bracket": None}
    assert t.crossing(both, 0, len(x), -1, 292) == {"status": "timed", "bracket": [6, 7]}
    assert t.crossing(both, 1, 5, 1, 292) == {"status": "no departure", "bracket": None}


@pytest.mark.parametrize("gap,category", [(6, "timed"), (7, "gap")])
def test_gap_uses_distance_in_frames(gap, category):
    points = [[277, 100]] + [[307, 99]] * (gap - 1) + [[307, 300]]
    assert t.crossing(points, 0, len(points), 1, 292) == {"status": category, "bracket": [0, gap]}


def test_recount_matches_separately_implemented_online_rule():
    rng = random.Random(42)
    for _ in range(300):
        gate = rng.choice(t.GATES)
        direction = rng.choice([-1, 1])
        n = rng.randint(1, 60)
        points = [
            None if rng.random() < 0.2 else [rng.randint(235, 330), rng.randint(96, 311)]
            for _ in range(n)
        ]
        a = t.crossing(points, 0, n, direction, gate)
        assert a == public.recount(0, [compact(p) for p in points], direction, gate)


def test_marker_reads_the_display_not_nearby_numeric_samples():
    image = np.zeros((168, 256, 3), np.uint8)
    image[70:73, 80:85, 1] = 250
    assert cursor(image) is None
    image[73, 80:85, 1] = 250
    image[:10, :10] = [0, 240, 245]
    assert np.allclose(cursor(image), [268, 211.5])
