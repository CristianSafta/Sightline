"""Small offline controls for the METRIC protocol, extraction and angle arithmetic."""

from __future__ import annotations

import json
from pathlib import Path

import cv2 as cv
import httpx
import numpy as np
import pytest

from tools.metric import challenge, detect, diagnosis, geometry, plan, source

CAMERA = {
    "size": [1280, 960],
    "fx_fy_cx_cy": [802.0, 790.0, 640.0, 480.0],
    "distortion": [0.06, -0.03, 0.001, -0.0003, 0.01, 0, 0, 0],
}


def projected_tags(rv):
    camera = np.array([[802.0, 0, 640], [0, 790.0, 480], [0, 0, 1]])
    t = np.array([-2.0, -1.5, 10.0])
    tags = []
    for tag, point in enumerate(geometry.BOARD):
        obj = np.zeros((4, 3))
        obj[:, :2] = point + 0.7 * (geometry.SQUARE - 0.5)
        pixels, _ = cv.projectPoints(obj, rv, t, camera, np.array(CAMERA["distortion"]))
        tags.append([tag, *pixels.ravel()])
    return tags


def test_locked_disjoint_schedule():
    for indices, n in zip(plan.PANELS.values(), (50, 12), strict=True):
        schedule = plan.pairs(indices)
        assert len(schedule) == n
        assert sorted(i for pair in schedule for i in pair) == list(indices)
        assert len(set(indices)) == 2 * n and 1 not in indices
    assert plan.pairs(plan.PANELS["small_workcell/camera1"])[0] == (2, 154)
    for indices in plan.VISIBLE.values():
        assert len(indices) == 24
        assert plan.EXCLUDED.isdisjoint(indices)
        assert sorted(i for pair in plan.pairs(indices) for i in pair) == list(indices)


def test_two_plausible_fits_have_different_angular_changes():
    case = diagnosis.inspect()
    assert [image["id"] for image in case["frames"]] == [0, 0]
    assert [image["frame"] for image in case["frames"]] == [12, 157]
    assert case["frames"][1]["max_residual_px"] == [0.104, 0.110]
    assert case["frames"][1]["candidate_separation_deg"] == 71.177
    assert case["rotation_deg_by_candidate"] == [[78.801, 10.684], [17.277, 87.256]]


def test_rotation_cancels_unknown_camera_and_board_mounts():
    a, b, c, d = [cv.Rodrigues(v)[0] for v in np.random.default_rng(55).normal(size=(4, 3))]
    expected = geometry.rotation_angle(a, b)
    assert geometry.rotation_angle(c @ a @ d, c @ b @ d) == pytest.approx(expected)
    assert geometry.rotation_angle(a.T, b.T) == pytest.approx(expected)
    # A reflection can satisfy orthogonality but cannot be a robot rotation.
    with pytest.raises(ValueError, match="proper"):
        challenge.encoder({"rotation": np.diag([-1, 1, 1])})


def test_all_rules_recover_tilt_with_distortion():
    rv = np.array([0.04, 0.25, -0.1])
    estimates = geometry.estimate(projected_tags(rv), CAMERA)
    assert estimates["single"].ids == (2,)
    assert estimates["fixed"].ids == (0, 2, 5, 7)
    assert estimates["spread"].ids == (0, 2, 5, 9)
    for pose in estimates.values():
        assert pose.status == "ok"
        assert geometry.rotation_angle(cv.Rodrigues(rv)[0], pose.rotation) < 1e-5
        assert pose.residual_px < 1e-6


def test_marker_selection_requires_unambiguous_usable_layout():
    tags = projected_tags(np.array([0.1, 0.2, -0.05]))
    estimates = geometry.estimate([tags[i] for i in (0, 2, 5, 9)], CAMERA)
    assert estimates["fixed"].status == "missing"
    assert estimates["spread"].status == "ok"
    assert geometry.estimate(tags[:4], CAMERA)["spread"].status == "missing"  # Three collinear.
    assert geometry.estimate([[101, *tags[1][1:]]], CAMERA)["single"].status == "missing"
    duplicate = geometry.estimate([*tags, tags[0]], CAMERA)
    assert all(e.status == "invalid" for e in duplicate.values())
    assert geometry.estimate([[0, *([25] * 8)]], CAMERA)["single"].status == "invalid"
    assert geometry.fit((0,), geometry.SQUARE, np.full((4, 2), np.nan), np.ones(2)).status == "solve"


def test_pairs_use_common_denominators_and_strict_failure_boundaries():
    rows = [
        {"single": {"error_deg": 20}, "fixed": {"error_deg": 5}},
        {"single": {"error_deg": 1}, "fixed": None},
        {"single": {"error_deg": 5}, "fixed": {"error_deg": 10}},
    ]
    paired = challenge.paired(rows, "fixed")
    assert paired["common"] == 2 and paired["gains"] == paired["losses"] == 1
    assert paired["single"]["over_10"] == 1 and paired["single"]["within_5"] == 1
    assert paired["fixed"]["over_10"] == 0 and paired["fixed"]["over_5_through_10"] == 1
    assert challenge.errors([])["median_deg"] is None


