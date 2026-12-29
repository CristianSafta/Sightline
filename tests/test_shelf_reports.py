"""Exercise reports through the local API with disposable studies and no model calls."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from sightline.app import create_app
from sightline.astra.protocol import VERSION, clip_check
from sightline.contracts import Analysis, Layout, Observation
from sightline.media import Movie
from sightline.shelf_reports import packet
from sightline.storage import uid

GRID = {
    "corners": [(0.4, 0.1), (0.98, 0.1), (0.9, 0.9), (0.35, 0.9)],
    "head": (0.05, 0.15, 0.25, 0.35),
    "rows": 2,
    "cols": 2,
    "names": {"A1": "Café Mix"},
}


def local(home):
    return TestClient(
        create_app(home, demo=home / "demo", ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    )


@pytest.fixture
def client(tmp_path):
    with local(tmp_path) as c:
        yield c


def study(store, *, mid=None, data=None, duration=1250, size=(320, 180), grid=GRID, title="Private"):
    if mid is None:
        with store.uploading() as mid:
            contents = data or uid().encode()
            store.path(mid).write_bytes(contents)
            store.path(mid).with_suffix(".webp").write_bytes(b"thumbnail")
            store.add_media(
                mid, Movie(*size, duration, hashlib.sha256(contents).hexdigest(), len(contents))
            )
    return store.create_study(mid, title, Layout(**grid))


def measure(store, sid, *, method="gaze", model="Gaze-LLE", version="v1", metadata=None, bundled=False):
    clip = store.clip(sid)
    result = Analysis(
        model=model,
        version=version,
        observations=[
            Observation(
                start_ms=a,
                end_ms=b,
                zone="A1",
                reason="private reason",
                point=(0.41, 0.22),
                head=clip.layout.head,
                score=0.314,
            )
            for a, b in clip.windows()
        ],
        metadata=metadata or {},
    )
    rid = store.enqueue(sid, method)
    store.finish(rid, 123, result=result, bundled=bundled)
    return rid


def imported(c, sid, choices, reference):
    store = c.app.state.store
    clip = store.clip(sid)
    store.reference(sid, 0, reference)
    answer = {"check": clip_check(clip), "samples": dict(zip(clip.times_ms(), choices, strict=True))}
    res = c.post(f"/api/studies/{sid}/runs", json={"method": "manual", "answer": json.dumps(answer)})
    assert res.status_code == 202
    return res.json()["id"]


def test_weighted_time_partial_windows_unverified_imports_and_review_denominators(client):
    store = client.app.state.store
    a = study(store)
    grid = dict(GRID, head=(0.07, 0.1, 0.2, 0.3), names={"A1": "CAFE\u0301    MIX"})
    b = study(store, duration=1750, size=(640, 358), grid=grid)
    first = imported(client, a, ["A1.eyes", "A1.head", "off"], ["A1", "A2", "off"])
    second = imported(
        client, b, ["A1.head", "unknown.lost", "A2.eyes", "A2.head"], [None, "A2", "A2", "unknown"]
    )
    info = client.get(f"/api/studies/{a}/summary/{first}")
    assert "no-store" in info.headers["cache-control"]
    assert info.json() == packet(store, a, first)
    assert info.json()["report"]["clips"] == 1
    assert info.json()["report"]["duration_ms"] == 1250
    assert [opt["id"] for opt in info.json()["options"]] == [second]
    preview = client.post("/api/reports/preview", json={"runs": [first, second]})
    assert preview.json() == {
        "schema_version": 1,
        "source": "manual",
        "model": "Manual import",
        "version": VERSION,
        "synthetic": False,
        "rows": 2,
        "cols": 2,
        "clips": 2,
        "windows": 7,
        "duration_ms": 3000,
        "on_shelf_ms": 2250,
        "off_ms": 250,
        "unknown_ms": 500,
        "scorable_ms": 2250,
        "unscored_shelf_ms": 750,
        "zones": [
            {
                "id": "A1",
                "name": "Café Mix",
                "duration_ms": 1500,
                "clips": 2,
                "scored_ms": 1000,
            },
            {
                "id": "A2",
                "name": "",
                "duration_ms": 750,
                "clips": 1,
                "scored_ms": 500,
            },
            {"id": "B1", "name": "", "duration_ms": 0, "clips": 0, "scored_ms": 0},
            {"id": "B2", "name": "", "duration_ms": 0, "clips": 0, "scored_ms": 0},
        ],
        "scored": 5,
        "answered": 4,
        "correct": 3,
    }
    assert client.get("/api/reports").json() == []
    saved = client.post("/api/reports", json={"title": "Coffee", "runs": [first, second]})
    assert saved.json()["report"] == preview.json()


def test_save_verifies_exact_reviewed_totals_inside_transaction(client):
    store = client.app.state.store
    sid = study(store)
    rid = measure(store, sid)
    other = measure(store, study(store))
    one = client.get(f"/api/studies/{sid}/summary/{rid}")
    header = "X-Sightline-Preview"
    checksum = one.headers[header]
    body = {"title": "Original", "runs": [rid], "save_id": uid(), "reviewed": checksum}
    preview = client.post("/api/reports/preview", json={"runs": [rid]})
    assert preview.headers[header] == checksum and one.json()["report"] == preview.json()
    # Identical statistics from another clip don't authorise this selection.
    assert client.post("/api/reports", json=dict(body, runs=[other])).status_code == 409
    assert client.post("/api/reports", json=dict(body, runs=[rid, other])).status_code == 409
    store.reference(sid, 0, ["A1", "off", "unknown"])
    denied = client.post("/api/reports", json=body)
    assert denied.status_code == 409 and "changed" in denied.json()["detail"]
    assert client.get("/api/reports").json() == []
    fresh = client.post("/api/reports/preview", json={"runs": [rid]})
    assert fresh.headers[header] != checksum
    saved = client.post("/api/reports", json=dict(body, reviewed=fresh.headers[header]))
    assert saved.status_code == 201
    assert saved.json()["report"] == fresh.json()
    assert saved.json()["report"]["correct"] == 1
    assert client.post("/api/reports", json=body).status_code == 409
    assert client.get("/api/reports").json() == [saved.json()]


def test_simultaneous_retries_and_late_recovery_even_after_deletion(tmp_path):
    with local(tmp_path) as client:
        store = client.app.state.store
        sid = study(store)
        runs = [measure(store, sid), measure(store, study(store))]
        before = client.post("/api/reports/preview", json={"runs": runs})
        body = {
            "title": "Café",
            "runs": runs,
            "save_id": uid(),
            "reviewed": before.headers["X-Sightline-Preview"],
        }
        with ThreadPoolExecutor(max_workers=4) as pool:
            receipts = list(pool.map(lambda _: client.post("/api/reports", json=body), range(4)))
        first = receipts[0].json()
        assert all(r.status_code == 201 and r.json() == first for r in receipts)
        assert first["id"] == body["save_id"] and first["report"] == before.json()
        assert client.post("/api/reports", json=dict(body, title="Edited")).status_code == 409
        assert client.post("/api/reports", json=dict(body, runs=runs[::-1])).status_code == 409
        store.reference(sid, 0, ["off"] * 3)
        assert client.post("/api/reports", json=body).json() == first
        assert client.delete("/api/studies/" + sid).status_code == 204
        with store.connection() as con:
            row = dict(con.execute("SELECT * FROM shelf_reports").fetchone())
            assert set(row) == {"id", "title", "created", "report"}
            for excluded in [sid, *runs, body["reviewed"], body["save_id"]]:
                assert excluded not in row["report"]
    with local(tmp_path) as client:
        assert client.post("/api/reports", json=body).json() == first
        assert client.get("/api/reports").json() == [first]
        assert client.delete("/api/reports/" + first["id"]).status_code == 204
        assert client.post("/api/reports", json=body).status_code == 404


def test_review_and_retry_fields_must_travel_together(client):
    sid = study(client.app.state.store)
    run = measure(client.app.state.store, sid)
    for extra in [
        {"save_id": uid()},
        {"reviewed": "a" * 64},
        {"save_id": "x", "reviewed": "a" * 64},
        {"save_id": uid(), "reviewed": "00"},
        {"save_id": uid(), "reviewed": "x" * 64},
    ]:
        response = client.post("/api/reports", json={"title": "Shelf", "runs": [run], **extra})
        assert response.status_code == 422
    assert client.get("/api/reports").json() == []


def test_one_latest_matching_run_per_distinct_normalized_clip(client):
    store = client.app.state.store
    a = study(store, data=b"same normalized clip")
    first = measure(store, a)
    rerun = measure(store, a)
    shared = measure(store, study(store, mid=store.detail(a)["media_id"]))
    same = measure(store, study(store, data=b"same normalized clip"))
    older = measure(store, study(store, data=b"other clip"))
    b = study(store, data=b"other clip", title="Current candidate")
    latest = measure(store, b, metadata={"inference_ms": 810})
    measure(store, b, version="v2")
    info = packet(store, a, first)
    assert info["options"] == [
        {
            "id": latest,
            "created": next(r["created"] for r in store.detail(b)["runs"] if r["id"] == latest),
            "title": "Current candidate",
            "duration_ms": 1250,
        }
    ]
    assert info["duplicate_count"] == 4
    for pair in [[first, first], [first, rerun], [first, shared], [first, same], [older, latest]]:
        assert client.post("/api/reports/preview", json={"runs": pair}).status_code == 409
        assert client.post("/api/reports", json={"runs": pair, "title": "Duplicate"}).status_code == 409
    assert client.get("/api/reports").json() == []


def test_mismatch_rejected_on_discovery_preview_and_save(client):
    store = client.app.state.store
    a = study(store)
    first = measure(store, a)
    shifted = [(0.401, 0.1), *GRID["corners"][1:]]
    incompatible = [
        measure(store, study(store, grid=dict(GRID, rows=1))),
        measure(store, study(store, grid=dict(GRID, cols=3))),
        measure(store, study(store, grid=dict(GRID, corners=shifted))),
        measure(store, study(store, grid=dict(GRID, names={"A1": "Tea"}))),
        measure(store, study(store, size=(320, 240))),
        measure(store, study(store), method="manual"),
        measure(store, study(store), model="another"),
        measure(store, study(store), version="v2"),
        measure(store, study(store), metadata={"minimum_score": 0.3}),
        measure(store, study(store), metadata={"backend": "alternate"}),
        measure(store, study(store), metadata={"sample_ms": 250}),
        store.enqueue(study(store), "gaze"),
    ]
    assert packet(store, a, first)["options"] == []
    for rid in incompatible:
        selection = {"runs": [first, rid]}
        assert client.post("/api/reports/preview", json=selection).status_code == 409
        assert client.post("/api/reports", json=dict(selection, title="Shelf")).status_code == 409
    assert client.get(f"/api/studies/{a}/summary/{incompatible[0]}").status_code == 404
    assert client.get("/api/reports").json() == []


def test_synthetic_media_and_copies_cannot_be_pooled_or_mislabeled(client):
    store = client.app.state.store
    layout = Layout(**GRID)
    for mid in ("scene", "rotation"):
        store.add_media(
            mid, Movie(320, 180, 1250, hashlib.sha256(mid.encode()).hexdigest(), 8), demo=True
        )
        store.create_study(mid, "Scripted", layout, scripted=["A1"] * 3)
    copy = study(store, mid="scene")
    identical = study(store, data=b"scene")
    regular = study(store)
    real = measure(store, regular)
    original = measure(store, "demo", bundled=True)
    for sid in ("rotation", copy, identical):
        rid = measure(store, sid)
        summary = packet(store, sid, rid)
        assert summary["report"]["synthetic"] is True
        assert summary["options"] == []
        for other in (original, real):
            assert client.post("/api/reports/preview", json={"runs": [rid, other]}).status_code == 409
    assert packet(store, regular, real)["options"] == []
    args = {"method": "manual", "metadata": {"source": "codex_frame_review"}}
    review = measure(store, "demo", bundled=True, **args)
    pasted = measure(store, copy, **args)
    assert packet(store, "demo", review)["report"]["source"] == "codex"
    assert packet(store, copy, pasted)["report"]["source"] == "manual"


def test_rounding_tolerance_cannot_bridge_two_incompatible_views(client):
    store = client.app.state.store
    runs = [measure(store, study(store, size=(320, h))) for h in (180, 178, 182)]
    for other in runs[1:]:
        assert client.post("/api/reports/preview", json={"runs": [runs[0], other]}).status_code == 200
    assert client.post("/api/reports/preview", json={"runs": runs}).status_code == 409


def test_saved_snapshot_excludes_evidence_and_survives_separate_cleanup(tmp_path):
    with local(tmp_path) as c:
        store = c.app.state.store
        sid = study(store, title="private-test-video.mp4")
        meta = {
            "source": "openai",
            "resolved_model": "model-v1",
            "request_id": "private-request",
            "file_id": "private-upload",
            "clip_check": "private-check",
            "nearest_frame_ms": [250, 750, 1125],
        }
        rid = measure(store, sid, method="astra", model="model", metadata=meta)
        changed = measure(
            store,
            study(store),
            method="astra",
            model="model",
            metadata=dict(meta, resolved_model="model-v2"),
        )
        assert c.post("/api/reports/preview", json={"runs": [rid, changed]}).status_code == 409
        body = {"title": "  North bay  ", "runs": [rid]}
        saved = c.post("/api/reports", json=body)
        assert saved.status_code == 201
        first = saved.json()
        assert first["title"] == "North bay"
        assert first["report"]["source"] == "astra" and first["report"]["scored"] == 0
        store.reference(sid, 0, ["A1", "off", "unknown"])
        second = c.post("/api/reports", json=body).json()
        assert second["report"]["scored"] == 2
        assert c.get("/api/reports").json() == [second, first]
        assert c.delete("/api/reports/" + second["id"]).status_code == 204
        media = store.detail(sid)["media"]
        path = store.path(media["id"])
        assert path.exists() and path.with_suffix(".webp").exists()
        with store.connection() as con:
            row = dict(con.execute("SELECT * FROM shelf_reports").fetchone())
            assert set(row) == {"id", "created", "title", "report"}
            assert json.loads(row["report"]) == first["report"]
            for value in (
                "private",
                "head",
                "point",
                "corners",
                "reference",
                "start_ms",
                "metadata",
                "nearest_frame",
                rid,
                sid,
                media["id"],
                media["digest"],
            ):
                assert value not in row["report"]
        assert c.delete("/api/studies/" + sid).status_code == 204
        assert not path.exists() and not path.with_suffix(".webp").exists()
        assert c.post("/api/reports", json=body).status_code == 404
    with local(tmp_path) as c:
        url = "/api/reports/" + first["id"]
        assert c.get(url).json() == first
        assert c.get("/api/reports").json() == [first]
        assert c.delete(url).status_code == 204
        assert c.get(url).status_code == c.delete(url).status_code == 404
        assert c.get("/api/reports").json() == []


def test_bounded_requests_and_local_header(client):
    for runs in ([], ["x"] * 101, [" "], ["x" * 41]):
        assert client.post("/api/reports/preview", json={"runs": runs}).status_code == 422
    for title in ("   ", "x" * 81):
        assert client.post("/api/reports", json={"runs": ["x"], "title": title}).status_code == 422
    assert client.get("/api/reports/" + "x" * 41).status_code == 422
    forged = {"runs": ["x"], "title": "Invalid", "report": {"source": "codex"}}
    assert client.post("/api/reports", json=forged).status_code == 422
    assert client.post("/api/reports", headers={"x-sightline": ""}, json=forged).status_code == 403
