"""Exercise the documented API examples in a disposable local library."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from scripts.package import check_links
from sightline.app import ROOT, create_app


def test_api_guide_matches_routes_and_report_example(tmp_path):
    guide = (ROOT / "docs/api.md").read_text(encoding="utf-8")
    (example,) = re.findall(r"```json\n(.*?)\n```", guide, re.DOTALL)
    payload = json.loads(example)
    with TestClient(create_app(home=tmp_path, ui=None), base_url="http://127.0.0.1") as client:
        assert client.get("/api/health").json() == {"application": "sightline", "schema": 1}
        assert client.get("/api/catalog").json()["studies"]
        study = client.get("/api/studies/demo").json()
        assert len(study["windows"]) == 40
        assert study["windows"][0] == [0, 500]
        paths = client.get("/openapi.json").json()["paths"]
        for method, path in re.findall(r"`(GET|POST|PUT|DELETE) (/api/[^`]+)`", guide):
            assert method.lower() in paths[path], (method, path)

        url = "/api/customer-reports"
        assert client.post(url, json=payload).status_code == 403
        client.headers["X-Sightline"] = "1"
        saved = client.post(url, json=payload)
        assert saved.status_code == 201
        assert saved.json()["total"] == 1
        assert client.post(url, json=payload).json() == saved.json()
        payload["counts"][0]["n"] += 1
        assert client.post(url, json=payload).status_code == 409
        assert client.get(f"{url}/{payload['id']}").json() == saved.json()


def test_packaged_heading_links_look_up_the_target_document():
    files = {
        "README.md": b"# Quick start\n[Here](#quick-start) [API](docs/api.md#first-request)",
        "docs/api.md": b"## First request?",
    }
    check_links(files)
    files["docs/api.md"] = b"## Renamed"
    with pytest.raises(ValueError, match="Missing Markdown heading"):
        check_links(files)
