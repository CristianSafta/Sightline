"""Integration tests exercise a real SQLite store, the encoder and worker boundaries."""

import hashlib
import threading
import time
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from sightline.app import create_app
from sightline.contracts import AnalysisError
from sightline.encounters import service
from sightline.encounters.models import Event, Reading, Sample, sample_times
from sightline.encounters.repository import Reports

URL = "/api/encounters"
REFERENCE = Path(__file__).resolve().parents[1] / "demo" / "customer" / "visit-A-reachB.mp4"


def session(home):
    return TestClient(
        create_app(home, demo=None, ui=None, visit_key="test-session"),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    )


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(service.gaze, "available", lambda: True)
    monkeypatch.setattr(service.detector, "ready", lambda: True)
    monkeypatch.setattr(service, "_astra", lambda *_: pytest.fail("Unexpected provider call"))
    monkeypatch.setattr(service, "_local", lambda *_: pytest.fail("Unexpected local call"))
    with session(tmp_path) as c:
        yield c


def prepare(client):
    response = client.post("/api/uploads", files={"file": ("private-title.mp4", REFERENCE.read_bytes())})
    assert response.status_code == 201, response.text
    return dict(
        request_key=uuid4().hex,
        media_id=response.json()["id"],
        title="Berry or apple",
        local=True,
        astra=True,
        consent=True,
        revision=client.get("/api/openai/connection").json()["revision"],
    )


def create(client, params):
    response = client.post(URL, json=params)
    assert response.status_code == 202, response.text
    return f"{URL}/{response.json()['id']}"


def completed(client, path):
    for _ in range(250):
        report = client.get(path).json()
        if all(lane["status"] in ("done", "failed", "cancelled") for lane in report["lanes"].values()):
            return report
        time.sleep(0.02)
    raise AssertionError("Processing did not stop")


def fake_gaze(path, times, progress, digest):
    progress(30, "Detecting")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    return Reading(model="Gaze-LLE", gaze=[Sample(ms=t, state="target", x=0.4, y=0.5) for t in times])


def test_qr_movies_are_bundled_read_only_examples(client):
    for clip in ("apple-return", "berry-return", "berry-hold"):
        response = client.get(f"/qr/{clip}.mp4", headers={"Range": "bytes=0-31"})
        assert response.status_code == 206
        assert response.headers["content-type"] == "video/mp4"
        assert response.content[4:8] == b"ftyp"
    assert client.get("/qr/other.mp4").status_code == 404
    assert client.get(URL).json()["total"] == 0


def test_shelf_is_optional_validated_and_belongs_to_one_report(client, monkeypatch):
    monkeypatch.setattr(service, "_local", fake_gaze)
    params = prepare(client) | {"astra": False, "consent": False}
    shelf = {
        "source": "photo",
        "rows": 2,
        "cols": 2,
        "corners": [[0.1, 0.1], [0.9, 0.2], [0.9, 0.9], [0.1, 0.8]],
        "camera": {"width_m": 0.78, "height_m": 0.38, "focal_px": 1955.6},
    }
    for bad in [
        {"rows": 0},
        {"cols": 5},
        {"source": "guessed"},
        {"image": "private-photo"},
        {"corners": shelf["corners"][::-1]},
        {"corners": [[0, 0]] * 4},
        {"camera": shelf["camera"] | {"focal_px": -1}},
    ]:
        assert client.post(URL, json=params | {"shelf": shelf | bad}).status_code == 422
    path = create(client, params | {"shelf": shelf})
    result = completed(client, path)
    assert result["shelf"] == shelf
    assert "shelf" not in client.get(URL).json()["items"][0]
    assert path == create(client, params | {"shelf": shelf})
    assert client.post(URL, json=params).status_code == 409
    second = completed(client, create(client, params | {"request_key": uuid4().hex}))
    assert second["shelf"] is None
    assert result["lanes"]["local"]["result"] == second["lanes"]["local"]["result"]
    assert result["lanes"]["local"]["status"] == "done"


