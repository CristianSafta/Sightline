import json
import re
import threading
import time
from contextlib import contextmanager
from io import BytesIO
from zipfile import ZipFile

import av
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from sightline import gaze
from sightline.app import create_app
from sightline.contracts import Analysis, AnalysisError, Observation
from sightline.gaze import detector, page
from sightline.storage import Store

QUAD = [[0.4, 0.15], [0.96, 0.1], [0.89, 0.88], [0.35, 0.94]]
LAYOUT = {"corners": QUAD, "head": [0.16, 0.15, 0.29, 0.38], "names": {"A1": "=test"}}
HEADERS = {"x-sightline": "1"}


def video_bytes(duration: float = 2.25, fps: int = 24, audio: bool = False):
    buffer = BytesIO()
    with av.open(buffer, "w", format="mp4") as target:
        stream = target.add_stream("libx264", rate=fps)
        stream.codec_context.width, stream.codec_context.height = 320, 180
        stream.codec_context.pix_fmt = "yuv420p"
        target.metadata["title"] = "source metadata should not travel"
        if audio:
            sound = target.add_stream("aac", rate=44100)
        for i in range(round(duration * fps)):
            image = np.full((180, 320, 3), (i * 3) % 200 + 23, dtype=np.uint8)
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            for packet in stream.encode(frame):
                target.mux(packet)
        for packet in stream.encode(None):
            target.mux(packet)
        if audio:
            frame = av.AudioFrame.from_ndarray(
                np.zeros((2, 44100), dtype="float32"), format="fltp", layout="stereo"
            )
            frame.sample_rate = 44100
            for packet in sound.encode(frame) + sound.encode(None):
                target.mux(packet)
    return buffer.getvalue()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(page, "available", lambda: False)
    monkeypatch.setattr(detector, "ready", lambda: False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        gaze, "status", lambda: {"available": False, "device": "cpu", "error": "Offline"}
    )
    with TestClient(
        create_app(tmp_path, demo=None, ui=None), base_url="http://127.0.0.1", headers=HEADERS
    ) as c:
        yield c


def upload(c):
    response = c.post("/api/uploads", files={"file": ("../../evil.mov", video_bytes(audio=True))})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create(c, mid, layout=LAYOUT):
    result = c.post("/api/studies", json={"media_id": mid, "title": "test", "layout": layout})
    assert result.status_code == 201, result.text
    return "/api/studies/" + result.json()["id"]


def test_capabilities_and_progress_do_not_fetch_the_library(client, monkeypatch):
    store = client.app.state.store
    sid = create(client, upload(client)).split("/")[-1]
    rid = store.enqueue(sid, "gaze")
    expected = client.get("/api/catalog").json()
    del expected["studies"]
    monkeypatch.setattr(store, "catalog", lambda: pytest.fail("Unexpected library fetch"))
    assert client.get("/api/capabilities").json() == expected
    for status, value in [("queued", 0), ("running", 47), ("cancelling", 47)]:
        assert client.get("/api/runs/active").json() == [
            {"id": rid, "status": status, "progress": value}
        ]
        if status == "queued":
            store.progress(rid, 47)
        elif status == "running":
            store.cancel(rid)
    store.finish(rid, 0)
    assert client.get("/api/runs/active").json() == []


def test_catalog_uses_two_selects_at_library_scale(client, monkeypatch):
    store = client.app.state.store
    mid = upload(client)
    with store.connection(write=True) as con:
        con.executemany(
            "INSERT INTO studies(id, media_id, created, title, layout, reference, reference_kind) "
            "VALUES (?, ?, ?, 'Test', ?, '[]', 'review')",
            [(str(i), mid, i, json.dumps(LAYOUT)) for i in range(1000)],
        )
        con.executemany(
            "INSERT INTO runs(id, study_id, created, method, status) VALUES (?, ?, ?, 'gaze', 'failed')",
            [(f"run-{i}", str(i), i) for i in range(999)],
        )
    statements = []
    connection = store.connection

    @contextmanager
    def trace():
        with connection() as con:
            con.set_trace_callback(statements.append)
            yield con

    monkeypatch.setattr(store, "connection", trace)
    library = store.catalog()
    assert len(library) == 1000 and library[0]["id"] == "999" and library[0]["runs"] == []
    assert all(item["runs"][0]["id"] == "run-" + item["id"] for item in library[1:])
    assert sum(sql.lstrip().upper().startswith("SELECT") for sql in statements) == 2


