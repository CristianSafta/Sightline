"""Read one streamed Responses submission without persisting intermediate data."""

import json
import re
from collections.abc import Callable, Iterator
from time import monotonic

import httpx

from sightline.astra.client import _check_status
from sightline.astra.evidence import usage_estimate
from sightline.contracts import AnalysisError

# The service may include image data. Keep intermediate responses transient.
_MAX_EVENT_SIZE = 4 * 1024 * 1024
_MAX_WIRE_BYTES = 1024 * 1024 * 1024
_MAX_SECONDS = 360
_INTERRUPTED = "OpenAI stopped sending data before a final answer. Check usage before another run."
_BINARY = re.compile(rb'"(?:image_url|audio_url|file_data|encrypted_content)"\s*:\s*$')
_SPECIAL = re.compile(rb'["\\\r\n]')


def _failure(event: dict, reads: int) -> AnalysisError:
    """Classify known error codes locally. Never forward the raw message or IDs."""
    result = event.get("response")
    if not isinstance(result, dict):
        result = {}
    details = result.get("incomplete_details")
    error = result.get("error")
    code = error.get("code") if isinstance(error, dict) else event.get("code")
    if isinstance(details, dict):
        code = details.get("reason")
    kind = event["type"]
    category = {
        "max_output_tokens": "Astra reached the output limit.",
        "max_tool_calls": "Astra reached the video read limit.",
        "content_filter": "Astra declined the video.",
        "server_error": "OpenAI reported a server error.",
        "rate_limit_exceeded": "The OpenAI rate limit was reached.",
        "insufficient_quota": "The OpenAI project quota was reached.",
        "context_length_exceeded": "The video review exceeded the model context.",
        "invalid_request_error": "The video request was rejected.",
    }
    fallback = {
        "response.incomplete": "Astra returned an incomplete answer.",
        "response.failed": "OpenAI could not finish the video request.",
        "error": "OpenAI reported a streaming error.",
    }
    explanation = category.get(code, fallback[kind]) if isinstance(code, str) else fallback[kind]
    cost = usage_estimate(result).get("cost_usd")
    suffix = f"Estimated usage before credits ${cost:.4f}." if cost is not None else "Check API usage."
    return AnalysisError(f"{explanation} Video read results received {reads}. {suffix}")


def _lines(response: httpx.Response, started: float) -> Iterator[bytes]:
    """Omit large media strings while reading, *before* buffering an SSE line.

    A hosted read and the final response can each repeat the inline pictures.
    Track string boundaries across HTTP chunks. Escaped quotes in a caption
    must never make the parser treat that caption as a field to discard.
    """
    line = bytearray()
    quoted = escaped = discard = cr = False
    received = 0
    for block in response.iter_bytes():
        received += len(block)
        if monotonic() - started > _MAX_SECONDS:
            raise AnalysisError("The video review took over six minutes. Check API usage.")
        if received > _MAX_WIRE_BYTES:
            raise AnalysisError("Video read data exceeded the transfer limit. Check API usage.")
        start = 0
        for match in _SPECIAL.finditer(block):
            index = match.start()
            char = block[index]
            if index > start:
                if not discard:
                    line.extend(block[start:index])
                escaped = cr = False
            start = index + 1
            if char in (10, 13):
                if not (cr and char == 10):
                    yield bytes(line)
                    line.clear()
                cr = char == 13
                quoted = discard = escaped = False
                continue
            cr = False
            if char == 34 and not escaped:
                quoted = not quoted
                discard = quoted and bool(_BINARY.search(line[-96:]))
                line.append(char)
            elif not discard:
                line.append(char)
            escaped = char == 92 and not escaped
        if start < len(block):
            if not discard:
                line.extend(block[start:])
            escaped = cr = False
        if len(line) > _MAX_EVENT_SIZE:
            raise AnalysisError("Video metadata exceeded the safety limit. Check API usage.")
    if line:
        yield bytes(line)


def _events(response: httpx.Response, started: float) -> Iterator[dict]:
    """Decode SSE data lines. HTTP chunk boundaries can occur anywhere."""
    fields: list[str] = []
    size = 0
    for raw in _lines(response, started):
        line = raw.decode("utf-8")
        if line.startswith("data:"):
            size += len(line)
            if size > _MAX_EVENT_SIZE:
                raise AnalysisError("The video answer exceeded the local safety limit. Check API usage.")
            fields.append(line[5:].lstrip(" "))
        elif not line and fields:
            value = "\n".join(fields)
            fields.clear()
            size = 0
            if value == "[DONE]":
                return
            event = json.loads(value)
            if not isinstance(event, dict):
                raise ValueError
            yield event


def _final(events: Iterator[dict], progress: Callable[[int, str], None]) -> dict:
    reads = 0
    announced = False
    finished: dict[int, dict] = {}
    duplicate = False
    for event in events:
        kind = event.get("type")
        if kind == "response.completed":
            result = event.get("response")
            if not isinstance(result, dict):
                raise ValueError
            # Some streaming transports carry completed items individually.
            # Only use their full ordered set after the server confirms success.
            if result.get("output") in (None, []) and finished and not duplicate:
                if sorted(finished) == list(range(len(finished))):
                    result["output"] = [finished[i] for i in range(len(finished))]
            # Trust only the complete receipt. Never use partial text as an answer.
            return result
        if kind in ("response.failed", "response.incomplete", "error"):
            raise _failure(event, reads)
        if kind == "response.created":
            progress(26, "Astra received the video request")
        if kind == "response.output_item.done":
            item = event.get("item")
            index = event.get("output_index")
            if isinstance(item, dict) and type(index) is int and 0 <= index < 128:
                duplicate |= index in finished
                finished[index] = item
            if isinstance(item, dict) and item.get("type") == "video_read_call_output" and reads < 8:
                reads += 1
                progress(28 + 6 * reads, f"Astra is checking the video · {reads} of 8 possible reads")
        if kind == "response.output_text.delta" and not announced:
            announced = True
            progress(80, "Astra is writing the observation timeline")
    raise AnalysisError(_INTERRUPTED)


def submit(client: httpx.Client, request: dict, progress: Callable[[int, str], None]) -> dict:
    """Progress and completion travel over one connection. Never resume a broken request."""
    started = monotonic()
    try:
        with client.stream("POST", "responses", json={**request, "stream": True}) as response:
            _check_status(response, "responses")
            if (
                response.headers.get("content-type", "").split(";")[0].strip().lower()
                == "application/json"
            ):
                result = json.loads(b"\n".join(_lines(response, started)))
                if not isinstance(result, dict):
                    raise ValueError
                return result
            return _final(_events(response, started), progress)
    except httpx.TimeoutException:
        raise AnalysisError(
            "The video connection timed out. Check API usage before another run."
        ) from None
    except (httpx.HTTPError, OSError):
        raise AnalysisError(_INTERRUPTED) from None
    except (ValueError, RecursionError):
        raise AnalysisError(
            "No readable video receipt arrived. Check API usage before another run."
        ) from None