def test_page_runs_without_gazelle_and_persists_its_own_selection(client, monkeypatch):
    calls = []

    def page_local(path, times, progress, digest, *, local_model):
        calls.append(local_model)
        return Reading(model="PaGE", gaze=[Sample(ms=t, state="away") for t in times], frames=len(times))

    monkeypatch.setattr(service, "_local", page_local)
    monkeypatch.setattr(service.gaze, "available", lambda: False)
    monkeypatch.setattr(service.page, "available", lambda: False)
    params = prepare(client) | {
        "astra": False,
        "consent": False,
        "local_model": "page",
        "local_every_frame": True,
    }
    assert client.post(URL, json=params).status_code == 409
    assert client.post(URL, json=params | {"local_model": "unknown"}).status_code == 422
    assert (
        client.post(
            URL,
            json=params | {"local": False, "astra": True, "consent": True, "local_every_frame": False},
        ).status_code
        == 422
    )
    monkeypatch.setattr(service.page, "available", lambda: True)
    assert client.get("/api/catalog").json()["page"] is True
    path = create(client, params)
    report = completed(client, path)
    assert report["local_model"] == "page"
    assert report["lanes"]["local"]["result"]["model"] == "PaGE"
    assert report["lanes"]["local"]["gaze_count"] == 84
    assert client.get(URL).json()["items"][0]["local_model"] == "page"
    assert create(client, params) == path
    assert client.post(URL, json=params | {"local_model": "gazelle"}).status_code == 409
    assert calls == ["page"]


def test_every_frame_changes_only_the_local_schedule(client, monkeypatch):
    def local(path, times, progress, digest):
        return Reading(
            model="local", gaze=[Sample(ms=t, state="away") for t in times], frames=len(times)
        )

    def astra(path, times, progress, get_key, digest):
        return Reading(
            model="cloud",
            gaze=[Sample(ms=t, state="unclear") for t in times],
            events=[],
            frames=60,
            requests=3,
        )

    monkeypatch.setattr(service, "_local", local)
    monkeypatch.setattr(service, "_astra", astra)
    assert client.get("/api/catalog").json()["local_every_frame"] is True
    params = prepare(client) | {"local_every_frame": True}
    assert client.post(URL, json=params | {"local": False}).status_code == 422
    path = create(client, params)
    report = completed(client, path)
    assert report["local_every_frame"] is True
    assert client.get(URL).json()["items"][0]["local_every_frame"] is True
    for lane in ("local", "astra"):
        ticks = [s["ms"] for s in report["lanes"][lane]["result"]["gaze"]]
        assert ticks == sample_times(report["duration_ms"], every_frame=lane == "local")
        assert len(ticks) == (84 if lane == "local" else 12)
    assert path == create(client, params)
    assert client.post(URL, json=params | {"local_every_frame": False}).status_code == 409


def test_every_frame_requires_the_complete_local_clock():
    times = sample_times(45000, every_frame=True)
    assert len(times) == 540 and times[-1] == 44917
    samples = [Sample(ms=t, state="unclear") for t in times]
    dense = Reading(model="local", gaze=samples, frames=540)
    dense.checked(45000, "local", every_frame=True)
    with pytest.raises(ValueError):
        dense.checked(45000, "local")
    with pytest.raises(ValueError):
        dense.checked(45000, "astra", every_frame=True)
    with pytest.raises(ValueError):
        Reading(model="local", gaze=samples[1:], frames=539).checked(45000, "local", every_frame=True)


