"""Recompute all real poses including failed observations, and exercise the screen boundaries."""

import pytest

from tools.domain import robot


def test_real_turns():
    data = robot.verify(rerun=True)
    assert data["photos"] == 588
    assert data["solves"] == {"Iterative": 457, "SQPnP": 24}
    assert data["example"]["frames"] == [12, 157]
    assert data["example"]["methods"]["single"]["visual_deg"] == pytest.approx(78.798, abs=0.001)
    assert data["example"]["methods"]["fixed"]["visual_deg"] == pytest.approx(10.396, abs=0.001)
    assert data["example"]["encoder_deg"] == pytest.approx(10.015, abs=0.001)
    attempts = 0
    for panels in data["panels"].values():
        for panel in panels.values():
            table = panel["overall"]
            attempts += table["attempts"]
            for rule in robot.RULES:
                for screen in ("all", "within_one_px"):
                    row = table[screen][rule]
                    for key in ("within_5", "through_10", "over_10", "missing"):
                        assert row[key] == sum(s[screen][rule][key] for s in panel["sensors"].values())
                    assert (
                        sum(row[k] for k in ("within_5", "through_10", "over_10", "missing"))
                        == table["attempts"]
                    )
    assert attempts == 294
    group = data["panels"]["followup"]["small_workcell/camera1"]["overall"]
    assert group["within_one_px"]["single"]["over_10"] == 12
    assert group["all"]["fixed"]["paired"] == dict(n=10, single=8, other=10)


def tag(i, x, y):
    return [i, x, y, x + 20, y, x + 20, y + 20, x, y + 20]


def test_choose_by_area_then_id_and_keep_winding():
    lens = dict(size=[320, 240], fx_fy_cx_cy=[320, 320, 160, 120], distortion=[0.0] * 5)
    tags = [tag(i, 10 + 40 * x, 10 + 40 * y) for i, (x, y) in enumerate(robot.BOARD)]
    result = robot.observations(lens, list(reversed(tags)))
    assert result["single"]["ids"] == [0]
    assert result["fixed"] == result["rectangle"]
    assert result["fixed"]["ids"] == [0, 2, 7, 5]
    assert result["fixed"]["input"]["pixels"] == [[20, 20], [180, 20], [180, 100], [20, 100]]
    partial = robot.observations(lens, tags[1:])
    assert partial["single"]["ids"] == [1]
    assert "fixed" not in partial
    assert partial["rectangle"]["ids"] == [1, 2, 7, 6]
    assert not robot.observations(lens, [*tags, tags[3]])
    assert not robot.observations(lens, [tag(0, 300, 1)])
    assert not robot.observations(lens, [[0, 0, 0, 1, 1, 0, 1, 1, 0]])
    assert not robot.observations(lens, [tag(100, 0, 0)])


def test_inclusive_limits_and_common_pairs():
    def case(angle, rms):
        est = dict(error_deg=angle, max_rms_px=rms)
        return dict(methods=dict(single=est, fixed=None, rectangle=est if angle <= 10 else None))

    result = robot.aggregate([case(5, 1), case(10, 1.01), case(10.0001, 0)])
    assert result["all"]["single"] == dict(within_5=1, through_10=1, over_10=1, missing=0)
    assert result["within_one_px"]["single"] == dict(within_5=1, through_10=0, over_10=1, missing=1)
    assert result["all"]["fixed"]["missing"] == 3
    assert result["all"]["rectangle"]["paired"] == dict(n=2, single=1, other=1)
    assert result["within_one_px"]["rectangle"]["paired"] == dict(n=1, single=1, other=1)
