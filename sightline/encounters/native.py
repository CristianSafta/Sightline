"""One metered video request on a verified snapshot, with best-effort remote cleanup."""

from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import httpx

from sightline.astra.client import _CLEANUP_WARNING, ApprovedRequests, _delete, _upload_file
from sightline.astra.evidence import usage_estimate
from sightline.contracts import AnalysisError
from sightline.jobs import Cancelled
from sightline.media import FPS, movie_bytes

from .cloud_frames import _frames, count_frames
from .models import Reading
from .native_protocol import body, verify
from .stream import submit


def _snapshot(path: Path, count: int, digest: str) -> BytesIO:
    # Match the exact file generated when the user imported the clip. Sending
    # a memory snapshot prevents a replacement between verification and upload.
    raw = movie_bytes(path, digest)
    for _ in _frames(raw, count):
        pass
    return BytesIO(raw)


def analyze(
    path: Path,
    times_ms: list[int],
    progress: Callable[[int, str], None],
    get_key: Callable[[], str],
    digest: str,
    *,
    every_frame: bool = False,
) -> Reading:
    progress(3, "Checking the silent video")
    count = count_frames(times_ms)
    duration = round(count * 1000 / FPS)
    with _snapshot(path, count, digest) as movie:
        progress(9, "Uploading the silent video")
        approval = ApprovedRequests(get_key)
        deleted = False
        uploaded = False
        try:
            with approval.client(httpx.Timeout(300, connect=10, write=90, pool=10)) as client:
                file_id = _upload_file(client, movie)
                uploaded = True
                try:
                    progress(22, "Astra is reading the video and checking actions")
                    request = body(file_id, duration, every_frame=every_frame)
                    response = submit(client, request, progress)
                    progress(88, "Removing the uploaded file")
                finally:
                    # Still use the original client to delete the approved upload
                    # after disconnect, cancellation, a timeout or a bad answer.
                    deleted = _delete(client, file_id)
            progress(95, "Checking video timestamps and evidence")
            try:
                reading = verify(response, file_id, duration, deleted=deleted, key=approval.key)
            except AnalysisError as exc:
                estimate = usage_estimate(response).get("cost_usd")
                if estimate is not None:
                    raise AnalysisError(
                        f"{exc} Estimated usage before credits ${estimate:.4f}."
                    ) from None
                raise
            if every_frame and reading.frames < count:
                reading.warnings.append(
                    f"Every frame was requested. Only {reading.frames} of {count} full frames "
                    "were confirmed. Brief actions may be missing."
                )
            if not deleted:
                reading.warnings.append(_CLEANUP_WARNING)
            progress(100, "Astra video analysis complete")
            return reading
        except Exception as exc:
            if uploaded and not deleted:
                safe = f"{exc} " if isinstance(exc, AnalysisError) else ""
                raise AnalysisError(safe + _CLEANUP_WARNING) from None
            if isinstance(exc, (AnalysisError, Cancelled)):
                raise
            raise AnalysisError(
                "Astra video response unconfirmed. Check API usage before retrying."
            ) from None