def test_same_file_concurrent_readings_once_persistence_and_removal(client, monkeypatch, tmp_path):
    both = threading.Barrier(2, timeout=4)
    calls = []

    def local(path, times, progress, digest):
        both.wait()
        calls.append((path, times))
        return fake_gaze(path, times, progress, digest)

    def astra(path, times, progress, get_key, digest):
        both.wait()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        assert get_key() == "test-session"
        calls.append((path, times))
        return Reading(
            model="test",
            gaze=[Sample(ms=t, state="unclear") for t in times],
            events=[
                Event(
                    kind="lift",
                    product="Berry",
                    ms=2000,
                    evidence_ms=[1500, 2000],
                    detail="Bottle lifted.",
                )
            ],
            frames=60,
            requests=3,
        )

    monkeypatch.setattr(service, "_local", local)
    monkeypatch.setattr(service, "_astra", astra)
    data = prepare(client)
    path = create(client, data)
    assert path == create(client, data)
    assert client.post(URL, json={**data, "title": "different"}).status_code == 409
    result = completed(client, path)
    assert len(calls) == 2 and calls[0] == calls[1]
    assert result["lanes"]["local"]["mapped"] == 12
    assert result["lanes"]["local"]["event_count"] is None
    assert result["lanes"]["astra"]["event_count"] == 1
    assert result["lanes"]["astra"]["result"]["events"][0]["product"] == "Berry"
    assert "private-title" not in str(result) and "test-session" not in str(result)
    assert client.delete("/api/uploads/" + data["media_id"]).status_code == 409
    report2 = create(client, {**data, "title": "Other", "request_key": uuid4().hex})
    completed(client, report2)
    history = client.post(URL + "/search", json={"search": "APPLE"}).json()
    assert history["total"] == 1 and "result" not in history["items"][0]["lanes"]["astra"]
    assert client.get(URL + "?limit=1").json()["total"] == 2
    assert client.delete(report2).status_code == 204
    video = calls[0][0]
    assert video.is_file()
    store = client.app.state.store
    with store.connection(write=True) as con:
        con.execute("UPDATE media SET created=0")
    store.expire_uploads()
    assert video.is_file()
    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404
    assert not video.exists() and not video.with_suffix(".webp").exists()
    assert len(calls) == 4


def test_restart_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(service.gaze, "available", lambda: True)
    monkeypatch.setattr(service.detector, "ready", lambda: True)
    monkeypatch.setattr(service, "_local", fake_gaze)
    with session(tmp_path) as client:
        data = prepare(client)
        path = create(client, {**data, "astra": False})
        result = completed(client, path)
        # Simulate an interruption without creating an actual paid job.
        interrupted, _ = Reports(client.app.state.store).add(
            uuid4().hex, data["media_id"], "interrupted", ("astra",)
        )
    with session(tmp_path) as reopened:
        assert reopened.get(path).json() == result
        assert reopened.get(f"{URL}/{interrupted}").json()["lanes"]["astra"]["status"] == "failed"
        assert reopened.delete(f"{URL}/{interrupted}").status_code == 204
        assert reopened.delete(path).status_code == 204
        assert reopened.get(path).status_code == 404


def test_history_distinguishes_missing_gaze_from_twelve_unclear_samples(client, monkeypatch):
    def remote(path, times, progress, get_key, digest):
        gaze = [] if not calls else [Sample(ms=t, state="unclear") for t in times]
        calls.append(path)
        return Reading(model="test", gaze=gaze, events=[])

    calls = []
    monkeypatch.setattr(service, "_astra", remote)
    data = {**prepare(client), "local": False}
    first = completed(client, create(client, data))
    second = completed(client, create(client, {**data, "request_key": uuid4().hex}))
    history = {r["id"]: r["lanes"]["astra"] for r in client.get(URL).json()["items"]}
    for report, expected in [(first, 0), (second, 12)]:
        row = history[report["id"]]
        assert "result" not in row and row["mapped"] == row["event_count"] == 0
        assert row["gaze_count"] == report["lanes"]["astra"]["gaze_count"] == expected


