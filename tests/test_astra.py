"""Exercise the real encoder and HTTP serialization without any API calls."""

import base64
import json
from dataclasses import replace

import av
import httpx
import numpy as np
import pytest

from sightline import astra
from sightline.astra.evidence import usage_estimate, verified_analysis
from sightline.astra.protocol import MODEL, answer_schema, clip_check
from sightline.contracts import AnalysisError, Clip, Layout
from sightline.geometry import guide_image


@pytest.fixture
def clip(tmp_path):
    # 14 frames at 12 fps. Two full intervals and a shorter one.
    path = tmp_path / "private-source-name.mp4"
    with av.open(path, "w") as video:
        stream = video.add_stream("libx264", rate=12)
        stream.codec_context.width, stream.codec_context.height = 320, 180
        for i in range(14):
            frame = av.VideoFrame.from_ndarray(np.full((180, 320, 3), i, np.uint8), format="rgb24")
            video.mux(stream.encode(frame))
        video.mux(stream.encode())
    layout = Layout(
        head=(0.05, 0.2, 0.25, 0.6),
        corners=((0.35, 0.2), (0.88, 0.3), (0.89, 0.9), (0.34, 0.94)),
        names={"A1": "private-product-name"},
    )
    return Clip(path=path, duration_ms=1167, layout=layout)


def _answer(clip):
    return {"check": clip_check(clip), "samples": {"250": "A1.head", "750": "off", "1083": "B3.eyes"}}


@pytest.fixture
def response(clip):
    call = {"status": "completed", "execution": "server", "call_id": "call_1"}
    return {
        "model": MODEL,
        "status": "completed",
        "output": [
            {
                **call,
                "type": "video_read_call",
                "file_id": "file-test",
                "frames": {"fps": 4},
                "start_seconds": 0,
                "end_seconds": 1.167,
            },
            {
                **call,
                "type": "video_read_call_output",
                "output": {
                    "frames": [
                        {"timestamp_seconds": t, "image_url": "must-never-be-persisted"}
                        for t in (0, 0.25, 0.75, 1)
                    ]
                },
            },
            {
                "type": "message",
                "status": "completed",
                "role": "assistant",
                "phase": "final_answer",
                "content": [{"type": "output_text", "text": json.dumps(_answer(clip))}],
            },
        ],
        "usage": {"input_tokens": 2000, "output_tokens": 200},
    }


