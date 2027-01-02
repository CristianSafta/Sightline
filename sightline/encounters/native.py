"""Up to two metered responses on one verified upload, with best-effort cleanup."""

from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import httpx

from sightline.astra.client import (
    _CLEANUP_WARNING,
    ApprovalExpired,
    ApprovedRequests,
    _delete,
    _upload_file,
)
from sightline.astra.evidence import usage_estimate
from sightline.contracts import AnalysisError
from sightline.jobs import Cancelled
from sightline.media import FPS, movie_bytes

from .cloud_frames import _frames, count_frames
from .models import Density, GazeMode, Reading, gaze_plan, sample_times
from .native_protocol import VideoPart, assemble, body, verify_part
from .stream import submit


def _snapshot(path: Path, count: int, digest: str) -> BytesIO:
    # Match the exact file generated when the user imported the clip. Sending
    # a memory snapshot prevents a replacement between verification and upload.
    raw = movie_bytes(path, digest)
    for _ in _frames(raw, count):
        pass
    return BytesIO(raw)


def _read(
    client: httpx.Client,
    file_id: str,
    duration: int,
    plan: list[list[int]],
    progress: Callable[[int, str], None],
    key: str,
    *,
    every_frame: bool,
    study: bool,
) -> list[VideoPart]:
    parts = []
    for index, clock in enumerate(plan):

        def update(percent: int, stage: str, part: int = index):
            if len(plan) == 2:
                # Map each stream's progress into half of the 22–88% reading stage.
                percent = 22 + part * 33 + (percent - 22) // 2
                stage = f"Request {part + 1} of 2 · {stage}"
            progress(percent, stage)

        update(
            22, "Astra is checking gaze" if index else "Astra is reading the video and checking actions"
        )
        request = body(
            file_id, duration, every_frame=every_frame, clock=None if study else clock, review=index == 0
        )
        response = None
        try:
            response = submit(client, request, update)
            part = verify_part(
                response,
                file_id,
                duration,
                clock,
                key=key,
                exact=every_frame and not study,
                review=index == 0,
            )
            if parts and part.model != parts[0].model:
                raise AnalysisError("Astra model changed between requests.")
            if len(plan) > 1 and not index and not part.gaze:
                raise AnalysisError(
                    "Astra could not verify gaze. Stopped before the second request. Check API usage."
                )
        except ApprovalExpired:
            raise
        except AnalysisError as exc:
            if parts:
                break
            estimate = usage_estimate(response).get("cost_usd") if response else None
            if estimate is not None:
                raise AnalysisError(f"{exc} Estimated usage before credits ${estimate:.4f}.") from None
            raise
        parts.append(part)
    return parts


def analyze(
    path: Path,
    times_ms: list[int],
    progress: Callable[[int, str], None],
    get_key: Callable[[], str],
    digest: str,
    *,
    every_frame: bool = False,
    density: Density = "standard",
    study: bool = False,
) -> Reading:
    progress(3, "Checking the silent video")
    count = count_frames(times_ms)
    duration = round(count * 1000 / FPS)
    mode: GazeMode = "every" if every_frame else density
    plan = [sample_times(duration)] if study else gaze_plan(duration, mode)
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
                    parts = _read(
                        client,
                        file_id,
                        duration,
                        plan,
                        progress,
                        approval.key,
                        every_frame=every_frame,
                        study=study,
                    )
                    progress(88, "Removing the uploaded file")
                finally:
                    # Still use the original client to delete the approved upload
                    # after disconnect, cancellation, a timeout or a bad answer.
                    deleted = _delete(client, file_id)
            progress(95, "Checking video timestamps and evidence")
            reading = assemble(parts, plan, duration, deleted=deleted, density=None if study else mode)
            if study and every_frame and reading.frames < count:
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
