"""Search real saved photo totals in a disposable local app. No inference or network."""

import base64
import json
import re
from contextlib import contextmanager
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from sightline.app import create_app
from sightline.storage import uid

HISTORY = "/api/photos/history"
REPORTS = "/api/photos/reports"
CORNERS = [[0.4, 0], [1, 0], [1, 1], [0.4, 1]]
PERIOD = dict(view="Bay 4", display="Tea", start="2024-02-29T23:30", end="2024-03-01T00:15")
GAZE = dict(method="gaze", model="Gaze-LLE", version="CPU v1")


@pytest.fixture
def client(tmp_path):
    with TestClient(
        create_app(tmp_path, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    ) as app:
        yield app


def visit(period=PERIOD, estimator=GAZE, created=0):
    report = dict(
        estimator,
        rows=1,
        cols=1,
        photos=1,
        on_shelf=1,
        off=0,
        unknown=0,
        zones=[dict(id="A1", name="Sencha", count=1)],
    )
    if period is not None:
        report["period"] = dict(period, width=240, height=160, corners=CORNERS)
    return dict(id=uid(), title="Survey", created=created, report=report)


def seed(client, *rows):
    with client.app.state.store.connection(write=True) as con:
        con.executemany(
            "INSERT INTO photo_reports(id,title,created,report) VALUES (:id,:title,:created,:report)",
            [dict(row, report=json.dumps(row["report"])) for row in rows],
        )


def search(client, **filters):
    response = client.post(HISTORY, json=filters)
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    return response.json()


def test_recent_picker_limits_payload_and_retains_an_older_library_choice(client):
    path = "/api/photos/recent"
    rows = [visit(created=i // 2) for i in range(40)]
    undated = visit(period=None, created=999)
    seed(client, *rows, undated)
    assert client.get(path).json() == rows[:-13:-1]
    for item in (undated, rows[-2]):
        assert client.get(path, params={"include": item["id"]}).json() == rows[:-13:-1]
    assert client.get(path, params={"include": rows[0]["id"]}).json() == rows[:-12:-1] + [rows[0]]
    assert client.get(path, params={"include": "Bad input"}).status_code == 422
    assert search(client)["dated"] == 40


def test_history_reads_saved_counts_and_skips_undated_reports(client, monkeypatch):
    assert search(client) == dict(dated=0, undated=0, matched=0, items=[], views=[], estimators=[])
    buffer = BytesIO()
    Image.new("RGB", (240, 160), "orange").save(buffer, "JPEG")
    layout = dict(corners=CORNERS, head=[0.05, 0.1, 0.25, 0.4], rows=1, cols=1)
    photo = dict(image=base64.b64encode(buffer.getvalue()).decode(), layout=layout, permission=True)
    prompt = client.post("/api/photos/guide", json=photo).json()["prompt"]
    check = re.search(r'"check" to "([0-9a-f]{16})"', prompt)[1]
    answer = json.dumps({"check": check, "choice": "A1.head"})
    result = client.post(
        "/api/photos/predict", json=dict(photo, method="manual", consent=False, answer=answer)
    )
    token = result.json()["token"]
    body = dict(title="First visit", layout=layout, tokens=[token])
    counts = dict(selected=4, pending=1, duplicate=1, different_size=0, unreadable=1)
    saved = client.post(REPORTS, json=dict(body, period=PERIOD, selection=counts)).json()
    assert client.post(REPORTS, json=body).status_code == 201
    seed(client, visit(period=None))
    library = client.get(REPORTS).json()
    assert saved in library
    assert saved["report"]["selection"] == counts
    assert saved["report"]["period"] == dict(PERIOD, width=240, height=160, corners=CORNERS)

    store = client.app.state.store
    connection = store.connection
    reads = []

    @contextmanager
    def readonly(write=False):
        assert not write
        with connection() as con:
            con.execute("PRAGMA query_only=ON")
            reads.append(con)
            yield con

    with monkeypatch.context() as patch:
        patch.setattr(store, "connection", readonly)
        page = search(client, method="manual")
    assert len(reads) == 1
    assert page == dict(
        dated=1,
        undated=2,
        matched=1,
        items=[saved],
        views=["Bay 4"],
        estimators=[{k: saved["report"][k] for k in ("method", "model", "version")}],
    )
    for private in (photo["image"], token, '"head"', '"image"', '"tokens"'):
        assert private not in json.dumps(page)
    assert client.get(REPORTS).json() == library


def test_local_bounds_require_the_entire_visit_including_exact_endpoints(client):
    early = visit(dict(PERIOD, start="2024-02-29T23:29"), created=9_999_999_999_999)
    exact = visit(created=0)
    late = visit(dict(PERIOD, start="2024-03-01T00:00", end="2024-03-01T00:16"), created=1)
    seed(client, late, exact, early)
    start, end = PERIOD["start"], PERIOD["end"]
    assert search(client)["items"] == [late, exact, early]
    assert search(client, start=start)["items"] == [late, exact]
    assert search(client, end=end)["items"] == [exact, early]
    assert search(client, start=start, end=end)["items"] == [exact]
    assert search(client, start=end)["matched"] == search(client, end=start)["matched"] == 0


def test_labels_are_canonical_and_estimator_variants_stay_exact_across_all_visits(client):
    astra = dict(method="astra", model="Model's 2%", version="Mix  v1")
    newer = dict(astra, version="Mix  v2")
    older = visit(dict(PERIOD, view="CAFÉ   d'Or", display="Straße  A"), astra, created=55)
    recent = visit(dict(PERIOD, view="Café D'Or", display="Straße B", start="2024-02-29T23:55"), newer)
    other = visit()
    seed(client, recent, other, older, visit(dict(PERIOD, view="BAY 4")))
    view = "  cafe\u0301\u00a0 d'or "
    display = " straße \t A "
    page = search(client, view=view, display=display, **astra)
    assert page == dict(
        dated=4,
        undated=0,
        matched=1,
        items=[older],
        views=["Café D'Or", "BAY 4"],
        estimators=[astra, newer, GAZE],
    )
    assert search(client, view=view)["items"] == [recent, older]
    assert search(client, display=display)["items"] == [older]
    assert search(client, version=newer["version"])["items"] == [recent]
    for query in [
        dict(display="STRASSE A"),
        dict(model="model's 2%"),
        dict(version="Mix v1"),
        dict(model="Model's 2% "),
        dict(view="' OR 1=1 --"),
        dict(method="gaze", view=view),
    ]:
        assert search(client, **query) == dict(page, items=[], matched=0)
    assert client.delete(f"{REPORTS}/{recent['id']}").status_code == 204
    stale = search(client, **newer)
    assert stale["matched"] == 0 and newer not in stale["estimators"]
    assert "CAFÉ   d'Or" in stale["views"]


def test_stable_pages_for_tied_starts_and_out_of_range_offsets(client):
    rows = [visit() for _ in range(103)]
    seed(client, *rows)
    rows.reverse()
    assert search(client)["items"] == rows[:20]
    page = search(client, limit=100)
    assert page["matched"] == 103 and page["items"] == rows[:100]
    assert search(client, offset=100) == dict(page, items=rows[100:])
    assert search(client, offset=100, limit=1) == dict(page, items=[rows[100]])
    for offset in (103, 2**64):
        assert search(client, offset=offset) == dict(page, items=[])
    assert search(client, limit=100) == page


def test_filters_are_body_only_and_reject_invalid_queries(client):
    assert client.get(HISTORY).status_code == 405
    assert client.post(HISTORY, headers={"x-sightline": ""}, json={}).status_code == 403
    assert client.post(HISTORY, params={"view": "ignored"}, json={}).status_code == 422
    for invalid in [
        [],
        "stale",
        {"photo": "extra"},
        {"method": "auto"},
        {"method": " manual"},
        {"view": " \t "},
        {"display": ""},
        {"view": "x" * 61},
        {"model": "  "},
        {"version": ""},
        {"start": "2023-02-29T13:00"},
        {"end": "2024-02-29T24:00"},
        {"end": "0000-01-01T08:00"},
        {"start": PERIOD["start"] + "Z"},
        {"end": PERIOD["end"] + ":00"},
        {"start": " " + PERIOD["start"]},
        {"start": PERIOD["end"], "end": PERIOD["end"]},
        {"start": PERIOD["end"], "end": PERIOD["start"]},
        {"offset": -1},
        {"offset": True},
        {"offset": "1"},
        {"offset": 1.0},
        {"limit": 0},
        {"limit": 101},
        {"limit": True},
        {"limit": "1"},
        {"limit": 1.5},
    ]:
        assert client.post(HISTORY, json=invalid).status_code == 422, invalid
