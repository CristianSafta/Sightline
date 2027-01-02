"""Validate native video serialization, evidence and cleanup against an offline OpenAI double."""

import hashlib
import json
import secrets
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from sightline.astra.protocol import MODEL
from sightline.contracts import AnalysisError
from sightline.encounters import native
from sightline.encounters.models import FOLLOWUP_LIMIT, SINGLE_LIMIT, gaze_plan, sample_times
from sightline.encounters.native_protocol import verify
from sightline.jobs import Cancelled
from sightline.media import normalize

REFERENCE = Path(__file__).resolve().parents[1] / "demo" / "customer" / "visit-A-reachB.mp4"
KEY = secrets.token_hex(18)
FILE = "file-opaqueXYZ"


@pytest.fixture
def clip(tmp_path):
    path = tmp_path / "private-name.mp4"
    with REFERENCE.open("rb") as source:
        movie = normalize(source, path)
    return path, sample_times(movie.duration_ms), movie.digest


def event(kind, t, evidence):
    return dict(
        kind=kind, frame=t, evidence=evidence, product="Blue can", detail="The can moves.", x=10, y=31
    )


def response(times, *, read=None, claims=None):
    last = times[-1]
    data = {
        "gaze": {str(i): dict(cue="eyes", x=381, y=31) for i in range(1, len(times) + 1)},
        "review": dict(
            visibility="clear",
            moving_camera=False,
            events=claims
            if claims is not None
            else [event("lift", times[4], [0, times[4]]), event("held", last, [last])],
        ),
    }
    receipt = dict(call_id="abc", status="completed", execution="server")
    return dict(
        model=MODEL,
        status="completed",
        usage=dict(input_tokens=2000, output_tokens=500),
        output=[
            dict(type="video_read_call", file_id=FILE, frames={"fps": 4}, **receipt),
            dict(
                type="video_read_call_output",
                output=dict(
                    frames=[
                        dict(timestamp_seconds=t / 1000, image_url="private-video-data")
                        for t in (times if read is None else read)
                    ]
                ),
                **receipt,
            ),
            dict(
                type="message",
                status="completed",
                role="assistant",
                content=[dict(type="output_text", text=json.dumps(data))],
            ),
        ],
    )


@pytest.fixture(autouse=True)
def hosted(monkeypatch):
    calls = []
    options = dict(upload={"id": FILE}, answer=None, delete={"id": FILE, "deleted": True})

    def transport(self, request):
        request.read()
        calls.append(request)
        if request.method == "DELETE":
            result = options["delete"]
        elif request.url.path == "/v1/files":
            result = options["upload"]
        else:
            assert request.url.path == "/v1/responses"
            result = options["answer"]
            if isinstance(result, list):
                result = result.pop(0)
        if isinstance(result, Exception):
            raise result
        if isinstance(result, httpx.Response):
            return result
        return httpx.Response(200, json=result)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", transport)
    return options, calls


def run(clip, progress=None, get_key=None):
    path, times, digest = clip
    return native.analyze(path, times, progress or Mock(), get_key or (lambda: KEY), digest)


def test_single_video_request_no_pictures_and_verified_cleanup(clip, hosted):
    options, calls = hosted
    path, times, _ = clip
    options["answer"] = response(times)
    reading = run(clip)
    assert [(c.method, c.url.path) for c in calls] == [
        ("POST", "/v1/files"),
        ("POST", "/v1/responses"),
        ("DELETE", "/v1/files/" + FILE),
    ]
    upload = calls[0].content
    assert b"private-name" not in upload and b"clip.mp4" in upload and path.read_bytes() in upload
    assert b"expires_after[seconds]" in upload and b"3600" in upload and b"user_data" in upload
    body = json.loads(calls[1].content)
    assert body["store"] is False and body["max_tool_calls"] == 8 and body["model"] == MODEL
    assert body["tools"] == [dict(type="video_read", execution="server")]
    ref, question = body["input"][0]["content"]
    assert ref == dict(type="input_video_reference", file_id=FILE, execution="server")
    assert question["type"] == "input_text" and str(times[-1]) in question["text"]
    assert "cue inferred" in question["text"]
    assert "inferred" in body["text"]["format"]["schema"]["$defs"]["look"]["properties"]["cue"]["enum"]
    assert body["text"]["format"]["strict"] is True
    assert reading.requests == 1 and reading.frames == 12 and reading.video.remote_deleted
    assert reading.video.full_ms == reading.video.gaze_ms == times
    assert reading.cost_usd == 0.036 and not reading.warnings
    assert [e.kind for e in reading.events] == ["lift", "held"]
    assert not any(v in reading.model_dump_json() for v in [KEY, FILE, "private-video-data"])


