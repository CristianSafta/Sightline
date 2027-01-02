"""The provider is replaced at the HTTP transport boundary, never by a real account."""

import base64
import json
import os
import secrets
from io import BytesIO
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from sightline import __main__ as launcher
from sightline.app import create_app
from sightline.astra import visits

PICKS = dict(opening=1, approach=3, contact=5, movement=7, ending=9)
READING = dict(
    paired=True,
    upper=dict(x=700, y=450, name="blue bag"),
    lower=dict(x=650, y=659, name="red bag"),
    look="U",
    reach="A",
    item="H",
    contact=3,
    out=4,
    back=0,
)


def png(i=0, width=32):
    buf = BytesIO()
    note = PngImagePlugin.PngInfo()
    note.add_text("Note", "private-filename")
    Image.new("RGB", (width, 24), (i * 17, 80, 60)).save(buf, format="PNG", pnginfo=note)
    return base64.b64encode(buf.getvalue()).decode()


def payload(n=9):
    return dict(consent=True, pictures=[png(i) for i in range(n)])


def reply(answer):
    return dict(
        status="completed",
        model=visits.MODEL,
        usage={"input_tokens": 160, "output_tokens": 100},
        output=[
            dict(
                type="message",
                role="assistant",
                status="completed",
                content=[dict(type="output_text", text=json.dumps(answer))],
            )
        ],
    )


@pytest.fixture
def local(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secret = "sk-" + secrets.token_hex(18)
    requests = []

    def submit(self, request):
        requests.append(request)
        return httpx.Response(200, json=reply(PICKS if len(requests) == 1 else READING))

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", submit)
    with TestClient(
        create_app(tmp_path, demo=None, ui=None, visit_key=secret),
        base_url="http://127.0.0.1",
        headers={"X-Sightline": "1"},
    ) as c:
        yield c, requests, secret


def test_two_calls_with_only_reencoded_frames(local, caplog, tmp_path):
    c, requests, secret = local
    info = c.get("/api/catalog")
    assert info.json()["visit_astra"] and info.json()["astra"]
    assert secret not in info.text
    assert "OPENAI_API_KEY" not in os.environ
    revision = c.get("/api/openai/connection").json()["revision"]
    for phase, n in [("select", 9), ("label", 5)]:
        r = c.post(visits.PATH + "/" + phase, json=payload(n) | {"revision": revision})
        assert r.status_code == 200 and secret not in r.text
        data = r.json()
        assert data["model"] == visits.MODEL and data["usage"]["input_tokens"] == 160
        if phase == "select":
            assert data["picks"] == [1, 3, 5, 7, 9]
            assert data["revision"] == revision
        else:
            assert all(data[k] == v for k, v in READING.items())
        req = requests[-1]
        assert str(req.url) == "https://api.openai.com/v1/responses"
        assert req.headers["authorization"] == "Bearer " + secret
        assert secret.encode() not in req.content
        body = json.loads(req.content)
        fields = body["text"]["format"]["schema"]["properties"]
        if phase == "select":
            assert fields["opening"]["enum"] == [1, 2, 3, 4, 5]
            assert fields["ending"]["enum"] == [5, 6, 7, 8, 9]
        else:
            assert fields["contact"]["enum"] == [0, 2, 3, 4, 5]
        assert not body["store"] and body["text"]["format"]["strict"]
        assert body["model"] == visits.MODEL
        imgs = [x for x in body["input"][0]["content"] if x["type"] == "input_image"]
        assert len(imgs) == n
        for im in imgs:
            assert im["detail"] == ("high" if phase == "label" else "low")
            raw = base64.b64decode(im["image_url"].split(",")[1])
            assert raw.startswith(b"\xff\xd8") and b"private-filename" not in raw
    assert len(requests) == 2
    assert not c.get("/api/customer-reports").json()
    assert secret not in caplog.text
    for file in tmp_path.rglob("*"):
        if file.is_file() and file.name != ".sightline.lock":
            b = file.read_bytes()
            assert secret.encode() not in b and b"private-filename" not in b


def test_rejects_before_contact(local):
    c, requests, secret = local
    path = visits.PATH + "/select"
    revision = c.get("/api/openai/connection").json()["revision"]
    assert c.post(path, json=payload()).status_code == 409
    assert c.post(path, json=payload() | {"revision": revision - 1}).status_code == 409
    for changes in (
        dict(consent=False),
        dict(consent=1),
        {"pictures": [png()] * 19},
        {"pictures": ["bad"] * 5},
        {"pictures": [png(width=321)] * 5},
        {"pictures": [png()] * 4 + [png(width=31)]},
        {secret: True},
    ):
        r = c.post(path, json=payload() | {"revision": revision} | changes)
        assert r.status_code in (403, 422) and secret not in r.text
    assert c.post(path, json=payload(), headers={"Origin": "https://other.example"}).status_code == 403
    assert c.post(path, json=payload(), headers={"X-Sightline": ""}).status_code == 403
    label = visits.PATH + "/label"
    assert c.post(label, json=payload() | {"revision": revision}).status_code == 422
    assert c.post(label, json=payload(5) | {"revision": revision + 1}).status_code == 409
    assert c.post(label, json=payload(5) | {"revision": 0}).status_code == 409
    assert not requests


@pytest.mark.parametrize("failure", ["denied", "malformed", "transport", "leak", "wrong_model", "quota"])
def test_api_problems_are_redacted_and_not_retried(local, monkeypatch, failure, caplog):
    c, requests, secret = local

    def fail(self, request):
        requests.append(request)
        if failure == "transport":
            raise httpx.ReadTimeout(secret)
        if failure == "leak":
            return httpx.Response(200, json=reply(dict(READING, upper=dict(x=5, y=11, name=secret))))
        if failure == "malformed":
            return httpx.Response(200, text=secret)
        if failure == "wrong_model":
            return httpx.Response(200, json=reply(READING) | dict(model="other"))
        return httpx.Response(429 if failure == "quota" else 401, json={"error": secret})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fail)
    revision = c.get("/api/openai/connection").json()["revision"]
    res = c.post(visits.PATH + "/label", json=payload(5) | {"revision": revision})
    assert len(requests) == 1
    assert res.status_code == 422
    assert secret not in caplog.text + res.text and "other" not in res.text


