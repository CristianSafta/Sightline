"""Local proof checks. The optional upstream comparison runs only as a separate command."""

import json
from pathlib import Path

import numpy as np
import pytest

from tools.domain import audit


def test_application_wasm_and_independent_projection():
    proof = audit.verify(rerun=True)
    assert proof["synthetic"] is True
    assert proof["runs"]["ideal"]["max_projection_error_px"] < 0.001
    qr = proof["runs"]["qr"]
    assert 0.28 < qr["max_projection_error_px"] < 0.3
    assert 0.59 < qr["max_domain_error_mm"] < 0.62
    assert 5100 < qr["min_missing_conversion_error_mm"] < 5200
    assert 6100 < qr["max_missing_conversion_error_mm"] < 6200


def test_two_shelf_heights_share_a_floor_position():
    upper, lower, *_ = audit.verify()["points"]
    assert upper["id"] == "A1" and lower["id"] == "B1"
    assert upper["domain_m"] == [8.0, 1.61, 5.28]
    assert lower["domain_m"] == [8.0, 1.23, 5.28]
    assert upper["truth_px"][1] < 241 and lower["truth_px"][1] > 456
    # A plausible stand-off is outside the panel both in depth and in height.
    floor = np.array([8.4, 0.0, 5.28])
    local = audit.apply(np.linalg.inv(audit.DOMAIN_FROM_SHELF), floor)
    assert audit.close(local, [0.72, -1.04, 0.4])


def test_mirrored_depth_requires_an_independent_witness():
    *plane, witness = audit.verify()["points"]
    assert all(p["truth_px"] == p["flipped_px"] for p in plane)
    assert witness["id"] == "aisle" and witness["shelf_m"][2] > 0
    assert 155.0 < witness["flip_error_px"] < 155.1


@pytest.mark.parametrize("field", ["pixels", "position_m", "rotation_xyzw", "projected_px"])
def test_swapped_or_altered_observation_is_rejected(field):
    capture = audit.verify()["runs"]
    data = capture["qr"][field]
    if field in ("pixels", "projected_px"):
        data[0], data[1] = data[1], data[0]
    else:
        data[0] += 0.1
    with pytest.raises(ValueError):
        audit.controls(audit.ROOT, capture)


def test_proof_is_bound_to_the_record(tmp_path):
    report = tmp_path / audit.REPORT
    report.parent.mkdir()
    changed = audit.verify()
    changed["synthetic"] = False
    report.write_bytes(audit.encode(changed))
    with pytest.raises(ValueError, match="proof changed"):
        audit.verify(tmp_path)


def test_no_camera_solution(monkeypatch):
    monkeypatch.setattr(audit.cv, "solvePnP", lambda *args, **kwargs: (False, None, None))
    with pytest.raises(ValueError, match="Portal solve failed"):
        audit.verify()


