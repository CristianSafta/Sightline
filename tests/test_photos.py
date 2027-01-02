"""Synthetic stills only. No model downloads, provider calls or video encoders."""

import base64
import json
import re
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from unittest.mock import Mock

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from sightline import gaze
from sightline.app import create_app
from sightline.astra.protocol import MODEL
from sightline.contracts import AnalysisError, Layout
from sightline.gaze import detector, provider
from sightline.media import Movie
from sightline.photos import review
from sightline.storage import Conflict, uid

SUGGEST = "/api/photos/suggest-head"
GUIDE = "/api/photos/guide"
PREDICT = "/api/photos/predict"
REPORTS = "/api/photos/reports"
LAYOUT = {
    "corners": [[0.4, 0], [1, 0], [1, 1], [0.4, 1]],
    "head": [0.05, 0.1, 0.25, 0.4],
    "names": {"A1": "private-name", "B2": "Café"},
    "rows": 2,
    "cols": 3,
}
MOVED = LAYOUT | {"head": [0.1, 0.55, 0.2, 0.8]}


def photo(value=35, layout=LAYOUT, size=(240, 160), fmt="JPEG", **options):
    buffer = BytesIO()
    Image.new("RGB", size, (200, value, 55)).save(buffer, fmt, quality=94, **options)
    return {"image": base64.b64encode(buffer.getvalue()).decode(), "layout": layout, "permission": True}


