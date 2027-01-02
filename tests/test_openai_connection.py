"""Dashboard connection lifecycle, consent boundaries and credential handling."""

import base64
import os
import secrets
from unittest.mock import Mock

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from fastapi.testclient import TestClient

from sightline.app import create_app
from sightline.astra.connection import MODEL, Connection
from sightline.contracts import AnalysisError

PATH = "/api/openai/connection"
CHECK = "/api/openai/check"
PREPARE = "/api/openai/prepare"
BINARY = {"Content-Type": "application/octet-stream"}


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    network = Mock(side_effect=AssertionError("Unexpected network activity"))
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", network)
    with TestClient(
        create_app(tmp_path, demo=None, ui=None),
        base_url="http://localhost",
        headers={"X-Sightline": "1"},
    ) as c:
        yield c, network


def wrap(client, secret):
    response = client.post(PREPARE)
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    public = serialization.load_der_public_key(base64.b64decode(response.json()["spki"]))
    return public.encrypt(
        secret.encode(),
        padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
    )


def test_connect_check_and_disconnect(local, caplog, tmp_path):
    client, network = local
    secret = "sk-" + secrets.token_hex(68)
    assert client.get(PATH).json()["source"] == "none"
    assert client.post(CHECK).status_code == 409
    cipher = wrap(client, secret)
    assert secret.encode() not in cipher
    result = client.post(PATH, content=cipher, headers=BINARY)
    assert result.json() == {"source": "session", "revision": client.app.state.workers.openai.revision}
    assert 2 < result.json()["revision"] < 2**53
    assert client.get(PATH).json() == result.json()
    assert not os.getenv("OPENAI_API_KEY")
    catalog = client.get("/api/catalog")
    assert catalog.json()["astra"] and catalog.json()["visit_astra"]
    assert client.post(PREPARE).status_code == 409
    network.assert_not_called()
    network.side_effect = None
    network.return_value = httpx.Response(200, json={"id": MODEL, "ignored": secret})
    checked = client.post(CHECK)
    assert checked.json() == {"model": MODEL}
    network.assert_called_once()
    req = network.call_args.args[-1]
    assert str(req.url) == f"https://api.openai.com/v1/models/{MODEL}"
    assert req.method == "GET" and not req.content
    assert req.headers["authorization"] == "Bearer " + secret
    assert client.delete(PATH).json()["source"] == "none"
    assert not client.get("/api/catalog").json()["astra"]
    assert not client.app.state.workers.openai.key()
    assert client.post(PATH, content=cipher, headers=BINARY).status_code == 409
    assert client.post(CHECK).status_code == 409
    assert secret not in caplog.text + result.text + catalog.text + checked.text
    for p in tmp_path.rglob("*"):
        if p.is_file() and p.name != ".sightline.lock":
            assert secret.encode() not in p.read_bytes()


def test_reject_plaintext_cross_origin_invalid_and_oversize(local, caplog):
    client, network = local
    secret = "sk-" + secrets.token_hex(24)
    assert client.post(PREPARE, headers={"Origin": "https://external.invalid"}).status_code == 403
    assert client.post(PREPARE, headers={"X-Sightline": ""}).status_code == 403
    rejected = client.post(PATH, json={"key": secret})
    assert rejected.status_code == 415 and secret not in rejected.text
    assert client.post(PATH, content=secret, headers=BINARY).status_code == 422
    assert client.post(PATH, content=b"0" * 385, headers=BINARY).status_code == 413
    for bad in (secret + "\r\n", "wrong-prefix" + secret):
        sealed = wrap(client, bad)
        assert client.post(PATH, content=sealed, headers=BINARY).status_code == 422
        assert client.get(PATH).json()["source"] == "none"
    assert secret not in caplog.text
    network.assert_not_called()


def test_model_check_redacts_failure_and_never_follows_redirects(local, caplog):
    client, network = local
    secret = "sk-" + secrets.token_hex(24)
    client.post(PATH, content=wrap(client, secret), headers=BINARY).raise_for_status()
    for status in (301, 401, 403, 404, 429, 503, 200):
        network.reset_mock()
        network.side_effect = None
        network.return_value = httpx.Response(
            status, headers={"location": "https://other.invalid"}, text=secret
        )
        result = client.post(CHECK)
        network.assert_called_once()
        assert result.status_code == 422 and secret not in result.text
    network.side_effect = httpx.ReadTimeout(secret)
    result = client.post(CHECK)
    assert result.status_code == 422 and secret not in result.text + caplog.text


def test_server_key_stays_managed_and_queued_work_cannot_switch_accounts(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-only")
    connection = Connection()
    revision = connection.revision
    assert connection.status()["source"] == "server"
    connection.disconnect()
    assert not connection.key() and os.environ["OPENAI_API_KEY"] == "offline-only"
    with pytest.raises(AnalysisError, match="changed"):
        connection.key(revision)
    assert Connection().key() == "offline-only"
