"""No source media, models or real reviews required."""

import json

import pytest
from fastapi.testclient import TestClient

from sightline.app import create_app
from sightline.contracts import AnalysisError, Layout
from sightline.cue_review import CueFiles, check, read_review
from sightline.cues import SCHEMA, SEED, schedule
from sightline.media import Movie

GRID = dict(head=(0, 0, 0.2, 0.2), corners=((0.4, 0), (1, 0), (1, 1), (0.4, 1)))


@pytest.fixture
def client(tmp_path):
    with TestClient(
        create_app(tmp_path, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    ) as c:
        yield c


def new_study(client, duration=20000, cols=3, demo=False):
    store = client.app.state.store
    with store.uploading() as mid:
        store.path(mid).write_bytes(b"demo")
        store.path(mid).with_suffix(".webp").write_bytes(b"image")
        store.add_media(mid, Movie(320, 180, duration, "fixture", 4), demo=demo)
    sid = store.create_study(mid, "Trial", Layout(**GRID, cols=cols))
    return f"/api/studies/{sid}"


def review(cohort="held-out", code="p05"):
    entry = schedule(cohort)[code][1]
    values = [z for target in entry["targets"] for z in ["unknown", *[target] * 4]]
    return dict(
        schema=SCHEMA,
        cohort=cohort,
        participant=code,
        **entry,
        order=2,
        seed=SEED,
        rows=2,
        cols=3,
        duration_ms=20000,
        step_ms=500,
        reviewed=True,
        cue_ms=[i * 2500 for i in range(8)],
        hold_ms=[i * 2500 + 625 for i in range(8)],
        end_ms=20125,
        reference=values,
    )


def payload():
    left = review()
    right = review()
    left["reference"][1] = right["reference"][1] = "unknown"
    left["reference"][3] = right["reference"][7] = "unknown"
    return dict(primary=json.dumps(left), secondary=json.dumps(right))


def test_independent_review_agreement_excludes_forced_transitions():
    data = payload()
    result = check(CueFiles(**data))
    p = result.preview()
    assert p["agreed_held"] == 29 and p["agreed_unknown"] == 1 and p["disputed"] == 2
    assert p["conflicts"] == [3, 7] and p["peak_delay_ms"] == 125
    assert p["values"].count("unknown") == 11
    assert all(p["values"][n] == "unknown" for n in [1, 3, 7, *range(0, 40, 5)])
    single = check(CueFiles(primary=data["primary"])).preview()
    assert single["supported"] == 30 and single["agreed_held"] is None
    assert single["conflicts"] == [] and single["disputed"] is None
    assert read_review(json.dumps(review("development", "d02"))).participant == "d02"


def test_two_review_files_must_match_attempt_and_schedule():
    item = payload()
    for other in [review(code="p04"), review() | {"end_ms": 20003}]:
        with pytest.raises(AnalysisError, match="same timed attempt"):
            check(CueFiles(primary=item["primary"], secondary=json.dumps(other)))


@pytest.mark.parametrize(
    "change",
    [
        {"schema": "v2"},
        {"order": True},
        {"order": 1},
        {"participant": "p99"},
        {"rows": 3},
        {"duration_ms": 20001},
        {"step_ms": 250},
        {"reviewed": False},
        {"reviewed": 1},
        {"hold_ms": [500] * 8},
        {"cue_ms": [16 + i * 2500 for i in range(8)]},
        {"end_ms": 20126},
        {"end_ms": 19999},
        {"seed": -1},
        {"seed": True},
        {"tags": []},
        {"targets": ["off"] * 8},
        {"reference": ["off"] * 40},
        {"reference": ["unknown"] * 39},
        {"reference": [None] * 40},
    ],
)
def test_reject_wrong_plan_shape_timing_and_reference(change):
    with pytest.raises(AnalysisError):
        read_review(json.dumps(review() | change))


def test_reject_wrong_zone_even_when_transitions_are_unknown():
    r = review()
    r["reference"][1] = "off"
    with pytest.raises(AnalysisError, match="hold"):
        read_review(json.dumps(r))
    with pytest.raises(AnalysisError, match="Practice"):
        read_review(json.dumps(review("practice", "practice")))
    for raw in ["{", "{}", "[" * 1200 + "]" * 1200, json.dumps(review())[:-1] + ',"reviewed":true}']:
        with pytest.raises(AnalysisError):
            read_review(raw)


def test_explicit_import_no_raw_files_retained_and_require_fresh_state(client):
    path = new_study(client)
    url = path + "/reference/cues"
    body = payload()
    preview = client.post(url + "/preview", json=body)
    assert preview.status_code == 200 and "no-store" in preview.headers["cache-control"]
    assert client.get(path).json()["reference"] == [None] * 40
    labels = preview.json()["values"]
    save = dict(**body, values=labels, confirmed=True, revision=0)
    for change in [
        {"confirmed": 1},
        {"confirmed": False},
        {"revision": True},
        {"values": labels[1:]},
        {"values": labels[:3] + [review()["reference"][3]] + labels[4:]},
        {"values": ["A1", *labels[1:]]},
        {"values": [None] * 40},
        {"extra": "x"},
    ]:
        assert client.put(url, json=save | change).status_code == 422
    assert client.put(url, json=save | {"revision": 1}).status_code == 409
    assert client.get(path).json()["revision"] == 0
    labels[2] = "unknown"
    saved = client.put(url, json=save)
    assert saved.status_code == 200, saved.text
    study = saved.json()
    assert study["reference"] == labels and study["revision"] == 1
    assert study["cue_review"] == dict(
        schema=SCHEMA,
        condition=review()["condition"],
        cohort="held-out",
        reviews=2,
        agreed_held=29,
        agreed_unknown=1,
        disputed=2,
        supported=29,
        scorable=28,
        revision=1,
    )
    assert all(
        k not in saved.text
        for k in ["participant", "p05", "hold_ms", "cue_ms", "targets", "20125", "seed", "261225"]
    )
    assert client.get(path).json() == study
    assert client.post(url + "/preview", json=body).status_code == 409
    assert client.put(url, json=save).status_code == 409
    # Later manual edits have a different revision and remain visible as such.
    labels[4] = "unknown"
    edited = client.put(path + "/reference", json=dict(revision=1, values=labels)).json()
    assert edited["revision"] == 2 and edited["cue_review"] == study["cue_review"]


def test_reject_wrong_study_and_racing_enqueue(client):
    body = payload()
    for options in [dict(duration=19999), dict(cols=2), dict(demo=True)]:
        path = new_study(client, **options)
        assert client.post(path + "/reference/cues/preview", json=body).status_code == 409
    path = new_study(client)
    url = path + "/reference/cues"
    labels = client.post(url + "/preview", json=body).json()["values"]
    store = client.app.state.store
    # An attempted run even if subsequently cancelled makes the clip ineligible.
    key = store.enqueue(path.split("/")[-1], "manual")
    store.cancel(key)
    store.delete_run(key)
    assert (
        client.put(url, json=dict(**body, values=labels, revision=0, confirmed=True)).status_code == 409
    )
    assert client.get(path).json()["reference"] == [None] * 40


def test_request_boundaries(client):
    url = new_study(client) + "/reference/cues/preview"
    assert client.post(url, json={"primary": "x" * 8193}).status_code == 422
    assert client.post(url, json={"primary": "x" * 25000}).status_code == 413
    assert (
        client.post(url, json={"primary": json.dumps(review("practice", "practice"))}).status_code == 422
    )
    assert (
        client.post(url, json={"primary": json.dumps(review("development", "d01"))}).status_code == 200
    )
