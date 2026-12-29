"""Calibration tests use artificial geometry and the public summary only."""

import math
from itertools import product

import pytest

from tools.turn_pairs import calibration as c
from tools.turn_pairs.design import GROUPS, POSES

IDENTITY = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def ry(t):
    a, b = math.cos(t), math.sin(t)
    return ((a, 0, b), (0, 1, 0), (-b, 0, a))


def rz(t):
    a, b = math.cos(t), math.sin(t)
    return ((a, -b, 0), (b, a, 0), (0, 0, 1))


def angle(v, head, camera, offset):
    """Independent forward simulation of a displaced eye, in radians."""
    w = [v[i] - sum(head[i][j] * offset[j] for j in range(3)) for i in range(3)]
    if camera is not None:
        w = [sum(camera[j][i] * w[j] for j in range(3)) for i in range(3)]
    return math.asin(-w[2] / math.hypot(*w))


@pytest.mark.parametrize("camera", [None, ry(0.64), rz(-2.7)])
def test_derivative_in_local_head_coordinates(camera):
    head = rz(0.81)
    vector = (0.8, 0.2, -0.56)
    a = c.project(vector, head, camera)
    assert a.angle == pytest.approx(angle(vector, head, camera, (0, 0, 0)), abs=1e-12)
    assert math.hypot(*a.gradient) == pytest.approx(1 / a.distance)
    step = 1e-6
    for axis, actual in enumerate(a.gradient):
        delta = [step if i == axis else 0 for i in range(3)]
        forward = angle(vector, head, camera, delta)
        backward = angle(vector, head, camera, [-x for x in delta])
        assert actual == pytest.approx((forward - backward) / (2 * step), abs=1e-9)


def test_tangent_construction_attains_independent_bound():
    e = 0.01
    v = (1, 0, 0)
    a = c.project(v, IDENTITY)
    independent, shared = c.error_bounds(a, a, 10)
    z = e * math.sqrt(1 - e * e)
    high = angle(v, IDENTITY, None, (e * e, 0, z))
    low = angle(v, IDENTITY, None, (e * e, 0, -z))
    assert math.hypot(e * e, z) == pytest.approx(e)
    assert independent == pytest.approx(high - low, abs=1e-14)
    # Equal gradients cancel. Only the second-order bound remains.
    assert shared == pytest.approx((e / (1 - e)) ** 2)
    assert shared < independent
    assert c.error_bounds(a, a, 0) == (0, 0)


@pytest.mark.parametrize("mm", [1, 5, 10, 20])
@pytest.mark.parametrize("steep", [False, True])
def test_bounds_enclose_displacements_across_rotated_views(mm, steep):
    a = ((0.031, 0.006, -0.9) if steep else (0.87, -0.4, -0.2), rz(1.05), None)
    b = ((0.65, 0.19, -0.36), rz(-0.38), ry(-0.21))
    pa, pb = c.project(*a), c.project(*b)
    independent, shared = c.error_bounds(pa, pb, mm)
    assert 0 < shared <= independent
    for v in product((-1, 0, 1), repeat=3):
        if not any(v):
            continue
        d = [x * mm / 1000 / math.hypot(*v) for x in v]
        db = angle(*b, d) - pb.angle
        da = angle(*a, d) - pa.angle
        other_da = angle(*a, [-x for x in d]) - pa.angle
        assert abs(db - da) <= shared + 1e-12
        assert abs(db - other_da) <= independent + 1e-12


@pytest.mark.parametrize(
    "vector", [(0, 0, 0), (0, 0, -1), (math.inf, 1, 0), (1, math.nan, 0), (True, 0, 1), (1, 0)]
)
def test_invalid_rays_rejected(vector):
    with pytest.raises(ValueError):
        c.project(vector, IDENTITY)


@pytest.mark.parametrize(
    "bad",
    [
        ((1, 0, 0), (0, 1, 0), (0, 0, -1)),
        ((1, 0, 0), (0, 2, 0), (0, 0, 1)),
        ((1, 0, 0), (1, 0, 0), (0, 0, 1)),
    ],
)
def test_both_rotations_must_be_proper(bad):
    for head, camera in ((bad, None), (IDENTITY, bad)):
        with pytest.raises(ValueError, match="proper rotation"):
            c.project((1, 0, 0), head, camera)