@pytest.mark.parametrize("complete", [True, False])
def test_every_frame_requests_full_movie_but_only_credits_confirmed_views(clip, hosted, complete):
    path, times, digest = clip
    options, calls = hosted
    clock = sample_times(7000, every_frame=True)
    options["answer"] = response(clock, read=clock if complete else times, claims=[])
    result = native.analyze(path, times, Mock(), lambda: KEY, digest, every_frame=True)
    request = json.loads(calls[1].content)
    question = request["input"][0]["content"][1]["text"]
    assert "using 12 fps" in question and "Read all 84 frames" in question
    assert "cue inferred" in question
    assert len(calls) == 3 and result.requests == 1 and result.video.remote_deleted
    assert len(request["text"]["format"]["schema"]["properties"]["gaze"]["required"]) == 84
    assert len(result.gaze) == 84 and result.video.density == "every"
    assert [t for t in result.video.gaze_ms if t is not None] == (clock if complete else times)
    assert sum(s.state == "target" for s in result.gaze) == (84 if complete else 12)
    assert result.frames == (84 if complete else 12)
    if complete:
        assert not result.warnings
    else:
        assert "Only 12 of 84 full frames" in result.warnings[0]


def test_inference_is_labeled_and_requires_confirmed_video_evidence():
    times = sample_times(12000)
    data = response(times, read=times[:-1])
    payload = data["output"][-1]["content"][0]
    answer = json.loads(payload["text"])
    for i in ("1", "12"):
        answer["gaze"][i]["cue"] = "inferred"
    payload["text"] = json.dumps(answer)
    result = verify(data, FILE, 12000, deleted=True, key=KEY)
    assert result.version == "encounter-video-v3"
    assert result.gaze[0].basis == "inferred" and result.gaze[0].x == 0.381
    assert result.gaze[1].basis == "eyes"
    assert result.gaze[-1].basis is None and result.gaze[-1].state == "unclear"
    assert result == type(result).model_validate_json(result.model_dump_json())
    strict = verify(data, FILE, 12000, deleted=True, key=KEY, eyes_only=True)
    assert strict.gaze == [] and strict.events


def test_missing_gaze_cannot_fill_and_final_frame_must_be_seen():
    times = sample_times(12000)
    data = response(times, read=times[:-1])
    result = verify(data, FILE, 12000, deleted=True, key=KEY)
    assert result.gaze[-1].state == "unclear" and result.video.gaze_ms[-1] is None
    assert [e.kind for e in result.events] == ["lift"]
    assert len(result.warnings) >= 2


def test_rounding_never_invents_evidence_or_duplicate_actions():
    times = sample_times(12000)
    data = response(
        times,
        read=[0, 1083.333, 1083, 2167, 6500, 11916.6],
        claims=[
            event("attempt", 1080, [0, 1080, 2167]),
            event("held", 11916, [11916]),
            event("return", 4000, [0, 4000]),
            event("lift", 100, [0, 100]),
            event("reach", 1083, [0, 1083]),
            event("touch", 1084, [1083]),
        ],
    )
    result = verify(data, FILE, 12000, deleted=True, key=KEY)
    assert result.video.full_ms == [0, 1083, 2167, 6500, 11917]
    assert [(e.kind, e.ms) for e in result.events] == [("attempt", 1083), ("held", 11917)]
    assert any("unsupported" in w for w in result.warnings)


def test_no_double_credit_on_short_clips():
    times = sample_times(1000)
    data = response(times, read=times[::2], claims=[])
    r = verify(data, FILE, 1000, deleted=True, key=KEY)
    assert [s.state for s in r.gaze] == ["target", "unclear"] * 6
    assert r.events == [] and r.video.gaze_ms.count(None) == 6


