"""The scanner and pose measurements must describe the exact shipped resources."""

import json
from pathlib import Path
from shutil import copytree

import pytest
from fastapi.testclient import TestClient

from scripts.audit_release import audit_spatial
from sightline.app import ROOT, create_app
from sightline.registration import REGISTRATION


def test_resources_are_read_only_and_match_disk(tmp_path):
    with TestClient(
        create_app(tmp_path, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    ) as client:
        paths = {"/api/registration/" + name: source for name, source in REGISTRATION.items()}
        paths["/api/pose.wasm"] = ("spatial/sightline_pose.wasm", "application/wasm")
        paths["/api/pose-credits.txt"] = ("spatial/NOTICE.txt", "text/plain")
        for route, (source, mime) in paths.items():
            response = client.get(route)
            assert response.status_code == 200
            assert response.headers["content-type"].split(";")[0] == mime
            assert response.content == (ROOT / source).read_bytes()
            assert client.post(route).status_code == 405
        assert client.get("/api/registration/version.json").status_code == 404
        assert client.get("/api/registration/unknown.png").status_code == 404


def test_spatial_receipts_are_bound_to_the_assets(tmp_path: Path):
    assert audit_spatial()["markers"]["marker-retry"] == {
        "accepted": 9,
        "trials": 12,
        "rejected_controls": 6,
    }
    for folder in ("demo/registration", "spatial", "docs"):
        copytree(
            ROOT / folder,
            tmp_path / folder,
            ignore=lambda path, names: [
                n
                for n in names
                if n
                not in {
                    "markers",
                    "sightline_pose.wasm",
                    "sightline_marks_bg.wasm",
                    "version.json",
                    "setup.png",
                    "Sightline-cards.pdf",
                    "marker-results.json",
                    "marker-retry.json",
                    "pose-results.json",
                }
            ],
        )
    assert audit_spatial(tmp_path) == audit_spatial()
    path = tmp_path / "docs" / "marker-retry.json"
    data = json.loads(path.read_bytes())
    path.write_text(json.dumps(data | {"setup_sha256": "0" * 64}))
    with pytest.raises(ValueError, match="setup"):
        audit_spatial(tmp_path)
    path.write_text(json.dumps(data))
    (tmp_path / "spatial" / "markers" / "sightline_marks_bg.wasm").write_bytes(b"\0asmchanged")
    with pytest.raises(ValueError, match="WebAssembly"):
        audit_spatial(tmp_path)