@pytest.mark.parametrize(
    "change",
    [
        dict(out=0),
        dict(back=5),
        dict(paired=False),
        dict(item="R", back=3),
        dict(contact=5),
        dict(contact=0),
        dict(reach="N", contact=0),
        dict(look="Z"),
        dict(upper={"x": 1002, "y": 1, "name": "a"}),
    ],
)
def test_inconsistent_readings(change):
    with pytest.raises(visits.AnalysisError):
        visits._checked("label", json.dumps(READING | change), 5)


@pytest.mark.parametrize(
    "change", [dict(opening=0), dict(approach=5), dict(movement=10), dict(contact=True)]
)
def test_invalid_selection(change):
    with pytest.raises(visits.AnalysisError):
        visits._checked("select", json.dumps(PICKS | change), 9)


def test_no_key_no_request(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    mock = Mock(side_effect=AssertionError("No connections allowed"))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", mock)
    with TestClient(
        create_app(tmp_path, demo=None, ui=None),
        base_url="http://localhost",
        headers={"X-Sightline": "1"},
    ) as c:
        assert c.post(visits.PATH + "/select", json=payload()).status_code == 409
    mock.assert_not_called()


def test_interactive_key_does_not_echo_or_use_environment(monkeypatch, capsys):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secret = "sk-" + secrets.token_hex(16)
    monkeypatch.setattr(launcher.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(launcher.getpass, "getpass", lambda prompt: secret)
    assert launcher.visit_api_key() == secret
    assert "OPENAI_API_KEY" not in os.environ
    captured = capsys.readouterr()
    assert secret not in captured.out + captured.err
    monkeypatch.setattr(launcher.sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit):
        launcher.visit_api_key()