@pytest.mark.parametrize(
    "fault", ["wrong_file", "lost", "mismatched", "failed", "crop", "missing", "duplicate", "diagnostic"]
)
def test_tool_receipts_required(fault):
    times = sample_times(4000)
    data = response(times)
    read, result, _ = data["output"]
    if fault == "wrong_file":
        read["file_id"] = "file-other"
    elif fault == "lost":
        data["output"].pop(1)
    elif fault == "mismatched":
        result["call_id"] = "wrong"
    elif fault == "failed":
        read["status"] = "incomplete"
    elif fault == "crop":
        read["frames"]["crop"] = [0, 0, 320, 180]
    elif fault == "missing":
        result["output"] = {}
    elif fault == "duplicate":
        data["output"].insert(0, read)
    else:
        result["output"] = "diagnostic string"
    with pytest.raises(AnalysisError, match="full video frames"):
        verify(data, FILE, 4000, deleted=True, key=KEY)


@pytest.mark.parametrize(
    "when",
    [
        "changed",
        "interrupted",
        "consent",
        "quota",
        "timeout",
        "injection",
        "unknown",
        "format",
        "connection",
    ],
)
def test_never_retry_or_disclose_on_failure(clip, hosted, when):
    options, calls = hosted
    path, times, _ = clip
    options["answer"] = response(times)
    get_key = Mock(return_value=KEY)
    if when == "changed":
        path.write_bytes(path.read_bytes() + b"unexpected")
    elif when == "interrupted":
        get_key.side_effect = [KEY, Cancelled()]
    elif when == "consent":
        get_key.side_effect = [KEY, KEY + "extra"]
    elif when == "quota":
        options["answer"] = httpx.Response(429, text=KEY)
    elif when == "timeout":
        options["answer"] = httpx.TimeoutException(KEY)
    elif when == "injection":
        options["answer"]["output"][-1]["content"][0]["text"] = KEY
    elif when == "unknown":
        options["upload"] = {"id": "../../private"}
    elif when == "connection":
        options["answer"] = RuntimeError(KEY)
    else:
        options["answer"]["output"].pop()
    with pytest.raises((AnalysisError, Cancelled)) as exc:
        run(clip, get_key=get_key)
    assert KEY not in str(exc.value) and "private" not in str(exc.value)
    if when == "changed":
        assert calls == [] and not get_key.called
    elif when == "unknown":
        assert len(calls) == 1 and "expiry" in str(exc.value)
    elif when in {"interrupted", "consent"}:
        assert [c.method for c in calls] == ["POST", "DELETE"]
    else:
        assert [c.method for c in calls] == ["POST", "POST", "DELETE"]


def test_snapshot_rejects_wrong_frame_count_even_if_hash_matches(clip, hosted):
    path, _, _ = clip
    with pytest.raises(AnalysisError):
        run((path, sample_times(1000), hashlib.sha256(path.read_bytes()).hexdigest()))
    assert not hosted[1]


@pytest.mark.parametrize("stop", [False, True])
def test_failed_cleanup_signalled_even_after_cancellation(clip, hosted, stop):
    options, calls = hosted
    options["answer"] = response(clip[1])
    options["delete"] = {"id": "file-other", "deleted": True}

    def progress(t, stage):
        if stop and t == 95:
            raise Cancelled

    if stop:
        with pytest.raises(AnalysisError, match="expiry"):
            run(clip, progress)
    else:
        r = run(clip, progress)
        assert not r.video.remote_deleted
        assert any("expiry" in w for w in r.warnings)
    assert [c.method for c in calls] == ["POST", "POST", "DELETE", "DELETE"]


def stream_of(events, tail=b""):
    value = b": keep-alive\r\n\r\n"
    for event in events:
        data = json.dumps(event, separators=(",", ":")).encode("utf-8")
        value += b"event: ignored\r\ndata: " + data + b"\r\n\r\n"
    value += tail

    class Split(httpx.SyncByteStream):
        def __iter__(self):
            for i in range(0, len(value), 19):
                yield value[i : i + 19]

    return httpx.Response(
        200, stream=Split(), headers={"content-type": "text/event-stream; charset=utf-8"}
    )


