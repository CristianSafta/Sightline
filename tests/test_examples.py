"""The portable and installed photo readers share exactly one choice vocabulary."""

import base64
import hashlib
import json
import shutil

import pytest
from fastapi.testclient import TestClient

from scripts.photo_examples import verify
from scripts.showcase import photo_handbook
from sightline.app import ROOT, create_app
from sightline.contracts import Layout
from sightline.examples import picture_path, sample_times
from sightline.photos import review
from sightline.storage import Missing

DEMO = ROOT / "demo"


def client(tmp_path, demo=DEMO):
    return TestClient(
        create_app(tmp_path, demo=demo, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    )


def test_public_visits_keep_script_and_app_inputs_separate_from_the_library(tmp_path):
    with client(tmp_path) as app:
        response = app.get("/api/visit-study")
        assert response.status_code == 200
        story = response.json()
        assert story["record"] == json.loads((ROOT / "docs/visits.json").read_bytes())
        assert story["targets"] == ["A3", "A2", "unknown", "B3", "off", "A2", "A1", "unknown"]
        assert story["original_rows"] == ["A1", "A1", "unknown", "unknown", "off", "A1", "A1", "unknown"]
        for side, prefix in (("original", "photo-study/demo"), ("rotated", "visit-study")):
            shots = story["record"]["inputs"]["images"][side]
            for shot in shots:
                image = app.get(f"/api/{prefix}/{shot['ms']}.jpg")
                assert image.headers["content-type"] == "image/jpeg"
                assert hashlib.sha256(image.content).hexdigest() == shot["image_sha256"]
        assert app.get("/api/visit-study/500.jpg").status_code == 404
        assert app.get("/api/photos/reports").json() == []
        assert app.post("/api/photos/history", json={}).json()["dated"] == 0
    with client(tmp_path / "empty", None) as app:
        assert app.get("/api/visit-study").status_code == 404
        assert app.get("/api/visit-study/250.jpg").status_code == 404


def test_every_browser_template_accepts_the_same_choices_and_prompt():
    handbook = photo_handbook()
    assert handbook["version"] == review.VERSION
    assert len(handbook["grids"]) == 16
    check = "0123456789abcdef"
    for rows in range(1, 5):
        for cols in range(1, 5):
            layout = Layout(
                rows=rows, cols=cols, corners=((0, 0), (1, 0), (1, 1), (0, 1)), head=(0, 0, 0.2, 0.2)
            )
            data = handbook["grids"][f"{rows}x{cols}"]
            assert data["prompt"].count("CHECK_HERE") == 1
            assert data["prompt"].replace("CHECK_HERE", check) == review.prompt(layout, check)
            assert len(data["choices"]) == rows * cols * 2 + 4
            for choice, reason in data["choices"].items():
                payload = json.dumps({"check": check, "choice": choice})
                assert review.parse(layout, check, payload) == (choice.partition(".")[0], reason)


def test_examples_replay_against_the_live_photo_surface_without_saving(tmp_path):
    with client(tmp_path) as app:
        assert app.get("/api/catalog").json()["photo_study"]
        data = app.get("/api/photo-study").json()
        assert not data["receipt"]
        assert data["photo_version"] == review.VERSION
        for sid, duration in (("subtle", 10_000), ("demo", 20_000)):
            shots = [p for p in data["photos"] if p["sid"] == sid]
            assert [p["ms"] for p in shots] == sample_times(duration)
            assert verify(DEMO, sid) == len(shots)
            records = json.loads((DEMO / "stills" / f"{sid}.json").read_bytes())
            for picture, case in zip(shots, records["cases"], strict=True):
                raw = app.get(picture["asset"])
                assert raw.headers["content-type"] == "image/jpeg"
                assert hashlib.sha256(raw.content).hexdigest() == picture["jpeg_sha256"]
                body = {
                    "layout": data["layout"] | {"head": picture["head"]},
                    "image": base64.b64encode(raw.content).decode(),
                    "permission": True,
                }
                request = app.post("/api/photos/guide", json=body).json()
                assert case["check"] in request["prompt"]
                assert (
                    hashlib.sha256(base64.b64decode(request["guide"])).hexdigest()
                    == picture["guide_sha256"]
                )
                params = body | {
                    "answer": json.dumps(case["answer"]),
                    "method": "manual",
                    "consent": False,
                }
                result = app.post("/api/photos/predict", json=params).json()
                assert (
                    result["zone"] == picture["photo"]["zone"]
                    and result["reason"] == picture["photo"]["reason"]
                )
                assert "unverified" in result["model"]
        assert app.get("/api/photos/reports").json() == []
    assert not any(p.suffix in (".jpeg", ".jpg", ".png", ".mp4") for p in tmp_path.rglob("*"))


def test_study_binding_and_invalid_paths(tmp_path):
    demo = tmp_path / "demo"
    for folder in ("subtle", "stills"):
        shutil.copytree(DEMO / folder, demo / folder, ignore=shutil.ignore_patterns("demo*"))
    with client(tmp_path / "data", demo) as app:
        assert len(app.get("/api/photo-study").json()["photos"]) == 4
        for path in ("scene/250", "rotation/250", "subtle/0", "subtle/750", "subtle/10250"):
            assert app.get(f"/api/photo-study/{path}.jpg").status_code == 404
        first = picture_path(demo, "subtle", 250)
        original = first.read_bytes()
        first.write_bytes(original + b"x")
        assert app.get("/api/photo-study").status_code == 404
        first.write_bytes(original)
        file = demo / "stills" / "subtle.json"
        manifest = json.loads(file.read_bytes())
        file.write_text(json.dumps(manifest | {"key": "wrong"}))
        assert app.get("/api/photo-study").status_code == 404
        first.unlink()
        assert app.get("/api/photo-study/subtle/250.jpg").status_code == 404
        with pytest.raises(Missing):
            picture_path(demo, "subtle", 250)
    with client(tmp_path / "empty", None) as app:
        assert not app.get("/api/catalog").json()["photo_study"]
        assert app.get("/api/photo-study").status_code == 404
        assert app.get("/api/photo-study/demo/250.jpg").status_code == 404
