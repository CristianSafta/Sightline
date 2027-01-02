"""Exercise the real serial queue and cancel route without models or network requests."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from sightline import astra, gaze
from sightline.app import create_app
from sightline.contracts import Analysis, Layout, Observation
from sightline.media import Movie
from sightline.storage import Conflict, uid


@pytest.fixture
def queue(tmp_path, monkeypatch):
    started, release = Event(), Event()

    def estimate(clip, progress, *, get_key=None):
        started.set()
        assert release.wait(10)
        progress(90)
        return Analysis(
            model="test",
            version="test",
            observations=[
                Observation(start_ms=a, end_ms=b, zone="off", reason="test") for a, b in clip.windows()
            ],
        )

    hosted = Mock(wraps=estimate)
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    monkeypatch.setattr(astra, "analyze", hosted)
    monkeypatch.setattr(gaze, "status", lambda: {"available": True})
    monkeypatch.setattr(gaze, "analyze", estimate)
    with TestClient(
        create_app(tmp_path, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    ) as client:
        store = client.app.state.store
        mid = uid()
        store.add_media(mid, Movie(320, 180, 1000, "0" * 64, 0))
        grid = Layout(corners=((0.4, 0), (1, 0), (1, 1), (0.4, 1)), head=(0, 0, 0.2, 0.2))
        ids = [store.create_study(mid, str(i), grid) for i in range(9)]
        try:
            yield client, ids, started, release, hosted
        finally:
            release.set()


def start(client, sid, method="gaze"):
    revision = client.get("/api/openai/connection").json()["revision"]
    response = client.post(
        f"/api/studies/{sid}/runs",
        json={"method": method, "consent": method == "astra", "revision": revision},
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def drain(client, release):
    release.set()
    # A final task on the same serial executor waits for all earlier callbacks.
    client.app.state.workers.pool.submit(lambda: None).result(timeout=5)


def test_stopping_queued_jobs_immediately_frees_each_slot_once(queue):
    client, ids, started, release, hosted = queue
    start(client, ids[0])
    assert started.wait(5)
    queued = [start(client, sid, "astra") for sid in ids[1:5]]
    for rid in queued:
        for _ in range(2):
            assert client.post(f"/api/runs/{rid}/cancel").status_code == 204
    for sid in ids[1:5]:
        assert client.app.state.store.detail(sid)["runs"][0]["status"] == "cancelled"
        start(client, sid)
    assert client.post(f"/api/studies/{ids[5]}/runs", json={"method": "gaze"}).status_code == 409
    drain(client, release)
    hosted.assert_not_called()
    for sid in ids[1:5]:
        assert {r["status"] for r in client.app.state.store.detail(sid)["runs"]} == {"done", "cancelled"}


def test_disconnect_stops_queued_charges(queue):
    client, ids, started, release, hosted = queue
    start(client, ids[0])
    assert started.wait(5)
    start(client, ids[1], "astra")
    client.delete("/api/openai/connection").raise_for_status()
    drain(client, release)
    hosted.assert_not_called()
    assert "connection changed" in client.app.state.store.detail(ids[1])["runs"][0]["error"]


def test_missing_or_stale_workspace_approval_never_queues(queue):
    client, ids, _, _, hosted = queue
    url = f"/api/studies/{ids[0]}/runs"
    body = {"method": "astra", "consent": True}
    revision = client.get("/api/openai/connection").json()["revision"]
    assert client.post(url, json=body).status_code == 409
    assert client.post(url, json=body | {"revision": revision - 1}).status_code == 409
    assert client.post(url, json=body | {"revision": str(revision)}).status_code == 422
    assert client.app.state.store.detail(ids[0])["runs"] == []
    hosted.assert_not_called()


def test_running_cancellation_keeps_its_slot_during_concurrent_submissions(queue):
    client, ids, started, release, hosted = queue
    rid = start(client, ids[0], "astra")
    assert started.wait(5)
    assert client.post(f"/api/runs/{rid}/cancel").status_code == 204
    assert client.app.state.store.detail(ids[0])["runs"][0]["status"] == "cancelling"

    def submit(sid):
        try:
            client.app.state.workers.submit(sid, "gaze")
            return True
        except Conflict as error:
            assert "queue is full" in str(error)
            return False

    with ThreadPoolExecutor(max_workers=8) as callers:
        assert sum(callers.map(submit, ids[1:])) == 4
    drain(client, release)
    hosted.assert_called_once()
    assert client.app.state.store.detail(ids[0])["runs"][0]["status"] == "cancelled"
    start(client, ids[0])


def test_executor_rejection_leaves_no_active_row_and_allows_an_explicit_retry(queue, monkeypatch):
    client, ids, _, release, _ = queue
    workers = client.app.state.workers
    with monkeypatch.context() as patch:
        patch.setattr(workers.pool, "submit", Mock(side_effect=RuntimeError("unavailable")))
        with pytest.raises(Conflict, match="schedule"):
            workers.submit(ids[0], "gaze")
    assert workers.store.detail(ids[0])["runs"][0]["status"] == "failed"
    start(client, ids[0])
    drain(client, release)
    assert {r["status"] for r in workers.store.detail(ids[0])["runs"]} == {"done", "failed"}


def test_shutdown_waits_for_running_job_and_drops_queued_upload(queue):
    client, ids, started, release, hosted = queue
    workers = client.app.state.workers
    start(client, ids[0])
    assert started.wait(5)
    start(client, ids[1], "astra")
    marker = workers.pool.submit(lambda: None)
    stopped = Event()
    marker.add_done_callback(lambda _: stopped.set())
    with ThreadPoolExecutor(max_workers=1) as caller:
        closing = caller.submit(workers.close)
        try:
            assert stopped.wait(5) and marker.cancelled()
            assert not closing.done()
            with pytest.raises(Conflict, match="shutting down"):
                workers.submit(ids[2], "gaze")
            assert workers.store.detail(ids[2])["runs"] == []
        finally:
            release.set()
        closing.result(timeout=5)
    assert workers.store.detail(ids[0])["runs"][0]["status"] == "done"
    hosted.assert_not_called()
