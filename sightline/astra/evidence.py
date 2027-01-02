"""Use receipts from the API, not frame counts or confidence reported by a model."""

import re
from bisect import bisect_left
from collections import Counter
from datetime import date
from typing import Literal

from sightline.contracts import Analysis, AnalysisError, Clip, Observation

from .protocol import MODEL, VERSION, parse_samples

MAX_SKEW_MS = 125  # half the requested 4 fps spacing


def _tokens(n: object) -> bool:
    return type(n) is int and 0 <= n <= 2_000_000


def usage_estimate(response: dict) -> dict:
    """Published Standard token rates, in USD. No per-video-read fee."""
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return {}
    inputs, outputs = usage.get("input_tokens"), usage.get("output_tokens")
    if not (_tokens(inputs) and _tokens(outputs)):
        return {}
    result = {"input_tokens": inputs, "output_tokens": outputs}
    details = usage.get("input_tokens_details", {})
    if response.get("service_tier", "default") != "default" or not isinstance(details, dict):
        return result
    cached = details.get("cached_tokens", 0)
    written = details.get("cache_write_tokens", 0)
    ttl = details.get("cache_write_tokens_details") or {}
    if not (_tokens(cached) and _tokens(written) and isinstance(ttl, dict)) or cached + written > inputs:
        return result
    # The request disables implicit caching. If the server does report a write,
    # apply the documented default TTL unless a 12 h write is specifically reported.
    long_write = ttl.get("ttl_12h_tokens", 0)
    short_write = ttl.get("ttl_30m_tokens", written)
    if not (_tokens(short_write) and _tokens(long_write)) or short_write + long_write != written:
        return result
    long_context = inputs > 272_000
    cost = (inputs - cached - written) * 8 + cached * 0.40 + short_write * 10 + long_write * 20
    cost = cost * (2 if long_context else 1) + outputs * (60 if long_context else 40)
    return result | {
        "cached_tokens": cached,
        "cache_write_tokens": written,
        "cost_usd": round(cost / 1_000_000, 8),
        "rate_card": "Standard USD 2026-12-25",
    }


def verified_answer(response: dict, *, medium: Literal["photo", "video"]) -> tuple[str, str]:
    """Return the resolved model and a single final answer for the medium-specific parser."""
    if response.get("status") != "completed" or response.get("error") is not None:
        if medium == "video":
            raise AnalysisError("Astra stopped before finishing. Try a shorter clip or check API usage.")
        raise AnalysisError("Astra stopped before finishing. Check API usage before retrying.")

    model = response.get("model")
    try:
        if not isinstance(model, str) or not re.fullmatch(
            re.escape(MODEL) + r"(-[0-9]{4}-[0-9]{2}-[0-9]{2})?", model
        ):
            raise ValueError
        if model != MODEL:
            date.fromisoformat(model[-10:])
    except ValueError:
        raise AnalysisError("The provider did not confirm the requested Astra model.") from None

    allowed = ("message", "reasoning")
    if medium == "video":
        # A metadata call can describe the video but contains no frame evidence.
        # The same applies to timing and context-management items. Only full,
        # paired read receipts below can establish coverage.
        allowed += (
            "video_metadata_call",
            "video_metadata_call_output",
            "video_read_call",
            "video_read_call_output",
            "current_time_reminder",
            "reasoning_deadline",
            "configuration_update",
            "compaction",
        )
    output = response.get("output")
    if not isinstance(output, list) or any(
        not isinstance(item, dict) or item.get("type") not in allowed for item in output
    ):
        raise AnalysisError(f"The API returned unexpected output for this {medium}.")

    messages = [
        item for item in output if item["type"] == "message" and item.get("phase") != "commentary"
    ]
    invalid = "Astra did not return one complete structured answer."
    if len(messages) != 1:
        raise AnalysisError(invalid)
    message = messages[0]
    parts = message.get("content")
    if (
        message.get("role") != "assistant"
        or message.get("status") != "completed"
        or message.get("phase") not in (None, "final_answer")
        or not isinstance(parts, list)
        or len(parts) != 1
        or not isinstance(parts[0], dict)
    ):
        raise AnalysisError(invalid)
    part = parts[0]
    if part.get("type") == "refusal":
        if medium == "video":
            raise AnalysisError("Astra declined this clip. Use a different permitted recording.")
        raise AnalysisError("Astra declined this photo. Choose a different permitted image.")
    if part.get("type") != "output_text" or not isinstance(part.get("text"), str):
        raise AnalysisError(invalid)
    return model, part["text"]