def test_stream_replays_verified_result_only(clip, hosted):
    options, calls = hosted
    options["answer"] = stream_of(
        [
            {"type": "response.created"},
            {"type": "response.output_item.done", "item": {"type": "video_read_call_output"}},
            {"type": "response.output_text.delta", "delta": KEY},
            {"type": "response.completed", "response": response(clip[1])},
        ]
    )
    progress = Mock()
    r = run(clip, progress)
    assert r.events[0].kind == "lift" and r.video.remote_deleted
    assert KEY not in r.model_dump_json() and KEY not in str(progress.call_args_list)
    assert [c.args[0] for c in progress.call_args_list] == [3, 9, 22, 26, 34, 80, 88, 95, 100]
    assert json.loads(calls[1].content)["stream"] is True
    assert [c.method for c in calls] == ["POST", "POST", "DELETE"]


@pytest.mark.parametrize(
    "last",
    [
        "response.incomplete",
        "response.failed",
        "error",
        "response.output_text.done",
        "response.completed",
    ],
)
def test_stream_never_trusts_a_partial_answer_or_provider_message(clip, hosted, last):
    options, calls = hosted
    options["answer"] = stream_of([dict(type=last, text=KEY, response=KEY)], b"data: [DONE]\n\n")
    with pytest.raises(AnalysisError) as e:
        run(clip)
    assert KEY not in str(e.value)
    assert [c.method for c in calls] == ["POST", "POST", "DELETE"]


def test_read_before_final_frame_cannot_establish_hold():
    clock = sample_times(12000)
    data = response(clock, read=[11880], claims=[event("held", 11917, [11917])])
    data["output"][0].update(start_seconds=11.870, end_seconds=11.890)
    result = verify(data, FILE, 12000, deleted=True, key=KEY)
    assert result.video.full_ms == [11833] and result.events is None


def test_empty_answer_with_one_frame_is_unassessed():
    result = verify(
        response(sample_times(12000), read=[0], claims=[]), FILE, 12000, deleted=True, key=KEY
    )
    assert result.events is None
    assert result.video.gaze_ms.count(None) == 11


def test_unmatched_gaze_clock_preserves_verified_actions_only():
    clock = sample_times(12000)
    data = response(clock, read=[500], claims=[event("touch", 500, [500])])
    result = verify(data, FILE, 12000, deleted=True, key=KEY)
    assert result.gaze == [] and result.video.gaze_ms == [None] * 12
    assert [e.kind for e in result.events] == ["touch"]
    with pytest.raises(AnalysisError, match="Neither part"):
        verify(response(clock, read=[500], claims=[]), FILE, 12000, deleted=True, key=KEY)


@pytest.mark.parametrize(
    ("ms", "supported"), [(11834, False), (11915, False), (11916, True), (11917, True), (11999, True)]
)
def test_last_frame_read_does_not_promote_an_earlier_claim(ms, supported):
    data = response(sample_times(12000), claims=[event("held", ms, [ms])])
    result = verify(data, FILE, 12000, deleted=True, key=KEY)
    assert bool(result.events) is supported


@pytest.mark.parametrize("kind", ["touch", "lift", "reach"])
def test_attempt_uses_whole_gesture_for_conflicts(kind):
    clock = sample_times(12000)
    attempt = event("attempt", 2167, [0, 2167, 4333])
    inner = event(kind, 3250, [2167, 3250])
    next_lift = event("lift", 5417, [4333, 5417])
    other = dict(event("touch", 1083, [1083]), product="Red can")
    for pair in ([attempt, inner], [inner, attempt]):
        data = response(clock, claims=[*pair, next_lift, other])
        result = verify(data, FILE, 12000, deleted=True, key=KEY)
        expected = ["touch", "attempt", "lift"] if kind == "reach" else ["touch", "lift"]
        assert [e.kind for e in result.events] == expected
        assert any("unsupported" in w for w in result.warnings)


def test_large_hosted_read_keeps_only_small_receipt(monkeypatch):
    from time import monotonic

    from sightline.encounters import stream

    # Mirror one read result with a large inline media payload. Exercise
    # cuts inside UTF-8, escaped quotes, field names, media and CRLF pairs.
    caption = 'A quote " and slash \\ with text "image_url":"keep" · café'

    class Large(httpx.SyncByteStream):
        def __iter__(self):
            for b in (
                b'data: {"type":"response.completed","response":{"image_url" : "data:image/jpeg;base64,'
            ):
                yield bytes([b])
            for _ in range(600):
                yield b"A" * 65536
            end = (
                b'","time":3.25,"text":'
                + json.dumps(caption, ensure_ascii=False).encode()
                + b"}}\r\n\r\n"
            )
            for b in end:
                yield bytes([b])

    monkeypatch.setattr(stream, "_MAX_EVENT_SIZE", 512)
    with closing(httpx.Response(200, stream=Large())) as response:
        data = list(stream._events(response, monotonic()))
    assert data == [
        {"type": "response.completed", "response": {"image_url": "", "time": 3.25, "text": caption}}
    ]


