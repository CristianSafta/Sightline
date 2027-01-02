"""One opt-in, bounded, non-retried video request with best-effort remote cleanup."""

import base64
import os
import re
from collections.abc import Callable
from io import BytesIO
from typing import BinaryIO

import av
import httpx

from sightline.contracts import Analysis, AnalysisError, Clip
from sightline.geometry import marked_guide
from sightline.media import movie_bytes

from .evidence import verified_analysis
from .protocol import INSTRUCTIONS, MODEL, answer_schema, clip_check, task

_CLEANUP_WARNING = "Remote file deletion was unconfirmed. A one-hour expiry was requested."
_BASE_URL = "https://api.openai.com/v1/"


def _key() -> str:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    return key if re.fullmatch(r"[!-~]{1,4096}", key) else ""


def available() -> bool:
    """Local configuration only. Model access is unknown until an approved run."""
    return bool(_key())


class ApprovalExpired(AnalysisError):
    """A request was stopped before it could reach the provider."""


class ApprovedRequests:
    """One submission or upload/analysis/cleanup sequence on the approved connection."""

    def __init__(self, get_key: Callable[[], str]):
        self._get_key = get_key
        self.key = ""

    def _authorize(self, request: httpx.Request) -> None:
        # HTTPX runs request hooks after serializing JSON and constructing the
        # upload, just before invoking the transport. Never refresh a credential
        # for cleanup. A DELETE must use the key that owns the uploaded file.
        url = str(request.url)
        if request.method == "POST" and url in (_BASE_URL + "files", _BASE_URL + "responses"):
            try:
                current = self._get_key()
            except AnalysisError:
                current = ""
            if not current or (self.key and current != self.key):
                raise ApprovalExpired(
                    "The OpenAI connection changed. Check API usage before starting again."
                )
            self.key = current
        elif request.method != "DELETE" or not self.key or not url.startswith(_BASE_URL + "files/"):
            raise AnalysisError("Unexpected provider request.")
        request.headers["Authorization"] = f"Bearer {self.key}"

    def client(self, timeout: httpx.Timeout) -> httpx.Client:
        return httpx.Client(
            base_url=_BASE_URL,
            event_hooks={"request": [self._authorize]},
            follow_redirects=False,
            trust_env=False,
            timeout=timeout,
        )


def _guide(clip: Clip, snapshot: bytes) -> str:
    # The app normalizes footage on ingestion. Check the most important boundary
    # again here before opening a connection, especially the absence of audio.
    try:
        with (
            BytesIO(snapshot) as file,
            av.open(file, format="mov", container_options={"protocol_whitelist": "pipe"}) as video,
        ):
            if len(video.streams) != 1 or len(video.streams.video) != 1:
                raise AnalysisError("Astra accepts one silent video track. Import the clip again.")
            track = video.streams.video[0]
            # MP4 time scales can truncate the final millisecond when muxing.
            if (
                not track.duration
                or abs(round(track.duration * track.time_base * 1000) - clip.duration_ms) > 1
            ):
                raise AnalysisError("Video duration differs from the selected clip. Import it again.")
            image = next(video.decode(track)).to_ndarray(format="bgr24")
        return base64.b64encode(marked_guide(image, clip.layout)).decode("ascii")
    except (OSError, av.error.FFmpegError, ValueError, StopIteration):
        raise AnalysisError(
            "The silent video or its first frame is unreadable. Import the clip again."
        ) from None


def _body(clip: Clip, check: str, guide: str, file_id: str) -> dict:
    content = [
        {"type": "input_video_reference", "execution": "server", "file_id": file_id},
        {"type": "input_image", "detail": "high", "image_url": f"data:image/png;base64,{guide}"},
        {"type": "input_text", "text": task(clip, check)},
    ]
    return {
        "model": MODEL,
        "store": False,
        "prompt_cache_options": {"mode": "explicit"},
        "service_tier": "default",
        "tools": [{"type": "video_read", "execution": "server"}],
        "max_tool_calls": 8,
        "max_output_tokens": 6144,
        "reasoning": {"effort": "medium"},
        "instructions": INSTRUCTIONS,
        "input": [{"role": "user", "content": content}],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "shelf_observations",
                "strict": True,
                "schema": answer_schema(clip, check),
            }
        },
    }


