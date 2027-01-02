"""Regression checks for the release audit. Synthetic movies, isolated library and mock transport."""

import json
from contextlib import contextmanager
from threading import Event, Thread
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest

from e2e.server import fixture
from sightline.contracts import AnalysisError, Layout
from sightline.encounters import cloud, service
from sightline.encounters.models import Reading, Sample, sample_times
from sightline.gaze import provider
from sightline.media import inspect_movie
from tests.test_encounters import URL, completed, create, fake_gaze, session
from tests.test_photos import PREDICT, photo
from tests.test_visit_astra import payload


@pytest.fixture
def trial(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise AssertionError("Network access is disabled for these checks")

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", offline)
    monkeypatch.setattr(service.gaze, "available", lambda: True)
    monkeypatch.setattr(service.detector, "ready", lambda: True)
    monkeypatch.setattr(service, "_local", fake_gaze)
    fixture(tmp_path / "a")
    with session(tmp_path / "library") as client:
        store = client.app.state.store
        with store.uploading() as mid:
            path = store.path(mid)
            path.write_bytes((tmp_path / "a/scene.mp4").read_bytes())
            store.add_media(mid, inspect_movie(path))

        def request(local=True, astra=False):
            return dict(
                media_id=mid,
                request_key=uuid4().hex,
                title="Synthetic audit",
                local=local,
                astra=astra,
                consent=astra,
                revision=client.get("/api/openai/connection").json()["revision"],
            )

        yield client, request, path


@pytest.mark.parametrize("deleted", [True, False])
def test_disconnect_during_upload_stops_new_paid_request(trial, monkeypatch, deleted):
    client, request, _ = trial
    workers = client.app.state.workers
    grid = Layout(corners=((0.4, 0), (1, 0), (1, 1), (0.4, 1)), head=(0, 0, 0.2, 0.2))
    sid = workers.store.create_study(request()["media_id"], "Synthetic", grid)
    sent = []

    def transport(self, req):
        assert req.headers["authorization"] == "Bearer test-session"
        sent.append((req.method, req.url.path))
        if req.method == "DELETE":
            return httpx.Response(200, json={"id": "file-test", "deleted": deleted})
        if req.url.path.endswith("/files"):
            workers.openai.disconnect()
            return httpx.Response(200, json={"id": "file-test"})
        return httpx.Response(400, json={})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", transport)
    response = client.post(
        f"/api/studies/{sid}/runs",
        json={"method": "astra", "consent": True, "revision": request()["revision"]},
    )
    assert response.status_code == 202
    workers.pool.submit(lambda: None).result(timeout=10)
    assert sent == [("POST", "/v1/files")] + [("DELETE", "/v1/files/file-test")] * (1 if deleted else 2)
    run = workers.store.detail(sid)["runs"][0]
    assert run["status"] == "failed" and "connection changed" in run["error"]
    assert ("expiry" in run["error"]) is not deleted


@pytest.mark.parametrize("workflow", ["workspace", "video", "stills", "photos", "select", "label"])
def test_disconnect_after_encoding_prevents_dispatch(trial, monkeypatch, workflow):
    """Disconnect while HTTPX is constructing a request, before its transport sees any bytes."""
    client, request, _ = trial
    workers = client.app.state.workers
    original = httpx.Client.build_request
    built, sent = [], []

    def encode(*args, **kwargs):
        message = original(*args, **kwargs)
        if message.url.host == "api.openai.com":
            built.append(message.url.path)
            workers.openai.disconnect()
        return message

    def transport(self, message):
        sent.append(message.url.path)
        return httpx.Response(409, json={})

    monkeypatch.setattr(httpx.Client, "build_request", encode)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", transport)
    body = request(local=False, astra=True)
    approval = {"consent": True, "revision": body["revision"]}
    if workflow == "workspace":
        grid = Layout(corners=((0.4, 0), (1, 0), (1, 1), (0.4, 1)), head=(0, 0, 0.2, 0.2))
        sid = workers.store.create_study(body["media_id"], "Synthetic", grid)
        workers.submit(sid, "astra", **approval)
        workers.pool.submit(lambda: None).result(timeout=5)
        assert workers.store.detail(sid)["runs"][0]["status"] == "failed"
    elif workflow in {"video", "stills"}:
        url = create(client, body | {"astra_mode": workflow, "video_consent": workflow == "video"})
        assert completed(client, url)["lanes"]["astra"]["status"] == "failed"
    elif workflow == "photos":
        response = client.post(PREDICT, json=photo() | approval | {"method": "astra", "answer": ""})
        assert response.status_code in (409, 422)
    else:
        response = client.post(
            "/api/visit-astra/" + workflow, json=payload(5 if workflow == "label" else 9) | approval
        )
        assert response.status_code in (409, 422)
    assert built == ["/v1/files" if workflow in ("workspace", "video") else "/v1/responses"]
    assert not sent


@pytest.mark.parametrize("mode", ["stills", "video", "workspace"])
def test_changed_movie_never_reaches_provider(trial, monkeypatch, mode):
    client, request, path = trial
    workers = client.app.state.workers
    sent = Mock(side_effect=AssertionError("Unexpected submission"))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", sent)
    path.write_bytes(path.read_bytes() + b"changed")
    body = request(local=False, astra=True)
    if mode == "workspace":
        grid = Layout(corners=((0.4, 0), (1, 0), (1, 1), (0.4, 1)), head=(0, 0, 0.2, 0.2))
        sid = workers.store.create_study(body["media_id"], "Synthetic", grid)
        workers.submit(sid, "astra", consent=True, revision=body["revision"])
        workers.pool.submit(lambda: None).result(timeout=5)
        result = workers.store.detail(sid)["runs"][0]
    else:
        url = create(client, body | {"astra_mode": mode, "video_consent": mode == "video"})
        result = completed(client, url)["lanes"]["astra"]
    assert result["status"] == "failed" and "movie changed" in result["error"]
    sent.assert_not_called()


def test_still_passes_use_one_recording(trial, tmp_path, monkeypatch):
    client, request, path = trial
    fixture(tmp_path / "b", rotated=True)
    other = tmp_path / "b/scene.mp4"
    times = sample_times(3000)
    survey = cloud.survey_packet(path, times)
    picks = json.dumps({"picks": list(range(2, 12))})
    original = {
        "gaze": cloud.gaze_packet(path, times),
        "survey": survey,
        "detail": cloud.detail_packet(path, survey, picks),
    }
    assert survey.pictures != cloud.survey_packet(other, times).pictures
    matches = {}

    def offline_ask(self, packet, get_key):
        get_key()
        self.model = "Synthetic"
        self.requests += 1
        self.frames += len(packet.pictures)
        matches[packet.stage] = packet.pictures == original[packet.stage].pictures
        if packet.stage == "gaze":
            path.write_bytes(other.read_bytes())
            return json.dumps({str(i): dict(cue="eyes", x=200, y=400) for i in range(1, 13)})
        if packet.stage == "survey":
            return picks
        return json.dumps(dict(visibility="clear", moving_camera=False, events=[]))

    monkeypatch.setattr(cloud._Meter, "ask", offline_ask)
    url = create(client, request(local=False, astra=True))
    lane = completed(client, url)["lanes"]["astra"]
    assert matches == {"gaze": True, "survey": True, "detail": True}
    assert lane["status"] == "done"
    video = f"/api/media/{request()['media_id']}/video.mp4"
    for headers in ({}, {"Range": "bytes=0-2047"}):
        assert client.get(video, headers=headers).status_code == 422


def test_replay_and_handoff_use_only_the_original_recording(trial, tmp_path):
    client, request, path = trial
    store = client.app.state.store
    mid = request()["media_id"]
    grid = Layout(corners=((0.4, 0), (1, 0), (1, 1), (0.4, 1)), head=(0, 0, 0.2, 0.2))
    sid = store.create_study(mid, "Synthetic", grid)
    clip = store.clip(sid)
    preview = f"/api/media/{mid}/frame.webp"
    urls = [preview] + [f"/api/studies/{sid}/{name}" for name in ("guide.png", "prompt", "frames.zip")]
    original = {url: client.get(url).raise_for_status().content for url in urls}
    fixture(tmp_path / "b", rotated=True)
    other = tmp_path / "b/scene.mp4"
    inspect_movie(other)
    path.with_suffix(".webp").write_bytes(other.with_suffix(".webp").read_bytes())
    assert path.with_suffix(".webp").read_bytes() != original[preview]
    assert client.get(preview).content == original[preview]
    raw = path.read_bytes()
    path.write_bytes(other.read_bytes())
    for url in urls:
        error = client.get(url)
        assert error.status_code == 422 and "movie changed" in error.json()["detail"]
    with pytest.raises(AnalysisError, match="movie changed"):
        next(provider._samples(clip))
    path.write_bytes(raw)
    for url in urls:
        assert client.get(url).raise_for_status().content == original[url]
    assert client.delete(f"/api/studies/{sid}").status_code == 204
    assert client.get(preview).status_code == 404
    assert client.get(f"/api/media/{mid}/video.mp4").status_code == 404


def test_replay_supports_seeking_and_detects_same_length_edits(trial):
    client, request, path = trial
    url = f"/api/media/{request()['media_id']}/video.mp4"
    raw = path.read_bytes()
    full = client.get(url).raise_for_status()
    assert full.content == raw and full.headers["accept-ranges"] == "bytes"
    size = len(raw)
    for spec, start, end in [
        ("0-1", 0, 2),
        ("9-", 9, size),
        ("-7", size - 7, size),
        (f"2-{size}", 2, size),
    ]:
        response = client.get(url, headers={"Range": f"bytes={spec}", "If-Range": full.headers["etag"]})
        assert response.status_code == 206 and response.content == raw[start:end]
        assert response.headers["content-range"] == f"bytes {start}-{end - 1}/{size}"
        assert int(response.headers["content-length"]) == end - start
    stale = client.get(url, headers={"Range": "bytes=0-1", "If-Range": '"stale"'})
    assert stale.status_code == 200 and stale.content == raw
    multiple = client.get(url, headers={"Range": "bytes=0-1,4-7"})
    assert multiple.status_code == 200 and multiple.content == raw
    assert client.get(url, headers={"Range": "bytes=-"}).status_code == 400
    assert client.get(url, headers={"Range": "bytes=-0"}).status_code == 416
    bad = client.get(url, headers={"Range": f"bytes={size}-"})
    assert bad.status_code == 416 and bad.headers["content-range"] == f"bytes */{size}"
    path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    assert client.get(url, headers={"Range": "bytes=0-1"}).status_code == 422
    path.unlink()
    assert client.get(url).status_code == 422


def test_busy_worker_queues_local_job_while_cloud_can_work(trial, monkeypatch):
    client, request, _ = trial
    workers = client.app.state.workers
    busy, release, sent = Event(), Event(), Event()

    def occupy():
        busy.set()
        release.wait(10)

    def remote(path, times, progress, get_key, digest):
        get_key()
        sent.set()
        return Reading(
            model="Synthetic",
            gaze=[Sample(ms=t, state="unclear") for t in times],
            requests=1,
            frames=len(times),
        )

    monkeypatch.setattr(service, "_astra", remote)
    caller = Thread(target=workers.one_shot, args=(occupy,))
    caller.start()
    try:
        assert busy.wait(5)
        response = client.post(URL, json=request(astra=True))
        assert response.status_code == 202
        url = URL + "/" + response.json()["id"]
        assert sent.wait(5)
        assert client.get(url).json()["lanes"]["local"]["status"] == "queued"
    finally:
        release.set()
        caller.join(timeout=5)
    lanes = completed(client, url)["lanes"]
    assert {item["status"] for item in lanes.values()} == {"done"}


def test_cancelling_queued_work_releases_capacity(trial, monkeypatch):
    client, request, _ = trial
    running, release = Event(), Event()

    def slow(*args):
        running.set()
        release.wait(10)
        return fake_gaze(*args)

    monkeypatch.setattr(service, "_local", slow)
    try:
        create(client, request())
        assert running.wait(5)
        queued = [create(client, request()) for _ in range(3)]
        for url in queued:
            for _ in range(2):
                assert client.post(url + "/cancel").status_code == 204
            assert client.get(url).json()["lanes"]["local"]["status"] == "cancelled"
            assert client.delete(url).status_code == 204
        response = client.post(URL, json=request())
        assert response.status_code == 202, response.text
    finally:
        release.set()


def test_full_shared_worker_rejects_comparison_before_creating_report(trial, monkeypatch):
    client, request, _ = trial
    workers = client.app.state.workers
    release = Event()
    paid = Mock()
    monkeypatch.setattr(service, "_astra", paid)
    try:
        for i in range(5):
            with workers.reserve() as schedule:
                schedule(str(i), lambda: release.wait(10))
        response = client.post(URL, json=request(astra=True))
        assert response.status_code == 409 and "queue is full" in response.text
        assert client.get(URL).json()["total"] == 0
        paid.assert_not_called()
    finally:
        release.set()


def test_failed_local_dispatch_skips_cloud_and_does_not_leak_a_slot(trial, monkeypatch):
    client, request, _ = trial
    workers = client.app.state.workers
    paid = Mock()
    monkeypatch.setattr(service, "_astra", paid)
    with monkeypatch.context() as patch:
        patch.setattr(workers.pool, "submit", Mock(side_effect=RuntimeError("unavailable")))
        for _ in range(5):
            url = create(client, request(astra=True))
            assert {lane["status"] for lane in completed(client, url)["lanes"].values()} == {"failed"}
    paid.assert_not_called()
    assert completed(client, create(client, request()))["lanes"]["local"]["status"] == "done"


def test_cancel_queued_cloud_jobs_but_keep_running_cleanup(trial, monkeypatch):
    client, request, _ = trial
    running, release = Event(), Event()
    calls = []

    def held(path, times, progress, get_key, digest):
        calls.append(get_key())
        running.set()
        release.wait(10)
        get_key()

    monkeypatch.setattr(service, "_astra", held)
    try:
        first = create(client, request(local=False, astra=True))
        assert running.wait(5)
        assert client.post(first + "/cancel").status_code == 204
        assert client.get(first).json()["lanes"]["astra"]["status"] == "cancelling"
        assert client.delete(first).status_code == 409
        blockers = [create(client, request(local=False, astra=True)) for _ in range(3)]
        assert client.post(URL, json=request()).status_code == 409
        for url in blockers:
            assert client.post(url + "/cancel").status_code == 204
            assert client.get(url).json()["lanes"]["astra"]["status"] == "cancelled"
        assert completed(client, create(client, request()))["lanes"]["local"]["status"] == "done"
    finally:
        release.set()
    assert completed(client, first)["lanes"]["astra"]["status"] == "cancelled"
    assert calls == ["test-session"]


def test_cancel_both_queued_lanes_and_admit_replacement(trial, monkeypatch):
    client, request, _ = trial
    local, cloud_busy, release = Event(), Event(), Event()
    calls = []

    def hold_local(*args):
        local.set()
        assert release.wait(10)
        return fake_gaze(*args)

    def hold_cloud(path, times, progress, get_key, digest):
        calls.append(get_key())
        cloud_busy.set()
        assert release.wait(10)
        return Reading(
            model="Synthetic",
            gaze=[Sample(ms=t, state="unclear") for t in times],
            requests=1,
            frames=len(times),
        )

    monkeypatch.setattr(service, "_local", hold_local)
    monkeypatch.setattr(service, "_astra", hold_cloud)
    try:
        first = create(client, request(astra=True))
        assert local.wait(5) and cloud_busy.wait(5)
        queued = [create(client, request(astra=True)) for _ in range(3)]
        for url in queued:
            assert client.post(url + "/cancel").status_code == 204
            lanes = client.get(url).json()["lanes"]
            assert set(lanes) == {"local", "astra"}
            assert all(lane["status"] == "cancelled" for lane in lanes.values())
        replacement = create(client, request(astra=True))
    finally:
        release.set()
    for url in (first, replacement):
        assert all(lane["status"] == "done" for lane in completed(client, url)["lanes"].values())
    assert len(calls) == 2


def test_report_history_uses_three_queries_and_does_not_mix_lanes(trial, monkeypatch):
    client, request, _ = trial
    store = client.app.state.store
    reports = client.app.state.encounters.reports
    mid = request()["media_id"]
    expected = {}
    for i in range(100):
        lanes = (("local",), ("astra",), ("local", "astra"))[i % 3]
        rid, _ = reports.add(uuid4().hex, mid, f"Study {i}", lanes)
        expected[rid] = set(lanes)
    statements = []
    connection = store.connection

    @contextmanager
    def traced():
        with connection() as con:
            con.set_trace_callback(statements.append)
            yield con

    monkeypatch.setattr(store, "connection", traced)
    history = reports.history(limit=100, search="Study")
    assert history["total"] == 100
    assert {item["id"]: set(item["lanes"]) for item in history["items"]} == expected
    assert sum(s.lstrip().upper().startswith("SELECT") for s in statements) == 3