def test_deleted_request_cannot_charge_again_while_clip_is_shared(tmp_path, monkeypatch):
    calls = []

    def remote(path, times, progress, get_key, digest):
        calls.append(path)
        return Reading(model="test", gaze=[Sample(ms=t, state="away") for t in times], events=[])

    monkeypatch.setattr(service, "_astra", remote)
    with session(tmp_path) as client:
        data = {**prepare(client), "local": False}
        first = create(client, data)
        completed(client, first)
        second = create(client, {**data, "request_key": uuid4().hex})
        completed(client, second)
        assert client.delete(first).status_code == 204
        assert calls[0].is_file()
        assert client.post(URL, json=data).status_code == 409
    with session(tmp_path) as client:
        assert client.post(URL, json=data).status_code == 409
        assert len(calls) == 2
        assert client.delete(second).status_code == 204
        assert not calls[0].exists()
        with client.app.state.store.connection() as con:
            assert con.execute("SELECT count(*) FROM retired_encounter_requests").fetchone()[0] == 0


def test_guardrails_and_stale_connection(client, monkeypatch):
    data = prepare(client)
    for patch in (
        {"consent": False},
        {"revision": None},
        {"local": False, "astra": False},
        {"local": "true"},
        {"title": " "},
        {"media_id": "../other"},
        {"next": 42},
        {"title": "sk-" + "a" * 30},
        {"revision": 2},
    ):
        assert client.post(URL, json={**data, **patch}).status_code == 422
    assert client.post(URL, json=data, headers={"origin": "https://example.com"}).status_code == 403
    assert client.delete("/api/openai/connection").status_code == 200
    assert client.post(URL, json={**data, "revision": data["revision"] + 1}).status_code == 409
    monkeypatch.setattr(service.detector, "ready", lambda: False)
    assert client.post(URL, json={**data, "astra": False}).status_code == 409
    assert client.get(URL).json()["total"] == 0


def test_partial_result_survives_network_failure(client, monkeypatch):
    monkeypatch.setattr(service, "_local", fake_gaze)

    def failure(*args):
        raise RuntimeError("private error")

    monkeypatch.setattr(service, "_astra", failure)
    data = prepare(client)
    result = completed(client, create(client, data))
    assert result["lanes"]["astra"]["status"] == "failed" and "private error" not in str(result)
    assert result["lanes"]["local"]["result"]["model"] == "Gaze-LLE"
    assert result["lanes"]["local"]["result"]["events"] is None


@pytest.mark.parametrize("action", ["cancel", "disconnect"])
def test_stop_before_second_request(client, monkeypatch, action):
    ready, resume = threading.Event(), threading.Event()
    requests = []

    def remote(path, times, progress, get_key, digest):
        requests.append(get_key())
        ready.set()
        assert resume.wait(3)
        requests.append(get_key())
        raise AnalysisError("Second request should not run.")

    monkeypatch.setattr(service, "_astra", remote)
    path = create(client, {**prepare(client), "local": False})
    assert ready.wait(2)
    try:
        assert client.delete(path).status_code == 409
        if action == "cancel":
            assert client.post(path + "/cancel").status_code == 204
        else:
            assert client.delete("/api/openai/connection").status_code == 200
    finally:
        resume.set()
    lane = completed(client, path)["lanes"]["astra"]
    assert lane["status"] == ("cancelled" if action == "cancel" else "failed")
    assert len(requests) == 1 and lane["result"] is None


def test_contract():
    for duration in (1000, 1083, 2083, 45000):
        ticks = sample_times(duration)
        assert ticks == sorted(set(ticks)) and ticks[0] == 0 and len(ticks) == 12
        assert 82 <= duration - ticks[-1] <= 84
    with pytest.raises(ValidationError):
        Sample(ms=0, state="unclear", x=0.3, y=0.4)
    with pytest.raises(ValidationError):
        Sample(ms=0, state="target", x=0.3)
    with pytest.raises(ValidationError):
        Event(ms=0, kind="attempt", evidence_ms=[50], detail="Attempt")
    with pytest.raises(ValueError):
        Reading(model="test", gaze=[], events=[]).checked(2000, "local")
    with pytest.raises(ValueError):
        Reading(model="test", gaze=[Sample(ms=1, state="away")]).checked(2000, "astra")