def test_blind_handoff_matches_keys_and_hides_reviews(client):
    path = create(client, upload(client))
    original = client.get(path + "/frames.zip")
    assert original.status_code == 200
    assert original.headers["content-type"] == "application/zip"
    assert "no-store" in original.headers["cache-control"]
    with ZipFile(BytesIO(original.content)) as archive:
        assert sorted(name for name in archive.namelist() if not name.startswith("frames/")) == [
            "frames.json",
            "guide.png",
            "prompt.txt",
        ]
        info = json.loads(archive.read("frames.json"))
        assert [row["requested_ms"] for row in info["frames"]] == [*range(0, 2250, 250), 2125]
        for row in info["frames"]:
            assert abs(row["requested_ms"] - row["actual_ms"]) <= 42
            pixels = cv2.imdecode(np.frombuffer(archive.read(row["file"]), dtype=np.uint8), 1)
            assert pixels.shape == (180, 320, 3)
        prompt = archive.read("prompt.txt").decode()
        assert info["check"] in prompt and '"2125"' in prompt
        assert "=test" not in prompt and "source metadata should not travel" not in prompt
        assert archive.read("guide.png") == client.get(path + "/guide.png").content
    assert client.put(path + "/reference", json={"revision": 0, "values": ["B1"] * 5}).status_code == 200
    assert client.get(path + "/frames.zip").content == original.content


def test_full_lifecycle(client, tmp_path):
    c = client
    assert c.get("/api/catalog").json() == {
        "studies": [],
        "photo_study": False,
        "astra": False,
        "visit_astra": False,
        "encounter_video": True,
        "encounter_shelf": True,
        "astra_every_frame": True,
        "astra_gaze": {
            "rates": {"standard": 1, "detailed": 2, "high": 4, "every": 12},
            "single_limit": 216,
        },
        "local_every_frame": True,
        "page": False,
        "gaze": False,
        "detector": False,
        "device": "cpu",
        "gaze_error": "Offline",
    }
    mid = upload(c)
    with av.open(tmp_path / f"{mid}.mp4") as clip:
        assert not clip.streams.audio and "title" not in clip.metadata
        assert clip.streams.video[0].average_rate == 12
        frames = list(clip.decode(video=0))
        assert len(frames) == 27
        assert abs(frames[12].to_ndarray(format="rgb24").mean() - 95) < 4
    assert c.get(f"/api/media/{mid}/video.mp4", headers={"Range": "bytes=0-10"}).status_code == 206
    path = create(c, mid)
    assert c.delete("/api/uploads/" + mid).status_code == 409
    assert c.get(path).json()["windows"][-1] == [2000, 2250]
    guide = c.get(path + "/guide.png")
    assert cv2.imdecode(np.frombuffer(guide.content, dtype=np.uint8), 1).shape == (180, 320, 3)
    prompt = c.get(path + "/prompt").json()["prompt"]
    assert "=test" not in prompt
    check = re.search(r'"check" to "([a-f0-9]{16})"', prompt)[1]
    samples = {
        "250": "A1.head",
        "750": "A1.head",
        "1250": "off",
        "1750": "unknown.moving",
        "2125": "A3.eyes",
    }
    answer = json.dumps({"check": check, "samples": samples})
    r = c.post(path + "/runs", json={"method": "manual", "answer": answer})
    assert r.status_code == 202
    rid = r.json()["id"]
    assert c.get(path).json()["runs"][0]["metrics"]["coverage"] is None
    ref = {"revision": 0, "values": ["A1", "A2", "off", "B2", None]}
    updated = c.put(path + "/reference", json=ref).json()
    metrics = updated["runs"][0]["metrics"]
    assert metrics["on_shelf_ms"] == 1250
    assert metrics["coverage"] == 3 / 4
    assert metrics["accuracy"] == 2 / 3
    assert metrics["dwell_delta_ms"] == -500
    assert c.put(path + "/reference", json=ref).status_code == 409
    assert c.put(path + "/reference", json={"revision": 1, "values": ["D3"] * 5}).status_code == 422
    assert c.get(path + f"/export/{rid}.json").json()["run"]["result"]["model"] == "Manual import"
    csv = c.get(path + f"/export/{rid}.csv").text
    assert "'=test" in csv and len(csv.splitlines()) == 6
    second = create(c, mid, {**LAYOUT, "rows": 3})
    assert c.post(second + "/runs", json={"method": "manual", "answer": answer}).status_code == 422
    assert c.get(second).json()["runs"] == []
    assert c.delete(path).status_code == 204
    assert (tmp_path / f"{mid}.mp4").exists()
    assert c.get(path).status_code == 404
    assert c.delete(second).status_code == 204
    assert not list(tmp_path.glob("*.mp4")) and not list(tmp_path.glob("*.webp"))


