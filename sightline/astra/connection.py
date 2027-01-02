"""One OpenAI connection per local Sightline server. Never export a credential."""

import base64
import re
import secrets
import time
from threading import RLock

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import APIRouter, HTTPException, Request

from sightline.contracts import AnalysisError
from sightline.storage import Conflict

from .client import _BASE_URL, _key
from .protocol import MODEL

PATH = "/api/openai"


class Connection:
    """A single operator can disconnect a key without modifying the process environment."""

    def __init__(self, key: str | None = None):
        self._session = key
        self._use_env = True
        self._lock = RLock()
        # Tie browser approval to this process as well as to the key. Otherwise
        # a still-open tab could reuse revision 1 after a server restart.
        self._revision = 2 + secrets.randbits(48)
        self._pending: tuple[float, rsa.RSAPrivateKey] | None = None

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    def key(self, revision: int | None = None) -> str:
        with self._lock:
            if revision is not None and revision != self._revision:
                raise AnalysisError("OpenAI connection changed. Review the analysis before restarting.")
            return self._session or (_key() if self._use_env else "")

    def require_revision(self, revision: int | None) -> int:
        """Never substitute the server's current connection for a missing browser approval."""
        with self._lock:
            if not self.key():
                raise Conflict("Connect OpenAI in the Sightline header to use Astra.")
            if revision != self._revision:
                raise Conflict(
                    "The OpenAI connection changed. Review the analysis and approve it again."
                )
            return revision

    def status(self):
        with self._lock:
            source = "session" if self._session else "server" if self.key() else "none"
            return {"source": source, "revision": self._revision}

    def disconnect(self):
        with self._lock:
            self._session = None
            self._use_env = False
            self._pending = None
            self._revision += 1
            return self.status()

    def begin(self):
        # One short-lived wrapping key. Only ciphertext crosses the browser network boundary.
        with self._lock:
            if self.key():
                raise HTTPException(
                    409, "OpenAI is already configured. Disconnect before changing keys."
                )
            private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
            self._pending = (time.monotonic() + 30, private)
            der = private.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
            return {"spki": base64.b64encode(der).decode()}

    def connect(self, ciphertext: bytes):
        with self._lock:
            pending, self._pending = self._pending, None
            if self.key() or not pending or time.monotonic() > pending[0]:
                raise HTTPException(409, "Connection expired or changed. Reopen OpenAI settings.")
            try:
                key = (
                    pending[1]
                    .decrypt(
                        ciphertext,
                        padding.OAEP(
                            mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None
                        ),
                    )
                    .decode("ascii")
                )
                if not re.fullmatch(r"sk-[A-Za-z0-9_.-]{17,315}", key):
                    raise ValueError
            except (ValueError, TypeError):
                raise HTTPException(
                    422, "Could not accept this key. Copy the full project key again."
                ) from None
            self._session = key
            self._revision += 1
            return self.status()


def check_model(key: str):
    """Explicit, metadata-only check. Never expose provider errors or headers."""
    error = "Could not check Astra. Check your connection and try again."
    try:
        with httpx.Client(
            base_url=_BASE_URL,
            headers={"Authorization": f"Bearer {key}"},
            follow_redirects=False,
            trust_env=False,
            timeout=12,
        ) as client:
            response = client.get(f"models/{MODEL}")
        if response.status_code == 200 and response.json().get("id") == MODEL:
            return {"model": MODEL}
        if response.status_code == 401:
            error = "OpenAI rejected this key. Disconnect and enter a valid project key."
        elif response.status_code in (403, 404):
            error = "Cannot confirm Astra access. Check model access and Models read permission."
        elif response.status_code == 429:
            error = "OpenAI reported a limit. Check your project limits and billing."
    except Exception:
        pass
    raise HTTPException(422, error)


def make_router(connection: Connection) -> APIRouter:
    router = APIRouter(prefix=PATH)
    router.add_api_route("/connection", connection.status, methods=["GET"])
    router.add_api_route("/connection", connection.disconnect, methods=["DELETE"])
    router.add_api_route("/prepare", connection.begin, methods=["POST"])

    @router.post("/connection")
    async def connect(request: Request):
        if request.headers.get("content-type") != "application/octet-stream":
            raise HTTPException(415, "Use the local OpenAI connection dialog.")
        data = await request.body()
        if len(data) != 384:
            raise HTTPException(422, "Invalid connection request.")
        return connection.connect(data)

    @router.post("/check")
    def check():
        revision = connection.revision
        key = connection.key(revision)
        if not key:
            raise HTTPException(409, "Connect OpenAI first.")
        result = check_model(key)
        connection.key(revision)
        return result

    return router
