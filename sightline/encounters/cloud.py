"""Bounded, opt-in analysis of a shopper visit. No movie upload, retries or prompt persistence."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import httpx

from sightline.astra.client import ApprovalExpired, ApprovedRequests, _post
from sightline.astra.evidence import usage_estimate, verified_answer
from sightline.contracts import AnalysisError
from sightline.jobs import Cancelled
from sightline.media import FPS, movie_bytes

from .cloud_frames import (
    DETAIL_EDGE,
    GAZE_EDGE,
    MAX_DETAILS,
    MovieSource,
    count_frames,
    pictures,
    previews,
)
from .cloud_protocol import VERSION, Packet, checked_review, parse_gaze, selected_times
from .models import Event, Reading

__all__ = [
    "Packet",
    "analyze",
    "detail_packet",
    "gaze_packet",
    "parse_detail",
    "parse_gaze",
    "survey_packet",
]

# A reproducible permutation, without timestamps. The gaze pass sees no
# supplied actions or local predictions. All frames in the batch remain visible.
_ORDER = (5, 1, 10, 3, 8, 0, 6, 11, 4, 9, 2, 7)
_UNKNOWN = "Astra response unconfirmed. Check API usage before starting again."


def gaze_packet(path: MovieSource, times_ms: list[int]) -> Packet:
    count = count_frames(times_ms)
    order = tuple(times_ms[i] for i in _ORDER)
    return Packet("gaze", order, pictures(path, count, order, GAZE_EDGE))


def survey_packet(path: MovieSource, times_ms: list[int]) -> Packet:
    return Packet("survey", *previews(path, count_frames(times_ms)))


def detail_packet(path: MovieSource, survey: Packet, answer: str) -> Packet:
    times = selected_times(survey, answer)
    count = round(times[-1] * FPS / 1000) + 1
    return Packet("detail", times, pictures(path, count, times, DETAIL_EDGE))


def parse_detail(packet: Packet, answer: str) -> tuple[list[Event] | None, list[str]]:
    """Re-use the production evidence checks for a separate, offline evaluation."""
    events, warnings, _ = checked_review(packet, answer)
    return events, warnings


@dataclass
class _Meter:
    """Count submissions even if their receipts never arrive. Never infer a missing charge."""

    requests: int = 0
    frames: int = 0
    model: str = ""
    cost_usd: float | None = 0.0

    def ask(self, packet: Packet, get_key: Callable[[], str]) -> str:
        if self.requests >= 3 or self.frames + len(packet.pictures) > 60:
            raise AnalysisError("Reached the approved request limit.")
        body = packet.body()
        approval = ApprovedRequests(get_key)
        try:
            with approval.client(httpx.Timeout(180, connect=10, write=45)) as client:
                try:
                    response = _post(client, "responses", json=body)
                finally:
                    # Count a dispatched request even if its receipt was lost.
                    if approval.key:
                        self.requests += 1
                        self.frames += len(packet.pictures)
            model, answer = verified_answer(response, medium="photo")
            if self.model and self.model != model:
                raise AnalysisError(
                    "The model changed between requests. The results cannot be combined."
                )
            self.model = model
            if approval.key in answer or "sk-" in answer.lower():
                raise AnalysisError("Unexpected content in the model response.")
            price = usage_estimate(response).get("cost_usd")
            if price is None or self.cost_usd is None:
                self.cost_usd = None
            else:
                self.cost_usd = round(self.cost_usd + price, 8)
            return answer
        except (ApprovalExpired, Cancelled):
            raise
        except AnalysisError:
            self.cost_usd = None
            raise
        except Exception:
            # Never forward HTTP exceptions, provider bodies, headers or user images.
            self.cost_usd = None
            raise AnalysisError(_UNKNOWN) from None


def analyze(
    path: Path,
    times_ms: list[int],
    progress: Callable[[int, str], None],
    get_key: Callable[[], str],
    digest: str,
) -> Reading:
    """The caller approves and binds this job to one connection before enqueueing."""
    meter = _Meter()
    warnings = []
    progress(3, "Preparing shared gaze samples")
    movie = movie_bytes(path, digest)
    eyes = gaze_packet(movie, times_ms)
    progress(12, "Estimating attention in 12 pictures")
    answer = meter.ask(eyes, get_key)
    try:
        gaze = parse_gaze(eyes, answer)
    except AnalysisError as error:
        # A completed but structurally inconsistent gaze answer has no bearing
        # on the independent action task. Do not repeat the request.
        gaze = []
        warnings.append(str(error))
    del eyes, answer

    events = None
    action_frames_ms = None
    camera_moved = None
    try:
        progress(38, "Checking motion across the clip")
        survey = survey_packet(movie, times_ms)
        choice = ""
        if len(survey.pictures) > MAX_DETAILS:
            progress(46, f"Choosing evidence from {len(survey.pictures)} previews")
            choice = meter.ask(survey, get_key)
        progress(63, "Preparing full-size evidence")
        detail = detail_packet(movie, survey, choice)
        progress(72, "Checking product actions and shelf changes")
        observations = meter.ask(detail, get_key)
        action_frames_ms = list(detail.times_ms)
        progress(95, "Verifying evidence timestamps")
        events, notes, camera_moved = checked_review(detail, observations)
        warnings.extend(notes)
        if any(b - a > 2500 for a, b in pairwise(detail.times_ms)):
            warnings.append(
                "Some evidence frames are over 2.5 seconds apart. Brief actions can be missed."
            )
    except AnalysisError as error:
        if not gaze:
            raise
        warnings.append(f"Action review incomplete. {error}")
    if not gaze and events is None:
        raise AnalysisError("Astra could not verify either part of this visit. Check API usage.")
    progress(100, "Astra analysis complete" if gaze and events is not None else "Partial Astra result")
    return Reading(
        model=meter.model,
        version=VERSION,
        gaze=gaze,
        events=events,
        warnings=warnings,
        camera_moved=camera_moved,
        requests=meter.requests,
        frames=meter.frames,
        action_frames_ms=action_frames_ms,
        cost_usd=meter.cost_usd,
    )
