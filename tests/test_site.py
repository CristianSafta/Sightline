"""Keep the static host restricted to public, named media. No browser needed for these checks."""

import base64
import json
from zipfile import ZipFile

import pytest

from scripts import site

PHOTO = "/api/photo-study/demo/250.jpg"


def fixture():
    def entry(content, kind):
        return {"type": kind, "data": base64.b64encode(content).decode("ascii")}

    return {
        "json": {"/api/catalog": {"astra": False}},
        "assets": {
            PHOTO: entry(b"real", "image/jpeg"),
            "/api/media/scene/video.mp4": entry(b"show", "video/mp4"),
            "/mark.svg": entry(b"mark", "image/svg+xml"),
            "/api/studies/demo/export/sample.csv": entry(b"headers", "text/csv"),
        },
    }


def write(tmp_path, body, media):
    path = tmp_path / "local.zip"
    html = (
        """<meta content="connect-src 'self'"><script id="sightline-demo">"""
        + json.dumps(body)
        + "</script>"
    )
    with ZipFile(path, "w") as archive:
        archive.writestr("index.html", html.encode())
        for name, raw in media.items():
            archive.writestr(name, raw)
    return path


def test_preserve_original_still_and_inline_small_assets(tmp_path):
    source = fixture()
    content, media = site.split(source, {PHOTO: b"thumb"})
    assert media[content["files"][PHOTO]["preview"]] == b"thumb"
    assert media[content["files"][PHOTO]["file"]] == b"real"
    assert set(content["assets"]) == {"/mark.svg", "/api/studies/demo/export/sample.csv"}
    assert content["json"] == source["json"]
    assert source == fixture()
    assert site.verify(write(tmp_path, content, media))[0] == 4


def test_reject_missing_unexpected_and_inconsistent_media(tmp_path):
    raw = fixture()
    with pytest.raises(ValueError, match="missing"):
        site.split(raw, {})
    body, files = site.split(raw, {PHOTO: b"thumb"})
    with pytest.raises(ValueError, match="differ"):
        site.verify(write(tmp_path, body, files | {"data.sqlite3": b"unrelated"}))
    still = body["files"][PHOTO]
    with pytest.raises(ValueError, match="altered"):
        site.verify(write(tmp_path, body, files | {still["file"]: b"pass"}))
    still["bytes"] += 1
    with pytest.raises(ValueError, match="size"):
        site.verify(write(tmp_path, body, files))
    raw["assets"][PHOTO]["type"] = "application/octet-stream"
    with pytest.raises(ValueError, match="Unsupported"):
        site.split(raw, {PHOTO: b"thumb"})


def test_site_requires_the_complete_study_before_rendering_previews():
    with pytest.raises(ValueError, match="public sample"):
        site.thumbnails(fixture())