def test_external_link_opens_only_the_application_document(client):
    navigation = {
        "sec-fetch-site": "cross-site",
        "sec-fetch-dest": "document",
        "sec-fetch-mode": "navigate",
    }
    # No static UI is mounted in this fixture. A document navigation can reach routing.
    assert client.get("/", headers=navigation).status_code == 404
    assert client.get("/api/encounters", headers=navigation).status_code == 403
    assert client.get("/", headers={**navigation, "sec-fetch-dest": "iframe"}).status_code == 403
    assert client.post("/api/encounters/search", json={}, headers=navigation).status_code == 403


def test_video_requires_distinct_consent_and_preserves_mode_in_history(client, monkeypatch):
    from sightline.encounters.models import VideoAudit, gaze_plan

    assert client.get("/api/catalog").json()["encounter_video"] is True
    assert client.get("/api/catalog").json()["astra_every_frame"] is True
    params = prepare(client) | {"astra_mode": "video", "local": False}
    assert client.post(URL, json=params).status_code == 422
    params["video_consent"] = True
    for changes in [
        {"consent": False},
        {"local": True, "astra": False},
        {"astra_mode": "stills"},
        {"astra_mode": "other"},
        {"revision": None},
        {"video_consent": 1},
        {"astra_every_frame": 1},
        {"astra_density": "always"},
        {"astra_density": "high", "astra_every_frame": True},
        {"astra_density": "high", "astra_mode": "stills", "video_consent": False},
        {"astra_requests": True},
        {"astra_requests": 3},
        {"astra_every_frame": True, "astra_mode": "stills", "video_consent": False},
        {"astra_every_frame": True, "video_consent": False},
    ]:
        assert client.post(URL, json=params | changes).status_code == 422
    calls = []

    def video(path, times, progress, get_key, digest, *, every_frame, density):
        assert get_key() == "test-session"
        assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
        mode = "every" if every_frame else density
        plan = gaze_plan(7000, mode)
        times = plan[0]
        calls.append((mode, len(times)))
        return Reading(
            model="Astra",
            gaze=[Sample(ms=t, state="unclear") for t in times],
            events=[],
            requests=1,
            frames=len(times),
            video=VideoAudit(density=mode, reads=2, full_ms=times, gaze_ms=times, remote_deleted=True),
        )

    monkeypatch.setattr(service, "_video", video)
    assert client.post(URL, json=params | {"astra_requests": 2}).status_code == 409
    assert not calls
    path = create(client, params)
    assert create(client, params) == path
    report = completed(client, path)
    assert report["astra_mode"] == "video"
    assert report["astra_every_frame"] is False
    assert report["lanes"]["astra"]["result"]["video"]["remote_deleted"]
    assert client.get(URL).json()["items"][0]["astra_mode"] == "video"
    clash = params | {"astra_mode": "stills", "video_consent": False}
    assert client.post(URL, json=clash).status_code == 409
    dense = params | {"astra_every_frame": True}
    assert client.post(URL, json=dense).status_code == 409
    dense["request_key"] = uuid4().hex
    second = create(client, dense)
    assert create(client, dense) == second
    saved = completed(client, second)
    assert saved["astra_every_frame"] is True
    assert saved["local_every_frame"] is False
    assert saved["lanes"]["astra"]["status"] == "done"
    history = {r["id"]: r for r in client.get(URL).json()["items"]}
    assert history[saved["id"]]["astra_every_frame"] is True
    assert history[report["id"]]["astra_every_frame"] is False
    assert history[saved["id"]]["astra_density"] == "every"
    assert history[report["id"]]["astra_density"] == "standard"
    high = params | {"astra_density": "high"}
    assert client.post(URL, json=high).status_code == 409
    high["request_key"] = uuid4().hex
    report = completed(client, create(client, high))
    assert report["astra_density"] == "high"
    assert len(report["lanes"]["astra"]["result"]["gaze"]) == 28
    assert calls == [("standard", 12), ("every", 84), ("high", 28)]