@pytest.mark.parametrize("stride", [1, 2, 7, 15, 115, 65536])
def test_receipt_clock_preserved_across_transport_chunking(stride):
    from time import monotonic

    from sightline.encounters import stream

    data = {"type": "response.completed", "response": response(sample_times(12000))}
    encoded = b"event: response.completed\ndata: " + json.dumps(data).encode() + b"\r\n\r\n"

    class Split(httpx.SyncByteStream):
        def __iter__(self):
            for i in range(0, len(encoded), stride):
                yield encoded[i : i + stride]

    with closing(httpx.Response(200, stream=Split())) as source:
        reply = stream._final(stream._events(source, monotonic()), Mock())
    assert "private-video-data" not in json.dumps(reply)
    assert verify(reply, FILE, 12000, deleted=True, key=KEY).video.full_ms == sample_times(12000)


@pytest.mark.parametrize("start_end", [(0, 12), (None, None)])
def test_video_metadata_and_clock_items_can_coexist_with_real_receipts(start_end):
    times = sample_times(12000)
    data = response(times)
    data["output"][0].update(start_seconds=start_end[0], end_seconds=start_end[1])
    data["output"][:0] = [
        dict(type="video_metadata_call", call_id="m1", file_id=FILE, execution="server"),
        dict(
            type="video_metadata_call_output",
            call_id="m1",
            execution="server",
            output={"duration_seconds": 12},
        ),
        dict(type="current_time_reminder"),
    ]
    v = verify(data, FILE, 12000, deleted=True, key=KEY)
    assert v.video.reads == 1 and v.video.full_ms == times
    del data["output"][3:5]
    with pytest.raises(AnalysisError):
        verify(data, FILE, 12000, deleted=True, key=KEY)


@pytest.mark.parametrize("gap", [True, False])
def test_streamed_items_require_success_and_complete_order(gap):
    from sightline.encounters.stream import _final

    times = sample_times(4000)
    data = response(times)
    events = [
        dict(type="response.output_item.done", output_index=i + int(gap), item=obj)
        for i, obj in enumerate(data.pop("output"))
    ]
    events.append(dict(type="response.completed", response=data))
    result = _final(iter(events), Mock())
    if gap:
        with pytest.raises(AnalysisError):
            verify(result, FILE, 4000, deleted=True, key=KEY)
    else:
        assert verify(result, FILE, 4000, deleted=True, key=KEY).video.full_ms == times


def test_sanitized_stream_failure_includes_rate_and_cost_without_provider_text():
    from sightline.encounters.stream import _failure

    result = dict(
        error={"code": "rate_limit_exceeded", "message": KEY},
        usage={"input_tokens": 1000, "output_tokens": 100},
    )
    err = str(_failure({"type": "response.failed", "response": result}, 2))
    assert KEY not in err and "rate limit" in err and "$0.0120" in err
    err = str(_failure({"type": "error", "code": KEY, "message": KEY}, 0))
    assert KEY not in err and "streaming error" in err


@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        (1000, (12, 12, 12, 12)),
        (10000, (12, 20, 40, 120)),
        (19167, (20, 39, 77, 230)),
        (20000, (20, 40, 80, 240)),
        (45000, (45, 90, 180, 540)),
    ],
)
def test_adaptive_counts_and_endpoints(duration, expected):
    playback = sample_times(duration, every_frame=True)
    for mode, count in zip(("standard", "detailed", "high", "every"), expected, strict=True):
        plan = gaze_plan(duration, mode)
        times = [t for part in plan for t in part]
        assert len(times) == count
        assert times == sorted(set(times)) and set(times) <= set(playback)
        assert times[0] == 0 and times[-1] == playback[-1]
        assert len(plan) == (2 if count > SINGLE_LIMIT else 1)
        assert len(plan[0]) <= SINGLE_LIMIT and len(plan[-1]) <= FOLLOWUP_LIMIT