@pytest.fixture(autouse=True)
def network(monkeypatch):
    # Block even an accidental use of a key on a developer machine.
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    real = httpx.Client
    pending, requests = [], []

    def handle(request):
        requests.append(request)
        assert request.url.host == "api.openai.com"
        assert request.url.scheme == "https"
        assert request.headers["authorization"] == "Bearer offline-test-key"
        assert pending, "No request was expected"
        reply = pending.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    def mock_client(**kwargs):
        assert kwargs["follow_redirects"] is False
        assert kwargs["trust_env"] is False
        return real(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(httpx, "Client", mock_client)
    yield pending, requests
    assert not pending


@pytest.fixture
def hosted(network, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-key")
    pending, requests = network
    pending.append(httpx.Response(200, json={"id": "file-test"}))
    return pending, requests


def _deleted():
    return httpx.Response(200, json={"id": "file-test", "deleted": True})


def test_import_is_local_and_bound_to_video_layout_and_time(clip, network):
    assert not astra.available()
    with pytest.raises(AnalysisError, match="OPENAI_API_KEY"):
        astra.analyze(clip, lambda _: None)
    prompt = astra.manual_prompt(clip)
    assert clip_check(clip) in prompt and '"1083"' in prompt and "private-" not in prompt
    text = json.dumps(_answer(clip))
    result = astra.parse_manual(clip, "```json\n" + text + "\n```")
    assert result.model == "Manual import"
    assert not result.metadata["verified_frames"] and "cost_usd" not in result.metadata
    assert [o.zone for o in result.observations] == ["A1", "off", "B3"]
    assert all(o.score is None and o.point is None for o in result.observations)
    assert result.observations[-1].end_ms == 1167
    renamed = replace(clip, layout=clip.layout.model_copy(update={"names": {}}))
    assert astra.parse_manual(renamed, text) == result
    for other in [
        replace(clip, duration_ms=1120),
        replace(clip, layout=Layout(**{**clip.layout.model_dump(), "rows": 3})),
    ]:
        with pytest.raises(AnalysisError, match="does not match"):
            astra.parse_manual(other, text)
    clip.path.write_bytes(b"different")
    with pytest.raises(AnalysisError, match="does not match"):
        astra.parse_manual(clip, text)
    assert not network[1]


@pytest.mark.parametrize(
    "invalid",
    [
        "[]",
        "{",
        "x" * 20000,
        '{"check":1,"check":2}',
        '{"check":"x","samples":{},"extra":0}',
        '{"check":"CHECK","samples":{"250":"off","250":"A1.head","750":"off","1083":"off"}}',
        '{"check":"CHECK","samples":{"250":"off","750":"off"}}',
        '{"check":"CHECK","samples":{"250":"off","750":"off","1083":"A4.head"}}',
        '{"check":"CHECK","samples":{"250":"off","750":"off","1083":"<script>"}}',
        '{"check":"CHECK","samples":{"250":"off","750":"off","1083":[]}}',
    ],
)
def test_import_rejects_invalid_data_without_echo(clip, invalid):
    with pytest.raises(AnalysisError) as exc:
        astra.parse_manual(clip, invalid.replace("CHECK", clip_check(clip)))
    assert "script" not in str(exc.value)


def test_largest_schema_has_one_enum_and_exact_required_keys(clip):
    clip = replace(clip, duration_ms=45000, layout=clip.layout.model_copy(update={"rows": 4, "cols": 4}))
    schema = answer_schema(clip, clip_check(clip))
    samples = schema["properties"]["samples"]
    assert not schema["additionalProperties"] and not samples["additionalProperties"]
    assert samples["required"] == [str(t) for t in range(250, 45000, 500)]
    assert all(v == {"$ref": "#/$defs/pick"} for v in samples["properties"].values())
    assert len(schema["$defs"]["pick"]["enum"]) == 37


def test_live_path_serializes_documented_video_contract_and_deletes(clip, hosted, response):
    pending, requests = hosted
    pending.extend([httpx.Response(200, json=response), _deleted()])
    progress = []
    result = astra.analyze(clip, progress.append)
    assert astra.available()
    assert progress == sorted(progress) and progress[-1] == 100
    assert [(r.method, r.url.path) for r in requests] == [
        ("POST", "/v1/files"),
        ("POST", "/v1/responses"),
        ("DELETE", "/v1/files/file-test"),
    ]
    upload = requests[0].content
    assert b'filename="clip.mp4"' in upload and clip.path.read_bytes() in upload
    assert b'name="purpose"\r\n\r\nuser_data' in upload
    assert b'name="expires_after[anchor]"\r\n\r\ncreated_at' in upload
    assert b'name="expires_after[seconds]"\r\n\r\n3600' in upload
    assert all(b"private-" not in req.content for req in requests)
    body = json.loads(requests[1].content)
    assert body["model"] == MODEL and body["store"] is False
    assert body["prompt_cache_options"]["mode"] == "explicit"
    assert body["tools"] == [{"type": "video_read", "execution": "server"}]
    assert body["text"]["format"]["strict"] is True
    video, image, task = body["input"][0]["content"]
    assert video == {"type": "input_video_reference", "execution": "server", "file_id": "file-test"}
    assert base64.b64decode(image["image_url"].split(",")[1]) == guide_image(clip)
    assert task["text"] in astra.manual_prompt(clip)
    assert result.model == MODEL
    assert [o.zone for o in result.observations] == ["A1", "off", "B3"]
    assert result.metadata["remote_deleted"]
    assert result.metadata["cost_usd"] == 0.024
    assert result.metadata["nearest_frame_ms"] == [250, 750, 1000]
    for text in ["must-never-be-persisted", "private-", "offline-test-key", "file-test"]:
        assert text not in result.model_dump_json()


def test_dated_model_and_unphased_answer_keep_video_receipts(clip, hosted, response):
    pending, requests = hosted
    response["model"] = MODEL + "-2024-02-29"
    response["error"] = None
    message = response["output"][-1]
    del message["phase"]
    response["output"][:0] = [
        {"type": "reasoning", "summary": []},
        message | {"phase": "commentary", "content": [{"type": "output_text", "text": "private-note"}]},
    ]
    pending.extend([httpx.Response(200, json=response), _deleted()])
    result = astra.analyze(clip, lambda _: None)
    assert result.metadata["resolved_model"] == response["model"]
    assert result.metadata["nearest_frame_ms"] == [250, 750, 1000]
    assert [obs.zone for obs in result.observations] == ["A1", "off", "B3"]
    assert "private-note" not in result.model_dump_json()
    assert [r.method for r in requests] == ["POST", "POST", "DELETE"]


@pytest.mark.parametrize(
    "kind",
    [
        "no_output",
        "no_request",
        "wrong_call",
        "wrong_video",
        "diagnostic",
        "audio_only",
        "crop",
        "duplicate",
        "incomplete",
        "invalid_times",
        "outside_call",
    ],
)
def test_only_matched_full_frames_are_evidence(clip, response, kind):
    call, receipt, answer = response["output"]
    match kind:
        case "no_output":
            response["output"] = [call, answer]
        case "no_request":
            response["output"] = [receipt, answer]
        case "wrong_call":
            receipt["call_id"] = "call_2"
        case "wrong_video":
            call["file_id"] = "file-elsewhere"
        case "diagnostic":
            receipt["output"] = "unable to read"
        case "audio_only":
            receipt["output"] = {"audio": {"start_seconds": 0}}
        case "crop":
            call["frames"]["crop"] = {"x": 5, "y": 10, "width": 10, "height": 30}
        case "duplicate":
            response["output"].insert(1, receipt)
        case "incomplete":
            receipt["status"] = "incomplete"
        case "invalid_times":
            receipt["output"]["frames"] = [
                {"timestamp_seconds": v} for v in (-1, 1.167, True, None, "0.25", float("nan"))
            ]
        case "outside_call":
            call["start_seconds"] = 1.1
    result = verified_analysis(clip, clip_check(clip), response, "file-test")
    assert [o.zone for o in result.observations] == ["unknown"] * 3
    assert result.metadata["nearest_frame_ms"] == [None] * 3
    assert "coverage_warning" in result.metadata


def test_partial_receipts_conserve_time_and_never_round_into_adjacent_window(clip, response):
    response["output"][1]["output"]["frames"] = [
        {"timestamp_seconds": t} for t in (0.125, 0.876, 0.999999)
    ]
    result = verified_analysis(clip, clip_check(clip), response, "file-test")
    assert [o.zone for o in result.observations] == ["A1", "unknown", "unknown"]
    assert result.metadata["nearest_frame_ms"] == [125, None, None]


@pytest.mark.parametrize(
    "failure",
    [
        401,
        403,
        429,
        500,
        307,
        "timeout",
        "refusal",
        "incomplete",
        "bad_json",
        "wrong_model",
        "wrong_check",
        "no_answer",
        "invalid_output",
        "invalid_date",
        "wrong_phase",
        "incomplete_message",
        "extra_message",
        "extra_part",
        "unexpected_tool",
        "empty_error",
    ],
)
def test_failed_requests_are_never_replayed_and_always_cleaned(clip, hosted, response, failure):
    pending, requests = hosted
    secret = "private-secret"
    if isinstance(failure, int):
        reply = httpx.Response(failure, text=secret, headers={"location": "https://other.invalid"})
    elif failure == "timeout":
        reply = httpx.ReadTimeout(secret)
    elif failure == "bad_json":
        reply = httpx.Response(200, text=secret)
    else:
        message = response["output"][-1]
        if failure == "refusal":
            message["content"] = [{"type": "refusal", "refusal": secret}]
        elif failure == "incomplete":
            response["status"] = "incomplete"
        elif failure == "wrong_model":
            response["model"] = "other"
        elif failure == "wrong_check":
            message["content"][0]["text"] = json.dumps(_answer(clip) | {"check": secret})
        elif failure == "no_answer":
            response["output"].pop()
        elif failure == "invalid_output":
            response["output"] = secret
        elif failure == "invalid_date":
            response["model"] = MODEL + "-2026-02-29"
        elif failure == "wrong_phase":
            message["phase"] = secret
        elif failure == "incomplete_message":
            message["status"] = "incomplete"
        elif failure == "extra_message":
            response["output"].append(message | {"status": "incomplete"})
        elif failure == "extra_part":
            message["content"].append({"type": "input_text", "text": secret})
        elif failure == "unexpected_tool":
            response["output"].insert(0, {"type": "function_call", "name": secret})
        elif failure == "empty_error":
            response["error"] = {}
        reply = httpx.Response(200, json=response)
    pending.extend([reply, _deleted()])
    with pytest.raises(AnalysisError) as exc:
        astra.analyze(clip, lambda _: None)
    assert secret not in str(exc.value)
    assert [r.method for r in requests] == ["POST", "POST", "DELETE"]


@pytest.mark.parametrize("cancel", [20, 90])
def test_cancellation_cleans_remote_file(clip, response, hosted, cancel):
    pending, requests = hosted
    if cancel == 90:
        pending.append(httpx.Response(200, json=response))
    pending.append(_deleted())

    def progress(n):
        if n == cancel:
            raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        astra.analyze(clip, progress)
    assert requests[-1].method == "DELETE"


@pytest.mark.parametrize("cancel", [20, 90, 100])
def test_cancellation_retains_delete_warning(clip, response, hosted, cancel):
    pending, requests = hosted
    if cancel >= 90:
        pending.append(httpx.Response(200, json=response))
    pending.extend([httpx.ReadTimeout("private transport detail"), httpx.Response(503)])

    def progress(n):
        if n == cancel:
            raise RuntimeError("private callback detail")

    with pytest.raises(AnalysisError, match="deletion was unconfirmed.*expiry") as exc:
        astra.analyze(clip, progress)
    assert "private" not in str(exc.value)
    assert [r.method for r in requests[-2:]] == ["DELETE", "DELETE"]


def test_cleanup_failure_is_visible(clip, hosted, response):
    pending, _ = hosted
    pending.extend([httpx.Response(200, json=response), httpx.ReadTimeout(""), httpx.Response(503)])
    result = astra.analyze(clip, lambda _: None)
    assert not result.metadata["remote_deleted"]
    assert "expiry" in result.metadata["cleanup_warning"]


def test_dual_failure_preserves_safe_diagnostics(clip, hosted):
    pending, _ = hosted
    pending.extend([httpx.Response(429), httpx.Response(503), httpx.Response(503)])
    with pytest.raises(AnalysisError, match="quota.*expiry"):
        astra.analyze(clip, lambda _: None)


@pytest.mark.parametrize("failure", ["timeout", "non_object"])
def test_missing_upload_receipt_warns_before_inference(clip, network, monkeypatch, failure):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-key")
    pending, requests = network
    pending.append(httpx.ReadTimeout("") if failure == "timeout" else httpx.Response(200, json=[]))
    with pytest.raises(AnalysisError, match="expiry"):
        astra.analyze(clip, lambda _: None)
    assert len(requests) == 1


def test_preflight_rejects_unsafe_media_before_upload(clip, network, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-key")
    with pytest.raises(AnalysisError, match="duration differs"):
        astra.analyze(replace(clip, duration_ms=2000), lambda _: None)
    with pytest.raises(AnalysisError, match="45 seconds"):
        astra.analyze(replace(clip, duration_ms=45001), lambda _: None)
    with av.open(clip.path, "w") as video:
        audio = video.add_stream("aac", rate=44100)
        frame = av.AudioFrame.from_ndarray(
            np.zeros((2, 4410), dtype="float32"), format="fltp", layout="stereo"
        )
        frame.sample_rate = 44100
        video.mux(audio.encode(frame) + audio.encode(None))
    with pytest.raises(AnalysisError, match="silent video"):
        astra.analyze(clip, lambda _: None)
    clip.path.write_bytes(b"invalid")
    with pytest.raises(AnalysisError, match="unreadable"):
        astra.analyze(clip, lambda _: None)
    with pytest.raises(AnalysisError, match="unavailable"):
        astra.analyze(replace(clip, path=clip.path.with_name("missing.mp4")), lambda _: None)
    assert not network[1]


def test_invalid_receipt_cannot_redirect_cleanup(clip, network, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-key")
    pending, requests = network
    pending.append(httpx.Response(200, json={"id": "file-../../private"}))
    with pytest.raises(AnalysisError, match="expiry"):
        astra.analyze(clip, lambda _: None)
    assert len(requests) == 1


def test_cost_estimate_handles_cache_and_long_context():
    usage = {
        "input_tokens": 272000,
        "output_tokens": 50,
        "input_tokens_details": {
            "cached_tokens": 2000,
            "cache_write_tokens": 10000,
            "cache_write_tokens_details": {"ttl_30m_tokens": 9000, "ttl_12h_tokens": 1000},
        },
    }
    short = 260000 * 8 + 2000 * 0.4 + 9000 * 10 + 1000 * 20
    assert usage_estimate({"usage": usage})["cost_usd"] == (short + 50 * 40) / 1e6
    usage["input_tokens"] += 1
    assert usage_estimate({"usage": usage})["cost_usd"] == (2 * (short + 8) + 50 * 60) / 1e6
    assert "cost_usd" not in usage_estimate({"usage": usage, "service_tier": "fast"})
    usage["input_tokens_details"]["cache_write_tokens"] += 1
    assert "cost_usd" not in usage_estimate({"usage": usage})
    usage["input_tokens"] = 1
    assert "cost_usd" not in usage_estimate({"usage": usage})
    usage["input_tokens"] = False
    assert usage_estimate({"usage": usage}) == {}
    assert usage_estimate({}) == {}