def _check_status(response: httpx.Response, endpoint: str) -> None:
    status = response.status_code
    if status in (401, 403, 404):
        raise AnalysisError("Check the server API key, project permissions and GPT-6.3 Astra access.")
    if status == 429:
        raise AnalysisError("OpenAI rate or quota limit reached. Check API usage before retrying.")
    if not response.is_success:
        raise AnalysisError(
            f"OpenAI returned HTTP {status} during {endpoint}. No automatic retry was made."
        )


def _post(client: httpx.Client, endpoint: str, **kwargs) -> dict:
    # In particular, never echo exception details or provider error bodies to a
    # browser. They may include fragments of the key, prompts or filenames.
    try:
        response = client.post(endpoint, **kwargs)
        _check_status(response, endpoint)
        body = response.json()
        if not isinstance(body, dict):
            raise ValueError
        return body
    except (httpx.HTTPError, OSError, ValueError, RecursionError):
        if endpoint == "files":
            raise AnalysisError("Upload was unconfirmed. A one-hour expiry was requested.") from None
        raise AnalysisError("Astra response unconfirmed. Check API usage before retrying.") from None


def _upload_file(client: httpx.Client, file: BinaryIO) -> str:
    data = _post(
        client,
        "files",
        data={
            "purpose": "user_data",
            "expires_after[anchor]": "created_at",
            "expires_after[seconds]": "3600",
        },
        files={"file": ("clip.mp4", file, "video/mp4")},
    )
    file_id = data.get("id")
    if not isinstance(file_id, str) or not re.fullmatch(r"file[-_][A-Za-z0-9_-]{1,59}", file_id):
        raise AnalysisError("Missing or invalid upload receipt. A one-hour expiry was requested.")
    return file_id


def _delete(client: httpx.Client, file_id: str) -> bool:
    for _ in range(2):
        try:
            response = client.delete(f"files/{file_id}", timeout=10)
            if response.is_success:
                receipt = response.json()
                if (
                    isinstance(receipt, dict)
                    and receipt.get("id") == file_id
                    and receipt.get("deleted") is True
                ):
                    return True
        except (httpx.HTTPError, OSError, ValueError, RecursionError):
            continue
    return False


def analyze(
    clip: Clip, progress: Callable[[int], None], *, get_key: Callable[[], str] | None = None
) -> Analysis:
    """Operator consent must be checked by the caller before enqueueing this job."""
    progress(1)
    snapshot = movie_bytes(clip.path, clip.digest)
    check = clip_check(clip, snapshot=snapshot)
    guide = _guide(clip, snapshot)
    progress(7)
    if get_key is None:
        if not available():
            raise AnalysisError("Set OPENAI_API_KEY on the server or use the manual handoff.")
        get_key = _key
    approval = ApprovedRequests(get_key)
    with approval.client(httpx.Timeout(240, connect=10, write=60, pool=10)) as client:
        with BytesIO(snapshot) as file:
            file_id = _upload_file(client, file)
        try:
            try:
                progress(20)
                body = _body(clip, check, guide, file_id)
                response = _post(client, "responses", json=body)
                progress(90)
                result = verified_analysis(clip, check, response, file_id)
            finally:
                deleted = _delete(client, file_id)
            progress(100)
        except Exception as error:
            # Cancellation can be raised by any progress callback, including
            # the last one. Never lose a remote cleanup failure or echo
            # exception text from a provider, driver or callback.
            if not deleted:
                safe = f"{error} " if isinstance(error, AnalysisError) else ""
                raise AnalysisError(safe + _CLEANUP_WARNING) from None
            raise
    result.metadata["remote_deleted"] = deleted
    if not deleted:
        result.metadata["cleanup_warning"] = _CLEANUP_WARNING
    return result