def test_split_video_requires_two_request_approval_before_scheduling(client, monkeypatch):
    from sightline.encounters.models import VideoAudit, gaze_plan

    params = prepare(client) | {
        "local": False,
        "astra_mode": "video",
        "video_consent": True,
        "astra_every_frame": True,
    }
    # Only exercise the API and persistence boundary. The video reader is a double.
    duration = 19167
    with client.app.state.store.connection(write=True) as con:
        con.execute("UPDATE media SET duration_ms=? WHERE id=?", (duration, params["media_id"]))
    calls = []

    def partial(path, times, progress, get_key, digest, *, every_frame, density):
        calls.append(every_frame)
        first, second = gaze_plan(duration, "every")
        return Reading(
            model="Astra",
            requests=2,
            frames=len(first),
            events=[],
            gaze=[Sample(ms=t, state="unclear") for t in first + second],
            video=VideoAudit(
                density="every",
                verified_requests=1,
                reads=3,
                full_ms=first,
                gaze_ms=first + [None] * len(second),
                remote_deleted=True,
            ),
        )

    monkeypatch.setattr(service, "_video", partial)
    for extras in ({}, {"astra_requests": 1}):
        rejected = client.post(URL, json=params | extras)
        assert rejected.status_code == 409 and "2 paid" in rejected.text
    assert client.get(URL).json()["total"] == 0 and not calls
    approved = params | {"astra_requests": 2}
    path = create(client, approved)
    assert create(client, approved) == path
    lane = completed(client, path)["lanes"]["astra"]
    assert lane["status"] == "done" and lane["gaze_count"] == 230
    assert lane["incomplete_video"] is True and calls == [True]
    assert client.get(URL).json()["items"][0]["lanes"]["astra"]["incomplete_video"] is True


def test_existing_reports_migrate_without_new_video_consent(client, monkeypatch):
    from sightline.encounters.repository import recover

    params = prepare(client) | {"astra": False, "consent": False}
    monkeypatch.setattr(service, "_local", fake_gaze)
    path = create(client, params)
    assert completed(client, path)["astra_mode"] == "stills"
    with client.app.state.store.connection(write=True) as con:
        con.execute("ALTER TABLE encounters DROP COLUMN astra_mode")
        con.execute("ALTER TABLE encounters DROP COLUMN astra_every_frame")
        con.execute("ALTER TABLE encounters DROP COLUMN astra_density")
        con.execute("ALTER TABLE encounters DROP COLUMN local_every_frame")
        con.execute("ALTER TABLE encounters DROP COLUMN local_model")
        recover(con)
        recover(con)
    assert client.get(path).json()["astra_mode"] == "stills"
    assert client.get(path).json()["astra_every_frame"] is False
    assert client.get(path).json()["astra_density"] is None
    assert client.get(path).json()["local_every_frame"] is False
    assert client.get(path).json()["local_model"] == "gazelle"
    assert create(client, params) == path


def test_playing_every_bundled_report_reads_no_user_data_and_never_runs_inference(client):
    for case in "ABCD":
        views = []
        for mode in ["video", "stills"]:
            http = client.get(f"{URL}/example/{case}/{mode}")
            assert http.status_code == 200
            view = http.json()
            assert view["source"] == "api" and view["astra_mode"] == mode
            assert view["approved"] is False and view["id"] == "example"
            assert view["media_id"] == ("example" if case == "A" else "example-" + case.lower())
            assert view["duration_ms"] == (12000 if case in "AB" else 18000)
            assert "request_key" not in view and "revision" not in view
            assert bool(view["lanes"]["astra"]["result"]["video"]) == (mode == "video")
            views.append(view)
        assert views[0]["lanes"]["local"]["result"] == views[1]["lanes"]["local"]["result"]
        name = "video" if case == "A" else case.lower()
        media = client.get(f"{URL}/example/{name}.mp4", headers={"Range": "bytes=0-1023"})
        assert media.status_code == 206 and b"ftyp" in media.content
    assert client.get(URL).json() == {"items": [], "total": 0}
    assert client.get(f"{URL}/example/E/video").status_code == 404
    assert client.get(f"{URL}/example/A/unknown").status_code == 422
    assert client.get(f"{URL}/example/video-study.json").status_code == 404