def _frame_times(output: list[dict], file_id: str, duration_ms: int) -> tuple[list[float], int]:
    """Require a unique completed call/result pair. A request alone proves nothing."""
    reads = [i for i in output if i.get("type") == "video_read_call"]
    results = [i for i in output if i.get("type") == "video_read_call_output"]
    counts = Counter(i["call_id"] for i in reads + results if isinstance(i.get("call_id"), str))
    full_reads = {}
    duration = duration_ms / 1000
    for call in reads:
        key = call.get("call_id")
        options = call.get("frames")
        start = call.get("start_seconds")
        end = call.get("end_seconds")
        if start is None:
            start = 0
        if end is None:
            end = duration
        if (
            isinstance(key, str)
            and key
            and counts[key] == 2
            and call.get("status") == "completed"
            and call.get("execution") in (None, "server")
            and (
                call.get("file_id") == file_id
                or (call.get("file_id") is None and call.get("video_id") is None)
            )
            and (options is None or (isinstance(options, dict) and options.get("crop") is None))
            and type(start) in (float, int)
            and type(end) in (float, int)
            and 0 <= start < end
        ):
            full_reads[key] = (start, min(duration, end))
    times = []
    for item in results:
        payload = item.get("output")
        key = item.get("call_id")
        if (
            not isinstance(key, str)
            or key not in full_reads
            or item.get("status") != "completed"
            or item.get("execution") != "server"
            or not isinstance(payload, dict)
            or not isinstance(payload.get("frames"), list)
        ):
            continue
        start, end = full_reads[key]
        for frame in payload["frames"]:
            seconds = frame.get("timestamp_seconds") if isinstance(frame, dict) else None
            if type(seconds) in (float, int) and start <= seconds < end:
                times.append(seconds * 1000)
    return sorted(times), len(reads)


def verified_analysis(clip: Clip, check: str, response: dict, file_id: str) -> Analysis:
    resolved, answer = verified_answer(response, medium="video")
    try:
        picks = parse_samples(clip, check, answer)
    except AnalysisError:
        raise AnalysisError(
            "Astra returned an invalid timeline. Check the clip and try a shorter segment."
        ) from None
    times, reads = _frame_times(response["output"], file_id, clip.duration_ms)
    seen: list[float | None] = []
    for i, (mid, pick) in enumerate(zip(clip.times_ms(), picks, strict=True)):
        begin = bisect_left(times, pick.start_ms)
        end = bisect_left(times, pick.end_ms)
        nearest = min(times[begin:end], default=None, key=lambda t: abs(t - mid))
        if nearest is None or abs(nearest - mid) > MAX_SKEW_MS:
            # Never allow a read of a different moment (or a face crop alone)
            # to become attributed shelf time, even if the model guessed a zone.
            seen.append(None)
            picks[i] = Observation(
                start_ms=pick.start_ms,
                end_ms=pick.end_ms,
                zone="unknown",
                reason="No confirmed full video frame near this midpoint.",
            )
        else:
            seen.append(round(nearest, 3))
    metadata = {
        "source": "openai",
        "resolved_model": resolved,
        "clip_check": check,
        "video_reads": reads,
        "full_frames": len(times),
        "nearest_frame_ms": seen,
        "verified_frames": None not in seen,
        **usage_estimate(response),
    }
    missing = seen.count(None)
    if missing:
        metadata["coverage_warning"] = (
            f"{missing} of {len(seen)} windows lack a confirmed full frame near the midpoint. "
            "Those windows count as unknown."
        )
    return Analysis(model=MODEL, version=VERSION, observations=picks, metadata=metadata).check(clip)