@pytest.mark.parametrize("mode", ["standard", "detailed", "high"])
def test_variable_schema_and_result_use_same_schedule(clip, hosted, mode):
    path, times, digest = clip
    options, calls = hosted
    clock = gaze_plan(7000, mode)[0]
    options["answer"] = response(clock)
    reading = native.analyze(path, times, Mock(), lambda: KEY, digest, density=mode)
    request = json.loads(calls[1].content)
    prompt = request["input"][0]["content"][1]["text"]
    assert all(f"{i}={t}" in prompt for i, t in enumerate(clock, 1))
    assert len(request["text"]["format"]["schema"]["properties"]["gaze"]["required"]) == len(clock)
    assert reading.video.density == mode and reading.video.gaze_ms == clock
    assert [s.ms for s in reading.gaze] == clock and reading.requests == 1


@pytest.fixture
def long_clip(monkeypatch):
    monkeypatch.setattr(native, "_snapshot", lambda *_: BytesIO(b"movie"))

    def run_long(ms, *, key=lambda: KEY, progress=None):
        return native.analyze(
            Path("clip.mp4"), sample_times(ms), progress or Mock(), key, "ignored", every_frame=True
        )

    return run_long


def gaze_only(times, *, read=None):
    answer = response(times, read=read)
    payload = answer["output"][-1]["content"][0]
    payload["text"] = json.dumps({"gaze": json.loads(payload["text"])["gaze"]})
    return answer


@pytest.mark.parametrize("duration", [18083, 19167, 45000])
def test_two_responses_one_upload_no_borrowed_frames(long_clip, hosted, duration):
    options, calls = hosted
    first, second = gaze_plan(duration, "every")
    # The whole-movie action review saw the first frame of the second range.
    # Its receipt cannot support gaze returned by the other request.
    options["answer"] = [
        response(
            first, read=first + [second[0], second[-1]], claims=[event("held", second[-1], [second[-1]])]
        ),
        gaze_only(second, read=second[1:]),
    ]
    progress = Mock()
    result = long_clip(duration, progress=progress)
    assert [c.method for c in calls] == ["POST", "POST", "POST", "DELETE"]
    assert result.requests == 2 and result.cost_usd == 0.072 and result.video.reads == 2
    assert result.video.verified_requests == 2
    assert result.video.full_ms == first + second
    assert result.video.gaze_ms == first + [None] + second[1:]
    assert result.gaze[len(first)].state == "unclear"
    assert [s.ms for s in result.gaze] == first + second
    assert [e.kind for e in result.events] == ["held"]
    for i, clock in enumerate((first, second)):
        req = json.loads(calls[i + 1].content)
        ref, question = req["input"][0]["content"]
        assert ref["file_id"] == FILE and f"1={clock[0]}" in question["text"]
        fields = req["text"]["format"]["schema"]["properties"]
        assert ("review" in fields) == (i == 0)
        assert len(fields["gaze"]["required"]) == len(clock)
    percents = [c.args[0] for c in progress.call_args_list]
    assert sorted(percents) == percents and percents[-1] == 100


def test_no_second_request_after_invalid_first_or_changed_approval(long_clip, hosted):
    options, calls = hosted
    first, _ = gaze_plan(45000, "every")
    options["answer"] = response(first)
    with pytest.raises(AnalysisError, match="connection changed"):
        long_clip(45000, key=Mock(side_effect=[KEY, KEY, KEY + "changed"]))
    assert [c.method for c in calls] == ["POST", "POST", "DELETE"]
    calls.clear()
    options["answer"] = response(first, read=[])
    with pytest.raises(AnalysisError):
        long_clip(45000)
    assert [c.method for c in calls] == ["POST", "POST", "DELETE"]


def test_failed_followup_keeps_verified_part_no_retries(long_clip, hosted):
    options, calls = hosted
    first, second = gaze_plan(45000, "every")
    options["answer"] = [response(first), httpx.TimeoutException(KEY)]
    result = long_clip(45000)
    assert [c.method for c in calls] == ["POST", "POST", "POST", "DELETE"]
    assert result.cost_usd is None and result.video.remote_deleted and result.events
    assert result.requests == 2 and result.video.verified_requests == 1
    assert result.video.gaze_ms == first + [None] * len(second)
    assert all(s.state == "unclear" for s in result.gaze[len(first) :])
    assert KEY not in result.model_dump_json()
    assert any("second Astra request" in warning for warning in result.warnings)