def instance(home):
    return TestClient(
        create_app(home, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    )


@pytest.fixture
def client(tmp_path):
    with instance(tmp_path) as app:
        yield app


@pytest.fixture(autouse=True)
def network(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(provider, "_load", Mock(side_effect=AnalysisError("private-setup-error")))
    real = httpx.Client
    pending, requests = [], []

    def handle(request):
        requests.append(request)
        assert request.url == "https://api.openai.com/v1/responses"
        assert (
            request.method == "POST" and request.headers["authorization"] == "Bearer offline-test-only"
        )
        assert pending, "Unexpected provider request"
        reply = pending.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    def local(**kwargs):
        assert kwargs["follow_redirects"] is False and kwargs["trust_env"] is False
        return real(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(httpx, "Client", local)
    yield pending, requests
    assert not pending


def guide(client, body):
    response = client.post(GUIDE, json=body)
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    result = response.json()
    return result, re.search(r'"check" to "([0-9a-f]{16})"', result["prompt"])[1]


def prediction(client, body, method="manual", answer="", consent=False):
    if method == "astra":
        body = body | {"revision": client.get("/api/openai/connection").json()["revision"]}
    return client.post(PREDICT, json=body | {"method": method, "answer": answer, "consent": consent})


def manual(client, body, choice="A1.head"):
    _, check = guide(client, body)
    response = prediction(client, body, answer=json.dumps({"check": check, "choice": choice}))
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    return response.json()


def save(client, *tokens, layout=LAYOUT, title="Survey"):
    return client.post(REPORTS, json={"title": title, "layout": layout, "tokens": tokens})


def test_setup_export_is_optional_and_bound_to_the_approved_calibration(client):
    first = manual(client, photo())
    second = manual(client, photo(55, MOVED), "unknown.unclear")
    body = {"tokens": [first["token"], second["token"]], "title": "Apples", "layout": LAYOUT}
    baseline = client.post(REPORTS, json=body).json()["report"]
    assert "period" not in baseline
    period = dict(view="Bay 15", display="Fruit", start="2024-02-29T23:59", end="2024-03-01T01:00")
    for patch in [
        {"view": ""},
        {"display": " " * 4},
        {"view": "x" * 61},
        {"view": "Bay\n20"},
        {"end": period["start"]},
        {"start": "2023-02-29T08:00"},
        {"end": "2024-02-29T08:00"},
        {"start": "2024-02-29T09:00Z"},
        {"end": "2024-03-01T09:00:05"},
        {"width": 200},
        {"corners": LAYOUT["corners"]},
        {"head": MOVED["head"]},
        {"file": "extra"},
    ]:
        assert client.post(REPORTS, json=body | {"period": period | patch}).status_code == 422, patch
    response = client.post(REPORTS, json=body | {"period": period})
    assert response.status_code == 201
    stored = response.json()["report"]
    assert stored == baseline | {
        "period": period | {"width": 240, "height": 160, "corners": LAYOUT["corners"]}
    }
    assert set(stored["period"]) == {"width", "height", "corners", "view", "display", "start", "end"}
    assert len(client.get(REPORTS).json()) == 2
    moved = LAYOUT | {"corners": [[0.45, 0], *LAYOUT["corners"][1:]]}
    assert client.post(REPORTS, json=body | {"period": period, "layout": moved}).status_code == 409


def test_selection_counts_keep_skips_separate_from_unknowns(client):
    first = manual(client, photo(), "unknown.unclear")
    body = {"title": "Partial", "layout": LAYOUT, "tokens": [first["token"]]}
    counts = dict(selected=6, pending=2, duplicate=1, different_size=1, unreadable=1)
    for patch in [
        {"selected": 5},
        {"pending": True},
        {"selected": 101, "pending": 97},
        {"unreadable": -1, "pending": 4},
        {"file": "extra"},
        {"duplicate": "1"},
    ]:
        assert client.post(REPORTS, json=body | {"selection": counts | patch}).status_code == 422, patch
    result = client.post(REPORTS, json=body | {"selection": counts}).json()["report"]
    assert result["selection"] == counts
    assert result["photos"] == result["unknown"] == 1


def test_guide_hides_names_metadata_and_binds_visible_marks(client, network):
    tags = Image.Exif()
    tags[270] = "private-image-description"
    body = photo(exif=tags)
    handoff, check = guide(client, body)
    assert handoff.keys() == {"guide", "prompt"}
    assert "private-" not in handoff["prompt"] and "unknown.blocked" in handoff["prompt"]
    data = base64.b64decode(handoff["guide"])
    assert b"private-" not in data
    with Image.open(BytesIO(data)) as image:
        assert image.format == "PNG" and image.size == (240, 160)
        assert image.getpixel((12, 16)) == (255, 177, 14)
    assert guide(client, photo(layout=LAYOUT | {"names": {}}))[0] == handoff
    assert (
        save(client, manual(client, body)["token"], manual(client, photo())["token"]).status_code == 409
    )
    answer = json.dumps({"check": check, "choice": "B2.eyes"})
    for other in [
        photo(90),
        photo(layout=MOVED),
        photo(layout=LAYOUT | {"cols": 4}),
        photo(size=(160, 240)),
    ]:
        result = prediction(client, other, answer=answer)
        assert result.status_code == 422 and "does not match" in result.text
    assert not network[1]


@pytest.mark.parametrize(
    ("boxes", "status"),
    [
        ([], "missing"),
        ([MOVED["head"]], "suggested"),
        ([MOVED["head"], LAYOUT["head"]], "multiple"),
        ([[0, 0, 0.01, 0.01]], "invalid"),
        ([[0, 0, float("nan"), 0.1]], "invalid"),
    ],
)
def test_suggest_only_one_valid_box(client, network, monkeypatch, boxes, status):
    model = Mock()
    model.predict.return_value = boxes
    monkeypatch.setattr(detector, "get_detector", lambda: model)
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    response = client.post(SUGGEST, json=photo())
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    assert response.json() == {
        "status": status,
        "head": MOVED["head"] if status == "suggested" else None,
    }
    model.predict.assert_called_once()
    assert model.predict.call_args.args[0].shape == (160, 240, 3)
    assert client.get(REPORTS).json() == []
    assert not network[1]


def test_suggestion_failure_preserves_manual_path(client, network, monkeypatch):
    broken = Mock()
    broken.predict.side_effect = RuntimeError("private-photo")
    unavailable = AnalysisError("private-folder")
    monkeypatch.setattr(detector, "get_detector", Mock(side_effect=[unavailable, broken]))
    for status in [409, 422]:
        response = client.post(SUGGEST, json=photo())
        assert response.status_code == status, response.text
        assert "private-" not in response.text
        assert "by hand" in response.text
    assert manual(client, photo())["zone"] == "A1"
    assert not network[1]


def test_validate_photo_before_inference(client, network, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    tags = Image.Exif()
    tags[274] = 6
    body = photo()
    for invalid in [
        photo(size=(95, 200)),
        photo(size=(1281, 160)),
        photo(fmt="PNG"),
        photo(exif=tags),
        body | {"image": "data:image/jpeg;base64," + body["image"]},
        body | {"image": "private-invalid"},
        body | {"image": body["image"][:-12]},
        body | {"image": base64.b64encode(base64.b64decode(body["image"]) * 2).decode()},
        body | {"permission": 1},
        body | {"permission": "true"},
        body | {"permission": False},
        body | {"layout": LAYOUT | {"head": [0, 0, 0.01, 1]}},
        body | {"layout": LAYOUT | {"names": {"A4": "outside"}}},
        body | {"filename": "private-local.jpg"},
    ]:
        for response in [
            client.post(GUIDE, json=invalid),
            client.post(SUGGEST, json=invalid),
            prediction(client, invalid, "astra", consent=True),
        ]:
            assert response.status_code == 422 and "private-" not in response.text
    assert guide(client, photo(size=(96, 1280)))[1]
    assert not network[1]


def test_envelope_and_local_only_middleware(client):
    body = photo()
    for endpoint in (SUGGEST, GUIDE, PREDICT):
        for headers in (
            {"origin": "https://other.invalid"},
            {"x-sightline": ""},
            {"sec-fetch-site": "cross-site"},
        ):
            assert client.post(endpoint, json=body, headers=headers).status_code == 403
        assert (
            client.post(
                endpoint, json=body, headers={"content-length": str(4 * 1024**2 + 1)}
            ).status_code
            == 413
        )
        assert client.post(endpoint, json={"image": "X" * 132000}).status_code == 422
    for endpoint in (REPORTS, "/api/reports", "/api/studies"):
        assert client.post(endpoint, json={"image": "X" * 132000}).status_code == 413


def test_manual_closed_vocabulary_and_duplicate_keys(client, caplog):
    body = photo()
    _, check = guide(client, body)
    for answer in [
        "",
        "x" * 2049,
        "[]",
        '{"check":"CHECK","choice":"off","choice":"A1.head"}',
        '{"check":"CHECK","check":"CHECK","choice":"off"}',
        '{"check":"CHECK","choice":"off","note":"private-answer"}',
        '{"check":"CHECK","choice":"A4.eyes"}',
        '{"check":"CHECK","choice":"private-answer"}',
        '{"check":"CHECK","choice":[]}',
        '{"check":"CHECK","choice":"unknown.moving"}',
        '{"check":"CHECK","choice":"A1"}',
        '```json\n{"check":"CHECK","choice":"off"}\n```',
    ]:
        response = prediction(client, body, answer=answer.replace("CHECK", check))
        assert response.status_code == 422 and "private-" not in response.text
    assert "private-" not in caplog.text and body["image"] not in caplog.text
    assert client.get(REPORTS).json() == []


def test_anonymous_report_stores_only_explicit_counts(client, tmp_path):
    items = [
        manual(client, photo(10), "A1.head"),
        manual(client, photo(40, MOVED), "B2.eyes"),
        manual(client, photo(90), "off"),
        manual(client, photo(180), "unknown.blocked"),
    ]
    assert [item["zone"] for item in items] == ["A1", "B2", "off", "unknown"]
    for item in items:
        assert set(item) == {
            "zone",
            "token",
            "method",
            "model",
            "version",
            "reason",
            "point",
            "score",
            "elapsed_ms",
            "cost_usd",
        }
        assert item["method"] == "manual" and "unverified" in item["model"]
        assert item["point"] is item["score"] is item["cost_usd"] is None
        assert item["elapsed_ms"] >= 0
    assert client.get(REPORTS).json() == [] and client.get("/api/reports").json() == []
    tokens = [item["token"] for item in items]
    response = save(client, *tokens, layout=MOVED, title="  Survey  ")
    assert response.status_code == 201
    saved = response.json()
    assert set(saved) == {"id", "title", "created", "report"}
    assert saved["title"] == "Survey" and saved["created"] > 0
    assert saved["report"] == {
        "method": "manual",
        "model": items[0]["model"],
        "version": items[0]["version"],
        "rows": 2,
        "cols": 3,
        "photos": 4,
        "on_shelf": 2,
        "off": 1,
        "unknown": 1,
        "zones": [
            {"id": z, "name": LAYOUT["names"].get(z, ""), "count": int(z in {"A1", "B2"})}
            for z in ("A1", "A2", "A3", "B1", "B2", "B3")
        ],
    }
    with client.app.state.store.connection() as con:
        for table in ("runs", "media", "studies", "shelf_reports"):
            assert con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        record = dict(con.execute("SELECT * FROM photo_reports").fetchone())
        assert dict(record, report=json.loads(record["report"])) == saved
    assert all(p.name.startswith("sightline.sqlite3") or p.suffix == ".lock" for p in tmp_path.iterdir())
    assert all(token not in response.text for token in tokens)
    assert client.get(REPORTS).json() == [saved]
    assert save(client, tokens[0], title="One").status_code == 201
    assert [r["title"] for r in client.get(REPORTS).json()] == ["One", "Survey"]
    assert client.delete(REPORTS + "/" + client.get(REPORTS).json()[0]["id"]).status_code == 204


def test_photo_save_replays_original_row_and_rejects_conflicting_counts(client):
    token = manual(client, photo())["token"]
    other = manual(client, photo(90), "off")["token"]
    body = {"title": "Apples", "layout": LAYOUT, "tokens": [token], "save_id": uid()}
    original = client.post(REPORTS, json=body)
    assert original.status_code == 201
    saved = original.json()
    assert saved["id"] == body["save_id"]
    retry = client.post(REPORTS, json=body)
    assert retry.status_code == 201 and retry.content == original.content

    for change in [
        {"title": "Pears"},
        {"tokens": [other]},
        {"selection": dict(selected=1, pending=0, duplicate=0, different_size=0, unreadable=0)},
        {
            "period": dict(
                view="Shelf", display="Fruit", start="2026-01-01T09:00", end="2026-01-01T10:00"
            )
        },
    ]:
        assert client.post(REPORTS, json=body | change).status_code == 409
    # Even a known report ID cannot be used to skip receipt verification.
    assert client.post(REPORTS, json=body | {"tokens": ["invalid"]}).status_code == 422
    for invalid in ("", "private-filename.jpg", "0" * 32, token):
        assert client.post(REPORTS, json=body | {"save_id": invalid}).status_code == 422
    assert client.get(REPORTS).json() == [saved]

    # Equal counts are allowed on a separate survey and for legacy clients.
    separate = client.post(REPORTS, json=body | {"save_id": uid()}).json()
    legacy = [save(client, token, title="Apples").json() for _ in range(2)]
    rows = client.get(REPORTS).json()
    assert len(rows) == len({r["id"] for r in [saved, separate, *legacy]}) == 4
    with client.app.state.store.connection() as con:
        stored = con.execute("SELECT * FROM photo_reports").fetchall()
        assert all(set(row.keys()) == {"id", "title", "created", "report"} for row in stored)
        assert {row["report"] for row in stored} == {
            json.dumps(legacy[0]["report"], separators=(",", ":"))
        }


def test_overlapping_photo_save_retries_create_one_row(client):
    token = manual(client, photo())["token"]
    body = {"title": "Apples", "layout": LAYOUT, "tokens": [token], "save_id": uid()}
    with ThreadPoolExecutor(max_workers=4) as pool:
        requests = [pool.submit(client.post, REPORTS, json=body) for _ in range(4)]
        responses = [request.result() for request in requests]
    assert all(r.status_code == 201 and r.content == responses[0].content for r in responses)
    assert client.get(REPORTS).json() == [responses[0].json()]


def test_report_survives_restart_but_old_tokens_do_not(tmp_path):
    with instance(tmp_path) as original:
        token = manual(original, photo())["token"]
        saved = save(original, token).json()
    with instance(tmp_path) as fresh:
        assert fresh.get(REPORTS).json() == [saved]
        assert save(fresh, token).status_code == 422
        replay = {"title": saved["title"], "layout": LAYOUT, "tokens": [token], "save_id": saved["id"]}
        assert fresh.post(REPORTS, json=replay).status_code == 422
        path = REPORTS + "/" + saved["id"]
        assert fresh.delete(path).status_code == 204
        assert fresh.delete(path).status_code == 404
        assert fresh.get(REPORTS).json() == []


def test_cannot_forge_counts_or_combine_duplicates_and_different_calibrations(client):
    first = manual(client, photo())["token"]
    duplicate = manual(client, photo(layout=MOVED), "off")["token"]
    resized = manual(client, photo(78, size=(360, 240)))["token"]
    renamed = LAYOUT | {"names": {"A1": "changed"}}
    changed = manual(client, photo(90, layout=renamed))["token"]
    for bad in ("invalid!", first[:-4], " " + first, first[:20] + "!!!" + first[23:], "x" * 1025):
        assert save(client, bad).status_code == 422
    for other in (first, duplicate, resized, changed):
        assert save(client, first, other).status_code == 409
    for layout in (
        renamed,
        LAYOUT | {"rows": 3},
        LAYOUT | {"corners": [[0.39, 0], *LAYOUT["corners"][1:]]},
    ):
        assert save(client, first, layout=layout).status_code == 409
    assert save(client).status_code == 422
    assert save(client, *([first] * 101)).status_code == 422
    assert save(client, first, title=" ").status_code == 422
    assert save(client, first, title="x" * 81).status_code == 422
    assert (
        client.post(
            REPORTS, json={"title": "x", "layout": LAYOUT, "tokens": [first], "photos": 9}
        ).status_code
        == 422
    )
    assert not client.get(REPORTS).json()


def test_maximum_survey_and_maximum_grid(client):
    # Tiny synthetic JPEGs. No real model work even at the maximum survey size.
    layout = LAYOUT | {"rows": 4, "cols": 4}
    tokens = []
    for value in range(0, 200, 2):
        body = photo(value, layout, size=(96, 96))
        tokens.append(manual(client, body, "D4.eyes")["token"])
    response = save(client, *tokens, layout=layout)
    assert response.status_code == 201, response.text
    summary = response.json()["report"]
    assert summary["photos"] == summary["on_shelf"] == 100
    assert len(summary["zones"]) == 16 and summary["zones"][-1]["count"] == 100


def test_local_direct_head_rgb_score_and_abstention(client, monkeypatch, network):
    body = photo()
    missing = prediction(client, body, "gaze")
    assert missing.status_code == 409 and "private-" not in missing.text
    model = Mock(device="CPU", backend="PyTorch FP32")
    monkeypatch.setattr(provider, "_load", lambda: model)
    heat = np.zeros((10, 10), dtype=np.float32)
    heat[2, 5] = 0.8
    model.predict.return_value = (heat, 0.75)
    response = prediction(client, body, "gaze")
    assert response.status_code == 200
    result = response.json()
    rgb, head = model.predict.call_args.args
    assert rgb.shape == (160, 240, 3) and np.allclose(rgb, [200, 35, 55], atol=3)
    assert head == tuple(LAYOUT["head"])
    assert (
        result["model"] == "Gaze-LLE" and "CPU" in result["version"] and "flow" not in result["version"]
    )
    assert result["zone"] == "A1" and result["point"] == [0.55, 0.25]
    assert result["score"] == 0.6 and result["cost_usd"] is None
    heat[2, 5], heat[8, 2] = 0, 0.7
    away = prediction(client, photo(75), "gaze").json()
    assert away["zone"] == "off" and away["point"] == [0.25, 0.85]
    heat[8, 2] = 0.1
    weak = prediction(client, photo(100), "gaze").json()
    assert weak["zone"] == "unknown" and weak["point"] is None
    assert weak["score"] == 0.075
    assert save(client, result["token"], away["token"], weak["token"]).status_code == 201
    model.device, model.backend = "Intel GPU", "OpenVINO FP16"
    changed = prediction(client, photo(150), "gaze").json()
    assert save(client, result["token"], changed["token"]).status_code == 409
    assert save(client, result["token"], manual(client, photo(200))["token"]).status_code == 409
    heat[8, 2] = np.nan
    assert prediction(client, body, "gaze").status_code == 422
    model.predict.side_effect = RuntimeError("private-backend-error")
    failed = prediction(client, body, "gaze")
    assert failed.status_code == 422 and "private-" not in failed.text
    assert not network[1]


def test_idle_only_worker_refuses_to_queue_paid_photo_and_recovers(client, monkeypatch, network):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    workers = client.app.state.workers
    started, release = Event(), Event()

    def hold():
        started.set()
        assert release.wait(5)

    with ThreadPoolExecutor(max_workers=1) as thread:
        pending = thread.submit(workers.one_shot, hold)
        try:
            assert started.wait(5)
            assert prediction(client, photo(), "astra", consent=True).status_code == 409
            assert not network[1]
        finally:
            release.set()
        pending.result(timeout=5)
    assert workers.one_shot(lambda: 1) == 1
    workers.close()
    with pytest.raises(Conflict, match="shutting down"):
        workers.one_shot(lambda: None)


def test_photo_and_clip_share_the_serial_worker(client, monkeypatch, network):
    workers = client.app.state.workers
    store = workers.store
    mid = uid()
    store.add_media(mid, Movie(320, 160, 1000, "0" * 64, 0))
    sid = store.create_study(mid, "Separate video job", Layout(**LAYOUT))
    photo_started, photo_done = Event(), Event()
    clip_started, clip_done = Event(), Event()

    def hold_photo():
        photo_started.set()
        assert photo_done.wait(5)

    def hold_clip(clip, progress):
        clip_started.set()
        assert clip_done.wait(5)
        raise AnalysisError("Synthetic test complete.")

    monkeypatch.setattr(gaze, "status", lambda: {"available": True})
    monkeypatch.setattr(gaze, "analyze", hold_clip)
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    with ThreadPoolExecutor(max_workers=1) as thread:
        pending = thread.submit(workers.one_shot, hold_photo)
        try:
            assert photo_started.wait(5)
            workers.submit(sid, "gaze")
            assert not clip_started.is_set()
            photo_done.set()
            pending.result(timeout=5)
            assert clip_started.wait(5)
            assert prediction(client, photo(), "astra", consent=True).status_code == 409
            assert not network[1]
        finally:
            photo_done.set()
            clip_done.set()
    workers.pool.submit(lambda: None).result(timeout=5)
    assert workers.one_shot(lambda: 1) == 1


def reply(check, model=MODEL):
    return {
        "status": "completed",
        "model": model,
        "output": [
            {"type": "reasoning", "summary": ["private-provider-reasoning"]},
            {
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "phase": "final_answer",
                "content": [
                    {"type": "output_text", "text": json.dumps({"check": check, "choice": "B2.eyes"})}
                ],
            },
        ],
        "usage": {"input_tokens": 2000, "output_tokens": 200},
    }


def test_astra_approval_and_key_required_each_time(client, network, monkeypatch):
    body = photo()
    assert prediction(client, body, "astra", consent=True).status_code == 409
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    for consent in (False, "yes", "true", 1, None):
        assert prediction(client, body, "astra", consent=consent).status_code == 422
    assert prediction(client, body, "other", consent=True).status_code == 422
    paid = body | {"method": "astra", "answer": "", "consent": True}
    assert client.post(PREDICT, json=paid).status_code == 409
    assert client.post(PREDICT, json=paid | {"revision": 1}).status_code == 409
    assert client.post(PREDICT, json=paid | {"revision": True}).status_code == 422
    assert not network[1]


def test_astra_sends_only_marked_guide_and_validates_resolved_model(
    client, network, monkeypatch, caplog
):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    pending, requests = network
    body = photo()
    handoff, check = guide(client, body)
    resolved = MODEL + "-2026-12-01"
    pending.append(httpx.Response(200, json=reply(check, resolved)))
    response = prediction(client, body, "astra", consent=True)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["model"] == resolved and result["version"] == review.VERSION
    assert result["zone"] == "B2" and result["cost_usd"] == 0.024
    assert result["point"] is result["score"] is None
    assert len(requests) == 1
    request = json.loads(requests[0].content)
    assert request["model"] == MODEL and request["store"] is False
    assert request["prompt_cache_options"] == {"mode": "explicit"}
    assert "tools" not in request and request["service_tier"] == "default"
    assert len(request["input"]) == 1
    image, task = request["input"][0]["content"]
    assert image == {
        "type": "input_image",
        "detail": "high",
        "image_url": "data:image/png;base64," + handoff["guide"],
    }
    assert task["type"] == "input_text" and task["text"] in handoff["prompt"]
    assert request["instructions"] in handoff["prompt"]
    settings = request["text"]["format"]
    assert settings["strict"] is True and settings["type"] == "json_schema"
    schema = settings["schema"]
    assert schema["required"] == ["check", "choice"] and not schema["additionalProperties"]
    assert schema["properties"]["check"]["enum"] == [check]
    options = schema["properties"]["choice"]["enum"]
    assert len(options) == 16 and "B2.eyes" in options and "D4.eyes" not in options
    for text in ("offline-test-only", "private-", body["image"]):
        assert (
            text not in response.text
            and text not in requests[0].content.decode()
            and text not in caplog.text
        )
    assert prediction(client, body, "astra").status_code == 422 and len(requests) == 1
    other = photo(150)
    no_usage = reply(guide(client, other)[1])
    del no_usage["usage"]
    no_usage["error"] = None
    message = no_usage["output"][-1]
    del message["phase"]
    no_usage["output"].insert(
        1,
        message | {"phase": "commentary", "content": [{"type": "output_text", "text": "private-note"}]},
    )
    pending.append(httpx.Response(200, json=no_usage))
    second = prediction(client, other, "astra", consent=True).json()
    assert second["cost_usd"] is None and second["model"] == MODEL
    assert second["zone"] == "B2" and "private-note" not in json.dumps(second)
    assert save(client, result["token"], second["token"]).status_code == 409
    assert save(client, result["token"]).json()["report"]["model"] == resolved


@pytest.mark.parametrize(
    "failure",
    [
        307,
        401,
        429,
        500,
        "timeout",
        "transport",
        "bad_json",
        "mismatch",
        "version",
        "date",
        "refusal",
        "incomplete",
        "unsafe",
        "extra_message",
        "wrong_role",
        "wrong_phase",
        "missing",
        "tool",
        "parts",
        "wrong_type",
        "error",
        "empty_error",
        "incomplete_message",
        "extra_part",
    ],
)
def test_paid_failure_never_replays_or_echoes_input(client, network, monkeypatch, failure):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    pending, requests = network
    body = photo()
    _, check = guide(client, body)
    secret = "private-provider-text"
    if isinstance(failure, int):
        response = httpx.Response(failure, text=secret, headers={"location": "https://other.invalid"})
    elif failure == "timeout":
        response = httpx.ReadTimeout(secret)
    elif failure == "transport":
        response = RuntimeError(secret)
    elif failure == "bad_json":
        response = httpx.Response(200, text=secret)
    else:
        data = reply(check)
        msg = data["output"][-1]
        match failure:
            case "mismatch":
                data = reply(secret)
            case "version":
                data["model"] = MODEL + "-" + secret
            case "date":
                data["model"] = MODEL + "-2026-02-31"
            case "refusal":
                msg["content"] = [{"type": "refusal", "refusal": secret}]
            case "incomplete":
                data["status"] = "incomplete"
            case "unsafe":
                msg["content"][0]["text"] = json.dumps({"check": check, "choice": secret})
            case "extra_message":
                data["output"].append(msg)
            case "wrong_role":
                msg["role"] = "user"
            case "wrong_phase":
                msg["phase"] = secret
            case "missing":
                data["output"] = None
            case "tool":
                data["output"].append({"type": "video_read_call"})
            case "parts":
                msg["content"] = [None]
            case "wrong_type":
                msg["content"][0]["type"] = "input_text"
            case "error":
                data["error"] = secret
            case "empty_error":
                data["error"] = {}
            case "incomplete_message":
                msg["status"] = "incomplete"
            case "extra_part":
                msg["content"].append({"type": "input_text", "text": secret})
        response = httpx.Response(200, json=data)
    pending.append(response)
    failed = prediction(client, body, "astra", consent=True)
    assert (
        failed.status_code == 422
        and secret not in failed.text
        and "offline-test-only" not in failed.text
    )
    assert len(requests) == 1 and not client.get(REPORTS).json()