def compare_upstream(cactus: Path, calibrator: Path):
    """Use only the pinned upstream modules. Never load config, auth or a live transport."""
    import sys
    from hashlib import sha256
    from tempfile import TemporaryDirectory
    from types import ModuleType
    from unittest.mock import patch

    import httpx

    files = {
        "__init__.py": "34318193db6f722eecf9bc778b6d9b7d62aec885d6a8c8f5f5d9ec27d3924859",
        "api_client.py": "d60923308bc67c36b0d86285b9c570f5fe33b04951aeef3d29d83756256f3cb8",
        "infinite_search.py": "9c0bbccbecf089612ad797b08c32786e750b1a24e14fbe5b9fccfabe865d3a58",
        "models.py": "b4b44e6aa634fa0e01d3aff30fca73a7c2dbbea99895c74b6342847cb0580d76",
        "marker_calibrator.py": "03f8ab803b37e8e8488b49dc7fe122f62888d69a31b230c17abe34d3786e1dce",
    }
    records = {
        "top": {"x": 8.0, "y": 1.61, "z": 5.28},
        "bottom": {"x": 8.0, "y": 1.23, "z": 5.28},
        "partial": {"x": 8.0, "z": 5.28},
    }
    calls = []

    def respond(request):
        data = json.loads(request.content)
        assert request.method == "POST" and request.url.host == "example.invalid"
        assert data["domainId"] == "demo"
        path = request.url.path
        calls.append(path)
        if path == "/search/page":
            assert data["query"] == "shelf" and data["page"] == 0
            products = [{"name": i.title(), "sku": i} for i in (*records, "missing")]
            return httpx.Response(200, json={"products": products, "page": 0, "pages": 1})
        if path == "/products/positions":
            return httpx.Response(
                200, json={sku: records[sku] for sku in data["skus"] if sku in records}
            )
        assert path == "/nav" and data["target"] == {"x": 8.0, "y": 0, "z": 5.28}
        return httpx.Response(200, json={"restricted": {"x": 8.4, "z": 5.28}})

    def module(name, **kwargs):
        stub = ModuleType(name)
        vars(stub).update(kwargs)
        return stub

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise RuntimeError("Network access disabled for this comparison.")

    sys.addaudithook(offline)
    # These optional imports are unrelated to the tested camera_pose method.
    # The precomputed image corners bypass marker decoding and pose averaging.
    stubs = {
        "pyzbar": module("pyzbar", pyzbar=None),
        "scipy.spatial.transform": module("scipy.spatial.transform", Rotation=None),
        "cactus_search.auth": module("auth", DomainAuthenticator=None),
        "cactus_search.config": module(
            "config",
            GATEWAY_URL="https://example.invalid",
            NAVMESH_ENDPOINT_URL="https://example.invalid/nav",
            TEST_SEARCH_QUERIES=[],
            DEFAULT_DOMAIN_ID=None,
            APP_KEY=None,
            APP_SECRET=None,
        ),
    }
    client = httpx.Client
    transport = httpx.MockTransport(respond)
    with (
        TemporaryDirectory() as tmp,
        patch.dict(sys.modules, stubs),
        patch.object(sys, "path", [tmp, *sys.path]),
    ):
        folder = Path(tmp) / "cactus_search"
        folder.mkdir()
        for name, digest in files.items():
            src, dst = (calibrator, Path(tmp)) if name == "marker_calibrator.py" else (cactus, folder)
            raw = (src / name).read_bytes().replace(b"\r\n", b"\n")
            audit.require(sha256(raw).hexdigest() == digest, "Unexpected Auki revision for " + name)
            (dst / name).write_bytes(raw)
        import cactus_search
        import marker_calibrator

        with patch.object(
            httpx, "Client", lambda **kw: client(transport=transport, trust_env=False, **kw)
        ):
            items = cactus_search.get_products("shelf", "demo", include_navmesh=False)
            assert [p.sku for p in items] == ["top", "bottom", "partial", "missing"]
            assert items[2].pose.y == 0.0 and items[3].pose is None
            missing = {"sku": "partial", "name": "Sample", "pose": records["partial"]}
            assert cactus_search.ProductSearchResult.from_dict(missing).pose.y == 0.0
            api = cactus_search.CactusAPIClient()
            try:
                assert api.get_product_position("demo", "missing") is None
                nav = []
                for p, expected in zip(items[:2], audit.DOMAIN[:2], strict=True):
                    assert audit.close([p.pose.x, p.pose.y, p.pose.z], expected)
                    nav.append(
                        api.get_navmesh_coord(
                            "demo", "https://example.invalid", "test-only", vars(p.pose)
                        )
                    )
                assert nav[0] == nav[1] and nav[0]["x"] == 8.4 and nav[0]["z"] == 5.28
            finally:
                api.close()
        assert calls == ["/search/page", "/products/positions", "/products/positions", "/nav", "/nav"]
        expected, portal = audit.portal_fit(audit.CV_FROM_GL @ np.linalg.inv(audit.camera_reference()))
        pose = audit.DOMAIN_FROM_SHELF @ audit.transform(np.eye(3), portal["shelf_m"])
        measured = marker_calibrator.Calibrator().camera_pose(
            {"pose": pose, "size": portal["size_m"]},
            np.array(portal["pixels"], dtype=np.float32),
            audit.K,
            None,
        )
        assert audit.close(measured, expected, 1e-12)
        print(
            "Five mocked requests. Camera matrix maximum difference", np.max(np.abs(measured - expected))
        )


if __name__ == "__main__":
    import argparse

    if not __debug__:
        raise RuntimeError("Enable Python assertions to run this comparison.")
    parser = argparse.ArgumentParser(
        description="Compare against two local, pinned Auki source folders."
    )
    parser.add_argument("cactus", type=Path)
    parser.add_argument("calibrator", type=Path)
    args = parser.parse_args()
    compare_upstream(args.cactus, args.calibrator)