@pytest.mark.parametrize("mm", [-1, math.inf, math.nan, True, 20, 21])
def test_offset_must_leave_positive_horizontal_range(mm):
    a = c.project((0.02, 0, -1), IDENTITY)
    b = c.project((1, 0, 0), IDENTITY)
    with pytest.raises(ValueError):
        c.error_bounds(a, b, mm)


def panel():
    def frame(marker):
        return {
            "measurement": {
                "head_world_m": (0, 0, 0),
                "eye_world_m": (0, 0, 0),
                "target_world_m": (1, 0, -0.1) if marker == "2" else (0.65, 0, -0.45),
                "head_rotation": IDENTITY,
                "camera_rotation": IDENTITY,
            }
        }

    return {
        f"{group}-{pose}": {"h" + m: frame(m) for m in "25"}
        for group, pose in product(GROUPS, POSES.values())
    }


def test_all_edges_and_independent_versus_common_offsets():
    rows = c.calculate(panel())["rows"]
    assert [r["mm"] for r in rows] == [0, 1, 5, 10, 20]
    for row in rows:
        assert row["independent"]["orderedChanges"] == row["shared"]["orderedChanges"] == 300
        assert row["shared"]["blocksByCloseControls"] == [0, 0, 150]
    assert rows[0]["independent"]["closeControls"] == 300
    assert rows[3]["independent"]["closeControls"] == 0


def test_world_and_camera_must_both_pass():
    frames = panel()
    # A camera pitch of 1.01 degrees affects two of three blocks per person.
    for g, m in product(GROUPS, "25"):
        frames[f"{g}-left"]["h" + m]["measurement"]["camera_rotation"] = ry(math.radians(1.01))
    baseline = c.calculate(frames)["rows"][0]
    assert baseline["shared"]["closeControls"] == 100
    assert baseline["independent"]["blocksByCloseControls"] == [100, 0, 50]


def test_bad_pose_panel_or_reference_is_rejected():
    frames = panel()
    frames.pop("01-left")
    with pytest.raises(ValueError, match="selection"):
        c.calculate(frames)
    frames = panel()
    r = frames["01-left"]["h5"]["measurement"]
    r["head_world_m"] = (0, 0, 0.01)
    with pytest.raises(ValueError, match="head-local"):
        c.calculate(frames)
    r["head_world_m"] = (0, 0, 0)
    r["target_world_m"] = (1, 0, 0)
    with pytest.raises(ValueError, match="H5"):
        c.calculate(frames)


def test_public_audit_needs_only_json_and_checks_normalized_digest(tmp_path):
    expected = c.verify()
    target = tmp_path / c.FILE
    target.parent.mkdir()
    c.publish(expected, tmp_path)
    assert c.verify(tmp_path) == expected
    with pytest.raises(FileExistsError):
        c.publish(expected, tmp_path)
    target.write_bytes(target.read_bytes().replace(b"\n", b"\r\n"))
    assert c.verify(tmp_path) == expected
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(ValueError, match="digest"):
        c.verify(tmp_path)


def test_offline_aggregate_totals():
    data = c.verify()
    assert [r["independent"]["closeControls"] for r in data["rows"]] == [242, 228, 87, 0, 0]
    assert [r["shared"]["closeControls"] for r in data["rows"]] == [242, 241, 227, 203, 125]
    assert [r["shared"]["blocksByCloseControls"][2] for r in data["rows"]] == [107, 107, 96, 82, 33]
    assert data["rows"][-1]["independent"]["minimumMarginDeg"] == 4.4209


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("orderedChanges", 299),
        ("blocksByCloseControls", [20, 30, 99]),
        ("closeControls", 229),
        ("minimumMarginDeg", math.nan),
        ("minimumMarginDeg", 8.0),
        ("minimumMarginDeg", 7.17),
    ],
)
def test_arithmetic_audit_independent_of_digest(field, bad):
    data = c.verify()
    data["rows"][1]["independent"][field] = bad
    with pytest.raises(ValueError):
        c.audit(data)


def test_radius_order_and_sample_size():
    data = c.verify()
    data["rows"].reverse()
    with pytest.raises(ValueError, match="scenario"):
        c.audit(data)
    data = c.verify()
    data["sample"]["controls"] = 299
    with pytest.raises(ValueError, match="sample"):
        c.audit(data)