def test_safety(client, tmp_path):
    c = client
    assert c.get("/api/catalog", headers={"Host": "untrusted.test"}).status_code == 400
    assert c.post("/api/uploads", headers={"Origin": "https://site.test"}).status_code == 403
    assert c.post("/api/uploads", headers={"x-sightline": ""}).status_code == 403
    for payload in (b"bad", b"1234ftypbad", video_bytes(0.25)):
        assert c.post("/api/uploads", files={"file": ("bad.mp4", payload)}).status_code == 422
    assert not list(tmp_path.glob("*.mp4"))
    mid = upload(c)
    assert c.delete("/api/uploads/" + mid).status_code == 204
    assert c.get(f"/api/media/{mid}/frame.webp").status_code == 404
    study = create(c, upload(c))
    assert c.post(study + "/runs", json={"method": "astra"}).status_code == 422
    assert c.post(study + "/runs", json={"method": "astra", "consent": True}).status_code == 409
    assert c.post(study + "/runs", json={"method": "astra", "consent": "yes"}).status_code == 422
    assert c.post(study + "/runs", json={"method": "gaze"}).status_code == 409


def wait_status(c, path, status):
    for _ in range(100):
        run = c.get(path).json()["runs"][0]
        if run["status"] == status:
            return run
        time.sleep(0.03)
    pytest.fail(str(run))


def test_job_controls(client, monkeypatch):
    wait, started = threading.Event(), threading.Event()

    def estimate(clip, progress):
        progress(30)
        started.set()
        assert wait.wait(5)
        progress(70)
        return Analysis(
            model="test",
            version="test",
            observations=[
                Observation(start_ms=a, end_ms=b, zone="off", reason="test") for a, b in clip.windows()
            ],
        )

    c = client
    path = create(c, upload(c))
    monkeypatch.setattr(gaze, "status", lambda: {"available": True, "device": "cpu", "error": None})
    monkeypatch.setattr(gaze, "analyze", estimate, raising=False)
    body = {"method": "gaze"}
    rid = c.post(path + "/runs", json=body).json()["id"]
    assert started.wait(5)
    assert c.post(path + "/runs", json=body).status_code == 409
    assert c.delete(path).status_code == 409
    assert c.post(f"/api/runs/{rid}/cancel").status_code == 204
    wait.set()
    wait_status(c, path, "cancelled")
    assert c.delete(f"/api/runs/{rid}").status_code == 204
    assert c.post(path + "/runs", json=body).status_code == 202
    assert wait_status(c, path, "done")["progress"] == 100

    def fail(*args):
        raise AnalysisError("Visible failure")

    monkeypatch.setattr(gaze, "analyze", fail)
    c.post(path + "/runs", json=body)
    assert wait_status(c, path, "failed")["error"] == "Visible failure"


def test_recovery(client, tmp_path):
    sid = create(client, upload(client)).split("/")[-1]
    client.app.state.store.enqueue(sid, "astra")
    assert Store(tmp_path).detail(sid)["runs"][0]["status"] == "failed"
