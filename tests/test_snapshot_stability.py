"""A synthetic installation time must never become part of the portable evidence."""

import base64
import gzip
import hashlib
import json
import re
from itertools import count

from scripts import showcase
from sightline import demo, storage


def test_standalone_media_is_lossless_and_keeps_site_snapshot_unchanged():
    raw = {
        "/mark.svg": ("image/svg+xml", b"<svg/>"),
        "/photo": ("image/webp", b"\0\0\0I" + bytes(range(256))),  # Base85 begins with 0000<
        "/export.csv": ("text/csv", b"zone,ms\r\nA1,500\r\n"),
        "/pose.wasm": ("application/wasm", b"\0asm\x01\0\0\0"),
        "/notices.txt": ("text/plain", b"credits"),
    }
    assets = {path: {"type": mime, "data": showcase.encoded(body)} for path, (mime, body) in raw.items()}
    data = {"assets": assets, "json": {"/route": [1, 2]}}
    original = json.dumps(data)
    packed, landing, remaining = showcase._standalone(data)
    assert json.dumps(data) == original
    assert packed["json"] == data["json"]
    assert packed["assets"]["/mark.svg"] == assets["/mark.svg"]
    blocks = dict(
        re.findall(
            r'<script type="application/octet-stream" id="([^"]+)">([^<]*)</script>', landing + remaining
        )
    )
    assert len(blocks) == len(raw) - 1
    for path, item in packed["assets"].items():
        if path == "/mark.svg":
            continue
        body = base64.b85decode(blocks[item["base85"]].replace(":", "<"))
        if item.get("encoding") == "gzip":
            body = gzip.decompress(body)
        assert (item["type"], body) == raw[path]


def test_offline_report_and_pair_can_start_before_other_media_without_changing_the_site(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    script = 'document.title = "Sightline · review"'
    (assets / "demo.js").write_text(script, encoding="utf-8")
    (assets / "demo.css").write_text("body{margin:0}", encoding="utf-8")
    paths = {
        "/mark.svg": "image/svg+xml",
        "/api/photo-study/demo/250.jpg": "image/jpeg",
        "/api/encounters/example/frame.webp": "image/webp",
        "/api/encounters/example/video.mp4": "video/mp4",
        "/api/interactions/moment-02.webp": "image/webp",
        "/api/interactions/visit-B-gripA.mp4": "video/mp4",
        "/api/interactions/visit-A-reachB.mp4": "video/mp4",
        "/api/interactions/cues-01.webp": "image/webp",
        "/notices.txt": "text/plain",
    }
    data = {
        "assets": {p: {"type": mime, "data": showcase.encoded(p.encode())} for p, mime in paths.items()},
        "json": {"/api/catalog": {"title": "</script>"}},
    }
    packed, first, rest = showcase._standalone(data)
    page = showcase.inline_html(packed, landing=first, remaining=rest, dist=tmp_path)
    module = f'<script type="module" async>{script}</script>'
    before, after = page.split(module)
    assert 'id="sightline-demo">' in before
    assert 'title":"\\u003c/script>' in before
    assert "connect-src 'none'" in before
    digest = showcase.encoded(hashlib.sha256(script.encode()).digest())
    assert f"script-src 'sha256-{digest}'" in before
    early = {
        "/notices.txt",
        "/api/encounters/example/frame.webp",
        "/api/encounters/example/video.mp4",
        "/api/interactions/moment-02.webp",
        "/api/interactions/visit-A-reachB.mp4",
    }
    for path, item in packed["assets"].items():
        if path != "/mark.svg":
            tag = f'id="{item["base85"]}"'
            assert page.count(tag) == 1
            assert tag in (before if path in early else after)
    site = showcase.inline_html({**data, "files": {"/example": {}}}, dist=tmp_path)
    assert "connect-src 'self'" in site
    assert f'<script type="module">{script}</script>' in site


def test_static_snapshot_survives_tied_and_backwards_clocks(monkeypatch):
    # The Python tests can run before pnpm install or a frontend build. Compare
    # media by digest so two full sets of base64 movies need not stay in memory.
    monkeypatch.setattr(showcase, "third_party", lambda: "test")
    monkeypatch.setattr(showcase, "encoded", lambda payload: hashlib.sha256(payload).hexdigest())

    def build(start, step):
        clock = count(start, step).__next__
        monkeypatch.setattr(storage, "now", clock)
        monkeypatch.setattr(demo, "now", clock)
        return showcase.snapshot(showcase.ROOT / "demo")

    first = build(100_000, 0)
    second = build(200_000, -10)
    assert json.dumps(first) == json.dumps(second)
    routes = first["json"]
    assert {path for path in routes if path.startswith("/api/encounters")} == {
        "/api/encounters/example",
        *(f"/api/encounters/example/{case}/{mode}" for case in "ABCD" for mode in ("stills", "video")),
    }
    assert routes["/api/encounters/example"] == json.loads(
        (showcase.ROOT / "demo/encounters/report.json").read_bytes()
    )
    assert {path for path in first["assets"] if path.startswith("/api/encounters")} == {
        "/api/encounters/example/video.mp4",
        "/api/encounters/example/frame.webp",
        "/api/encounters/example/b.mp4",
        "/api/encounters/example/c.mp4",
        "/api/encounters/example/d.mp4",
        "/api/encounters/example/repeat.webp",
        *(f"/api/encounters/example/scene-{stage}.webp" for stage in ("grip", "carry", "release")),
        *(
            f"/api/encounters/example/repeat-{film}-{stage}.webp"
            for film in "cd"
            for stage in ("end", "grasp")
        ),
        *(f"/api/encounters/example/shopbench-{pose}.webp" for pose in ("rest", "same", "other")),
        *(f"/api/encounters/example/shopbench-stop-{kind}.mp4" for kind in ("original", "revised")),
    }
    studies = routes["/api/catalog"]["studies"]
    assert [s["id"] for s in studies] == list(storage.SAMPLES.values())
    for entry in studies:
        base = "/api/studies/" + entry["id"]
        study = routes[base]
        assert entry["created"] == study["created"] == study["media"]["created"] == 0
        assert [r["id"] for r in entry["runs"]] == [r["id"] for r in study["runs"]]
        assert [r["source"] for r in entry["runs"][:2]] == ["codex_video_review", "codex_frame_review"]
        for run in study["runs"]:
            export = routes[base + "/export/" + run["id"] + ".json"]
            assert export["created"] == export["media"]["created"] == run["created"] == 0
            assert export["run"] == run
    for side in ("first", "second"):
        study = routes["/api/sensitivity"][side]
        assert study == routes["/api/studies/" + study["id"]]
