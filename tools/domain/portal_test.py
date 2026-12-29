"""Offline checks for the rendered single-label experiment."""

import numpy as np
import pytest

from tools.domain import audit, portal


def test_rerender_and_read_all_67_images():
    result = portal.verify(rerun=True)
    assert result["synthetic"] is True
    assert result["controls"] == {"blank": "missing", "other": "wrong", "twice": "duplicate"}
    assert len(result["scan"]["rows"]) == 67
    assert [g["accepted"] for g in result["sizes"]] == [16] * 4
    primary = result["nominal"]
    assert primary["quad_px"] == result["scan"]["rows"][32]
    assert primary["max_corner_error_px"] < 0.08
    assert 1.79 < primary["max_domain_error_mm"] < 1.80


def test_principal_point_shift_alone_cannot_inflate_error():
    proof = audit.verify()
    qr = proof["runs"]["qr"]
    camera = audit.CV_FROM_GL @ np.linalg.inv(audit.camera_in_shelf(qr))
    ideal = np.array(proof["portal"]["pixels"])
    # The earlier control projects a float32 square, the rasterizer uses double.
    assert audit.close(ideal, audit.project(portal.square(160), portal.CV_FROM_PORTAL), 2e-5)
    for phase in portal.PHASES:
        row = portal.measure(160, phase, (ideal + phase).tolist(), camera)
        assert row["status"] == "ok"
        assert row["max_domain_error_mm"] == pytest.approx(qr["max_domain_error_mm"], abs=1e-4)


def test_outlier_branches_are_separate_from_scored_pose():
    result = portal.verify()
    stats = result["diagnostics"]
    assert stats["posthoc"] and stats["threshold_mm"] == 1000
    small, large = stats["outliers"]
    for row, index, better in [(small, 7, 34.84), (large, 57, 115.67)]:
        assert result["scan"]["rows"][index] == row["quad_px"]
        quad = np.array(row["quad_px"])
        corner = np.linalg.norm(quad - row["truth_px"], axis=1)
        assert corner.max() == pytest.approx(row["max_corner_error_px"], abs=1e-5)
        selected, other = row["selected"], row["alternative"]
        assert selected["rms_px"] < other["rms_px"]
        assert selected["max_domain_error_mm"] > 1000
        assert other["max_domain_error_mm"] == pytest.approx(better, abs=0.01)
        assert selected["max_domain_error_mm"] == result["sizes"][index // 16]["max_mm"]
        for branch in (selected, other):
            residual = np.array(branch["projected_px"]) - quad.astype(np.float32)
            rms = np.sqrt(np.mean(np.sum(residual**2, axis=1)))
            assert rms == pytest.approx(branch["rms_px"], abs=1e-6)
            matrix = np.array(branch["domain_from_shelf"])
            forward = audit.apply(matrix, audit.SHELF)
            inverse = audit.apply(np.linalg.inv(matrix), audit.DOMAIN)
            assert audit.close(forward, branch["domain_points_m"])
            assert audit.close(inverse, branch["shelf_points_m"])
            for points, truth in ((forward, audit.DOMAIN), (inverse, audit.SHELF)):
                errors = np.linalg.norm(points - truth, axis=1) * 1000
                assert audit.close(errors, branch["errors_mm"], 1e-5)


def test_corrupt_observations_cannot_be_scored():
    pixels = np.array(audit.verify()["portal"]["pixels"])
    bad = [pixels[::-1], pixels[:3], pixels - 720, pixels + 720, pixels[[1, 0, 2, 3]]]
    for value in [np.nan, np.inf, -np.inf]:
        damaged = pixels.copy()
        damaged[0, 0] = value
        bad.append(damaged)
    for quad in bad:
        row = portal.measure(160, (0, 0), quad.tolist(), np.eye(4))
        assert row["status"] == "geometry" and row["errors_mm"] is None


def test_solver_must_return_a_pose_in_front(monkeypatch):
    pixels = audit.verify()["portal"]["pixels"]
    for status, answer in [
        ("solve", (False, None, None)),
        ("depth", (True, np.zeros(3), np.array([0.0, 0.0, -1.0]))),
    ]:
        monkeypatch.setattr(portal.cv, "solvePnP", lambda *args, a=answer, **kwargs: a)
        row = portal.measure(160, (0, 0), pixels, np.eye(4))
        assert row["status"] == status and row["errors_mm"] is None


def test_negative_control_and_integrity_checks(tmp_path):
    data = portal.verify()
    scan = data["scan"]
    scan["rows"][-1] = data["nominal"]["quad_px"]
    with pytest.raises(ValueError, match="False acceptance"):
        portal.compile_report(audit.ROOT, scan)
    record = tmp_path / portal.REPORT
    record.parent.mkdir()
    record.write_bytes(portal.encode(data))
    with pytest.raises(ValueError, match="Portal scan changed"):
        portal.verify(tmp_path)