def test_readable_diagnostic_counts_overlapping_pairs_and_marker_switches():
    rows = []
    for a, b, err, residual in [(2, 4, 12, 1), (2, 7, 28, 1.1), (4, 7, 9, 0.5)]:
        ids = [[0], [0 if b == 4 else 1]]
        single = {"ids": ids, "error_deg": err, "residual_px": residual}
        board = {"ids": [[0, 2, 5, 7]] * 2, "error_deg": 2, "residual_px": 1.1}
        rows.append(
            dict(rig="test", frames=[a, b], encoder_deg=5.0, single=single, fixed=board, spread=board)
        )
    check = challenge.diagnostic(rows, "fixed")
    assert check["all"]["contributing_photos"] == 3
    assert check["all"]["common"] == 3
    assert check["same_single_id"]["common"] == 1
    assert check["all"]["single"]["one_pixel_gate"] == {"eligible": 2, "over_10": 1}
    assert challenge.worst_under_one_pixel(rows)["frames"] == [2, 4]
    assert challenge.worst_under_one_pixel([]) is None


def test_detection_preserves_empty_frames_and_original_size():
    image = np.full((200, 300), 255, dtype=np.uint8)
    detector = detect.make_detector()
    blank = cv.imencode(".png", image)[1].tobytes()
    assert detect.detect(blank, detector, [300, 200])["tags"] == []
    with pytest.raises(ValueError, match="sizes differ"):
        detect.detect(blank, detector, [200, 300])
    dictionary = cv.aruco.getPredefinedDictionary(cv.aruco.DICT_6X6_250)
    image[20:180, 20:180] = cv.aruco.generateImageMarker(dictionary, 7, 160)
    tag = detect.detect(cv.imencode(".png", image)[1].tobytes(), detector, [300, 200])
    assert len(tag["tags"]) == 1 and tag["tags"][0][0] == 7


def test_range_reader_rejects_unbounded_or_mismatched_responses():
    def read(code, body, first=7):
        def respond(request):
            assert request.headers["range"] == "bytes=7-9"
            return httpx.Response(
                code,
                headers={"Content-Range": f"bytes {first}-9/{source.SIZE}"},
                stream=httpx.ByteStream(body),
            )

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            return source.request(client, 7, 10)

    assert read(206, b"abc") == b"abc"
    for args in ((200, b"abc"), (206, b"abc", 6), (206, b"ab"), (206, b"abcd")):
        with pytest.raises(ValueError):
            read(*args)
    window = source.Window(7, b"abc")
    window.seek(8)
    assert window.read(2) == b"bc"
    with pytest.raises(ValueError, match="window"):
        window.read(1)


def test_frozen_replay():
    result = challenge.verify()
    for panel, n in [("small_workcell/camera1", 150), ("large_workcell/camera2", 36)]:
        overall = result["panels"][panel]["overall"]
        assert overall["attempts"] == n
        for method in overall["methods"].values():
            assert sum(method["frames"].values()) == 2 * n
            assert method["eligible"] + method["missing"] == n
            assert (
                method["eligible"]
                == method["within_5"] + method["over_5_through_10"] + method["over_10"]
            )
        for rig in result["panels"][panel]["readable_diagnostic"].values():
            for method in rig.values():
                photos = method["all"]["contributing_photos"]
                assert method["all"]["common"] == photos * (photos - 1) // 2


def test_disjoint_followup_includes_every_failure():
    def photos(filename):
        data = json.loads((plan.ROOT / "tools/metric" / filename).read_bytes())
        return {
            f["image_sha256"]
            for group in data["panels"].values()
            for run in group.values()
            for f in run["photos"]
        }

    initial = photos("observations.json")
    followup = photos("visible-observations.json")
    assert len(initial) == 372 and len(followup) == 216 and initial.isdisjoint(followup)
    result = challenge.verify_study(visible=True)
    for panel in result["panels"].values():
        assert "readable_diagnostic" not in panel
        for group in [panel["overall"], *panel["sensors"].values()]:
            n = group["attempts"]
            assert n == (36 if group is panel["overall"] else 12)
            for method in group["methods"].values():
                assert sum(method["frames"].values()) == 2 * n
                assert method["eligible"] + method["missing"] == n
                assert (
                    method["within_5"] + method["over_5_through_10"] + method["over_10"]
                    == method["eligible"]
                )
            for other, paired in group["paired"].items():
                assert (
                    paired[other]["within_5"] - paired["single"]["within_5"]
                    == paired["gains"] - paired["losses"]
                )


def test_tampered_observation_fails_before_running(tmp_path: Path):
    (tmp_path / "tools/metric").mkdir(parents=True)
    (tmp_path / "docs").mkdir()
    protocol = plan.ROOT / "docs/metric-protocol.md"
    (tmp_path / "docs/metric-protocol.md").write_bytes(protocol.read_bytes())
    (tmp_path / "tools/metric/observations.json").write_text(json.dumps({}))
    with pytest.raises(ValueError, match="observations changed"):
        challenge.verify(tmp_path)
