"""Offline measurements and replay checks. No full videos, API calls or private sessions."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy

import numpy as np
import pytest

from tools.angles import context, gallery, measure, readings, score, trial


def test_five_second_windows_include_quiet_and_reserve_time():
    for pair, n in zip(measure.FRAMES, (27, 29), strict=True):
        frames = measure.FRAMES[pair]
        starts = measure.starts(pair)
        assert starts[0] == 30 and starts.step == 150 and len(starts) == n
        assert starts[-1] + 188 < frames <= starts[-1] + 338
        assert max(measure.PROPOSE) == 150


def test_band_is_a_quarter_along_the_last_edge():
    points = measure.lip(((0, 0), (12, 0), (12, 20), (0, 20)))
    assert points.tolist() == [[0, 15], [12, 15], [12, 20], [0, 20]]
    with pytest.raises(ValueError):
        measure.patches("P07_P08", 2, True)


def test_same_pixels_but_any_channel():
    zero = np.zeros((1, 5, 3), np.uint8)
    a, b = zero.copy(), zero.copy()
    a[0, :, 0] = [32, 33, 255, 32, 0]
    b[0, :, 1] = [33, 32, 40, 0, 100]
    assert measure.changed(zero, a, b).tolist() == [[False, False, True, False, False]]


def test_peak_uses_differences_inside_window_only():
    changes = np.zeros((182, 3), np.int64)
    changes[29] = [0, 0, 10000]
    changes[180] = [0, 0, 10000]
    changes[165:180, 1] = 1
    changes[30:44, 0] = 1
    assert measure.moving_peak(changes[30:180]).tolist() == [14, 15, 0]
    with pytest.raises(ValueError):
        measure.moving_peak(changes[30:181])


def test_clock_hypothesis_requires_the_same_pixels():
    n = {i + d: np.zeros((1, 6, 3), np.uint8) for i in measure.ENDPOINTS for d in measure.SHIFT}
    for key in n:
        if key > 100:
            n[key][0, :2, :] = 255
    n[172][0, 1, :] = 0
    m = np.repeat(np.eye(3, dtype=bool), 2, axis=1).reshape(3, 1, 6)
    result = measure.k2_measure(n, m, 0)
    assert result == dict(nominal=[1, 0, 0], stable=[0.5, 0, 0])


def test_lag_sign():
    signal = np.random.default_rng(12).normal(size=801)
    result = measure.lag(signal, np.roll(signal, -5))
    assert result["whole"]["offset"] == -5
    assert {r["offset"] for r in result["thirds"]} == {-5}


def test_later_sensor_remains_sealed_until_reveal():
    with pytest.raises(ValueError, match="sealed"):
        measure.decode(trial.SOURCES["P17_P18", 2])


def test_guide_does_not_cover_the_shelf():
    for camera in (1, 2):
        x, y, w, h = measure.clip_geometry(camera)[0]
        full = np.full((1080, 1920, 3), 157, np.uint8)
        image = measure.crop(full, measure.clip_geometry(camera))
        guide = trial.guide("P17_P18", camera)
        panel = trial.beside(image, guide)
        assert panel.shape == (h, w * 2 + 8, 3)
        assert np.array_equal(panel[:, :w], image)
        assert np.all(panel[:, w : w + 8] == 0)
        assert np.any(image == 157) and np.any(image == 0)


def test_strict_answer_formats():
    parse = readings.parse
    assert parse("single", "SNW\n") == "SNW"
    assert parse("together", "UUS") == "UUS"
    for r in ["SU", "SNX", "NNNW", None, "uus", "My choice SNW"]:
        assert parse("single", r) is None
    assert parse("request", '{"row":3,"priority":0}') == dict(row=3, priority=0)
    for r in [
        '{"row":0,"priority":50}',
        '{"row":true,"priority":1}',
        '{"row":1,"priority":1.0}',
        '{"row":2,"priority":101}',
        '{"row":2,"row":2,"priority":5}',
        None,
        "{}",
    ]:
        assert parse("request", r) is None


@pytest.mark.parametrize(
    ("codes", "result"),
    [
        ("SNN", "new"),
        ("UNN", "new"),
        ("WNN", "waiting"),
        ("NNN", "duplicate"),
        ("SWW", "unresolved"),
        ("SNU", "unresolved"),
        ("UNS", "unresolved"),
        ("SSS", "unchanged"),
        ("?NN", "invalid"),
    ],
)
def test_credit(codes, result):
    assert score.judgment(*codes) == result


def test_backstop_and_budget():
    rows = [
        dict(
            t=i * 5 + 6,
            pair="P07_P08",
            check=True,
            choices=dict.fromkeys(score.RULES, 2),
            scores=dict(astra=90 if i < 7 else 10),
            qualifies=[2] if i % 2 else [],
        )
        for i in range(14)
    ]
    selected, ties = score.rank(rows, "astra")
    assert len(selected) == 10 and len({r["t"] for r in selected}) == 10
    assert ties["minimum"] == 3 and ties["maximum"] == 6
    again, _ = score.rank(list(reversed(rows)), "astra")
    assert selected == again
    fixed, _ = score.rank(rows, "fixed")
    assert [r["t"] for r in fixed] == [6 + 5 * int((i + 0.5) * 1.4) for i in range(10)]
    assert score.describe([], "astra")["perTen"] is None


def test_request_freeze():
    source = readings.locked_choices()
    rows = source["windows"]
    assert Counter(r["pair"] for r in rows) == {"P07_P08": 27, "P17_P18": 29}
    assert all(r["astra"] is not None for r in rows)
    checks = [r for r in rows if r["check"]]
    assert len(checks) == 40
    assert sum(r["astra"]["row"] == r["choices"]["motion"] for r in checks) == 37
    altered = deepcopy(rows)
    altered[-1]["request"]["png"].reverse()
    with pytest.raises(ValueError):
        readings.packets(altered, "request", trial.prompts()["request"])


def test_checked_media_and_audit():
    records = gallery.verify()
    report = score.verify()
    rows = report["rows"]
    assert len(records["frames"]) == 28
    assert report["winners"] == []
    assert [r["all"]["eligible"] for r in report["runs"].values()] == [1, 2]
    assert [r["triggered"]["eligible"] for r in report["runs"].values()] == [1, 1]
    assert context.contested(rows) == [
        ("P07_P08", 51, 3),
        ("P17_P18", 36, 1),
        ("P17_P18", 146, 3),
        ("P07_P08", 16, 1),
        ("P17_P18", 16, 3),
        ("P17_P18", 66, 1),
    ]
    for run in report["runs"].values():
        methods = run["methods"]
        assert [methods[r]["new"] for r in score.RULES] == [1, 1, 1, 0]
        for method in methods.values():
            assert sum(method[x] for x in score.CLASSES) == method["checks"]
            assert method["budget"]["minimum"] == method["budget"]["maximum"]
    assert sum(x >= 0.1 for r in records["comparison"] for x in r["intersection"]) == 29
    sleeve = next(r for r in records["comparison"] if r["pair"] == "P07_P08" and r["t"] == 51)
    assert round(100 * sleeve["original"][2], 2) == 11.3
    assert round(100 * sleeve["earlier"][2], 2) == 0.20


def test_paired_reader_was_permissive():
    rows = score.verify()["rows"]
    cells = [(r["k1"][i], r["k2"][i], r["both"][i]) for r in rows for i in range(3)]
    assert sum(a == b for a, b, _ in cells) == 150
    assert sum(c == "N" for _, _, c in cells) == 33
    assert all(c == "N" for a, b, c in cells if a == "N" or b == "N")
    assert sum(c == "N" and "N" not in (a, b) for a, b, c in cells) == 8


def test_changed_reference_is_separate_from_original():
    t = 30
    state = {t + d + s: np.zeros((1, 1, 3), np.uint8) for d in (-15, 0, 150, 180) for s in measure.SHIFT}
    for s in measure.SHIFT:
        state[t + s][:] = 255
    readings_ = gallery.openings(state, np.ones((1, 1, 1), bool), t)
    assert readings_ == dict(original=[1], earlier=[0], intersection=[0])
