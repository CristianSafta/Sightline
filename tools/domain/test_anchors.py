"""Controls for both the held-out score and the independence of registration from truth."""

from copy import deepcopy

import cv2 as cv
import numpy as np
import pytest

from tools.domain import anchors as x
from tools.domain import audit, exposures


def captured():
    return x.read_locked(audit.ROOT, x.OBS, x.OBS_SHA)["observations"][0]


def test_rerender_all_cameras_and_aggregate():
    result = x.verify(rerun=True)
    assert result["trials"] == 270 and result["cameras"] == 30
    assert result["shelf_scans"] == {"missing": 9, "ok": 81}
    assert result["missing_a"] == 11 and result["missing_b"] == 0
    assert result["shelf_clipped"] == result["clipped_pair"] == 0
    assert result["direction_met"]
    for screen in ("nominal", "both", "b_only"):
        for name, row in result[screen].items():
            assert row["accepted"] + row["withheld"] == row["attempted"] == 270
            assert row["useful"] + row["miss"] == row["accepted"]
            assert 0 <= row["over_1000"] <= row["over_50"] <= row["miss"]
            if screen == "nominal":
                assert row["pass"] == (name in ("pair", "mount"))
                for key in ("useful", "miss", "over_50", "withheld"):
                    assert sum(s[name][key] for s in result["by_size"].values()) == row[key]
    nominal = result["nominal"]
    assert nominal["single"] == nominal["residual"]
    assert nominal["single"]["useful"] == 202
    assert nominal["single"]["over_50"] == 8
    assert nominal["pair"]["useful"] == 233
    assert result["both"]["pair"]["over_50"] == 233
    assert result["b_only"]["pair"]["over_50"] == 52
    assert result["bad_offset"]["miss"] == 95


def test_constrained_pose_with_unknown_translation_and_yaw():
    cv_from_shelf = exposures.cv_from_shelf(x.EYES[1])
    turned = cv.Rodrigues(np.array([0.0, 0.0, -0.23]))[0]
    mount = audit.transform(turned, [0.65, 0.42, 0.075])
    corners = x.square(126)
    pixels = audit.project(corners, cv_from_shelf @ mount)
    observed = x.constrained(corners, pixels, audit.K, cv_from_shelf, 0.075)
    assert audit.close(cv_from_shelf @ mount, observed)
    assert audit.close(x.centre(pixels), audit.project(np.zeros((1, 3)), observed)[0])
    assert not audit.close(pixels.mean(axis=0), x.centre(pixels))
    assert not x.visible(observed @ np.diag([-1, 1, -1, 1]), corners)


def test_change_domain_basis_and_hide_scoring_truth(monkeypatch):
    first = captured()
    args = first["shelf"], first["pairs"][1], 160, audit.K
    initial = x.register(*args)
    assert {"single", "mount", "pair"} <= initial.keys()
    monkeypatch.setattr(audit, "DOMAIN", None)
    monkeypatch.setattr(audit, "SHELF", None)
    move = audit.transform(cv.Rodrigues(np.array([0.0, 1.3, 0.0]))[0], [100.0, 2.0, -17.0])
    updated = x.register(*args, anchor=move @ x.DOMAIN_A)
    assert updated.keys() == initial.keys()
    for key in initial:
        assert audit.close(updated[key], move @ initial[key])


def test_conflicting_anchors_and_bad_observations_are_explicit():
    capture = captured()
    shelf, pair = capture["shelf"], capture["pairs"][1]

    def solve(s=shelf, p=pair):
        return x.register(s, p, 160, audit.K)

    assert not solve(s=dict(shelf, pose=None))
    assert not solve(s=dict(shelf, pose=dict(shelf["pose"], rms_px=0.50001)))
    assert not solve(s=dict(shelf, clipped=["BL"]))
    assert not solve(p=dict(pair, duplicates=["TL"]))
    assert not solve(p=dict(pair, clipped=["TL"]))
    for bad in [None, list(reversed(pair["quads"][0])), [[np.nan, 0]] * 4]:
        missing = deepcopy(pair)
        missing["quads"][0] = bad
        assert not solve(p=missing)
    missing = deepcopy(pair)
    missing["quads"][2] = None
    remaining = solve(p=missing)
    assert "single" in remaining and not remaining.keys() & {"point", "pair"}
    missing["quads"][1] = pair["quads"][0]
    assert not solve(p=missing)


def test_each_unconstrained_baseline_matches_opencv():
    obs = x.read_locked(audit.ROOT, x.OBS, x.OBS_SHA)["observations"]
    checks = 0
    for o in obs:
        k = audit.K.copy()
        k[:2, 2] += o["phase_px"]
        for side, pair in zip(exposures.SIDES, o["pairs"], strict=True):
            poses = x.register(o["shelf"], pair, side, k)
            if "single" not in poses:
                continue
            ok, r, t = cv.solvePnP(
                x.square(side).astype(np.float32),
                np.asarray(pair["quads"][0], np.float32),
                k,
                None,
                flags=cv.SOLVEPNP_IPPE_SQUARE,
            )
            assert ok
            marker = audit.transform(cv.Rodrigues(r)[0], t.ravel())
            cam = audit.camera_in_shelf(o["shelf"]["pose"])
            assert audit.close(
                x.DOMAIN_A @ np.linalg.inv(marker) @ audit.CV_FROM_GL @ np.linalg.inv(cam),
                poses["single"],
            )
            checks += 1
    assert checks == 233


def test_protocol_and_capture_lock(tmp_path):
    name = tmp_path / "docs/anchor-protocol.md"
    name.parent.mkdir()
    name.write_text("tampered")
    with pytest.raises(ValueError, match="protocol"):
        x.verify(tmp_path)
    with pytest.raises(ValueError, match="Changed"):
        x.read_locked(tmp_path, "docs/anchor-protocol.md", x.OBS_SHA)
