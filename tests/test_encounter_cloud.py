"""Exercise actual H.264 sampling, the HTTPS dispatch boundary and evidence validation offline."""

import base64
import hashlib
import json
import secrets
from io import BytesIO
from itertools import pairwise
from unittest.mock import Mock

import av
import httpx
import numpy as np
import pytest
from PIL import Image

from sightline.astra.protocol import MODEL
from sightline.contracts import AnalysisError
from sightline.encounters import cloud
from sightline.encounters.models import sample_times
from sightline.jobs import Cancelled

PICKS = {"picks": list(range(2, 12))}
EYE = dict(cue="eyes", x=400, y=300)
LOOKS = {str(i): EYE for i in range(1, 13)} | {
    "1": dict(cue="head", x=None, y=None),
    "2": dict(cue="away", x=None, y=None),
    "3": dict(cue="blocked", x=None, y=None),
}
LIFT = dict(
    kind="lift",
    product="Blue bag",
    detail="The bag clears its slot.",
    frame=4,
    evidence=[2, 4],
    x=253,
    y=865,
)
HELD = dict(
    kind="held",
    product="Blue bag",
    detail="The bag is still held.",
    frame=12,
    evidence=[12],
    x=None,
    y=None,
)
REVIEW = dict(visibility="clear", moving_camera=False, events=[HELD, LIFT])


def _clip(tmp_path, count=48, size=(160, 120), fps=12, change_at=None):
    """A neutral clip with a brightness ramp for detecting frame/order mistakes."""
    path = tmp_path / "private-source.mp4"
    with av.open(path, "w", format="mp4") as out:
        out.metadata["title"] = "private-title"
        stream = out.add_stream("libx264", rate=fps)
        stream.codec_context.width, stream.codec_context.height = size
        stream.codec_context.pix_fmt = "yuv420p"
        stream.codec_context.thread_count = 2
        for i in range(count):
            color = round(25 + 200 * i / (count - 1))
            pixels = np.full((size[1], size[0], 3), color, dtype=np.uint8)
            if change_at is not None and i >= change_at:
                pixels[: size[1] // 2, : size[0] // 2] = 225
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
            frame.pts = i
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    return path, sample_times(round(count * 1000 / 12))


def _response(payload):
    return dict(
        status="completed",
        model=MODEL + "-2026-12-01",
        usage=dict(input_tokens=1000, output_tokens=100),
        output=[
            dict(
                type="message",
                role="assistant",
                status="completed",
                content=[dict(type="output_text", text=json.dumps(payload))],
            )
        ],
    )


@pytest.fixture()
def provider(monkeypatch):
    # A random, synthetic credential used only by the fake HTTP transport.
    token = "sk-" + secrets.token_hex(16)
    calls = []
    replies = {"gaze": LOOKS, "survey": PICKS, "detail": REVIEW}

    def handle(self, request):
        body = json.loads(request.content)
        stage = body["text"]["format"]["name"].removeprefix("encounter_")
        calls.append((stage, request))
        value = replies[stage]
        if isinstance(value, Exception):
            raise value
        if isinstance(value, httpx.Response):
            return value
        return httpx.Response(200, json=_response(value))

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    return token, calls, replies


def _analyze(path, times, progress, get_key):
    return cloud.analyze(path, times, progress, get_key, hashlib.sha256(path.read_bytes()).hexdigest())


def _images(request):
    content = json.loads(request.content)["input"][0]["content"]
    return [item for item in content if item["type"] == "input_image"]


def test_three_pass_report_matches_the_video_clock(provider, tmp_path, caplog):
    token, calls, _ = provider
    path, times = _clip(tmp_path, size=(1120, 630))
    progress = []
    get_key = Mock(return_value=token)
    result = _analyze(path, times, lambda p, s: progress.append((p, s)), get_key).checked(4000, "astra")
    assert sorted(progress) == progress and progress[-1][0] == 100
    assert result.frames == 60 and get_key.call_count == result.requests == 3
    assert result.cost_usd == pytest.approx(0.036) and result.model == MODEL + "-2026-12-01"
    assert token not in caplog.text + result.model_dump_json() + str(progress)
    assert [stage for stage, _ in calls] == ["gaze", "survey", "detail"]
    assert [t.ms for t in result.gaze] == times
    assert (result.gaze[5].state, result.gaze[5].x) == ("unclear", None)
    assert (result.gaze[1].state, result.gaze[1].x) == ("away", None)
    assert (result.gaze[0].x, result.gaze[0].y) == (0.4, 0.3)
    assert result.camera_moved is False
    gaze = cloud.gaze_packet(path, times)
    survey = cloud.survey_packet(path, times)
    detail = cloud.detail_packet(path, survey, json.dumps(PICKS))
    assert result.action_frames_ms == list(detail.times_ms)
    assert [e.kind for e in result.events] == ["lift", "held"]
    assert result.events[0].ms == detail.times_ms[3]
    assert result.events[0].evidence_ms == [detail.times_ms[1], detail.times_ms[3]]
    assert result.events[0].x == 0.253
    assert result.events[1].ms == times[-1]
    assert list(gaze.times_ms) != times and sorted(gaze.times_ms) == times
    assert detail.times_ms[0] == 0 and detail.times_ms[-1] == times[-1]
    assert set(detail.times_ms) <= set(survey.times_ms)
    assert " at 0.000 s" not in gaze.prompt() and " at 0.000 s" in survey.prompt()
    for (_, request), packet, width, limit in zip(
        calls, [gaze, survey, detail], [1024, 384, 1120], [3072, 2048, 6144], strict=True
    ):
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert request.headers["authorization"] == "Bearer " + token
        assert token.encode() not in request.content and b"private" + b"-source" not in request.content
        body = json.loads(request.content)
        assert body["max_output_tokens"] == limit
        assert body["text"]["format"]["strict"] and not body["store"]
        assert body["model"] == MODEL and "tools" not in body
        assert "input_video" not in request.content.decode()
        for item, expected, ms in zip(_images(request), packet.pictures, packet.times_ms, strict=True):
            assert item["detail"] == ("low" if packet.stage == "survey" else "high")
            raw = base64.b64decode(item["image_url"].split(",")[1])
            assert raw == expected and b"private-title" not in raw
            with Image.open(BytesIO(raw)) as photo:
                assert photo.format == "JPEG" and photo.width == width
                brightness = 25 + round(ms * 12 / 1000) * 200 / 47
                assert abs(brightness - photo.getpixel((12, 12))[0]) <= 6
    assert list(tmp_path.iterdir()) == [path]


def test_shortest_clip_skips_survey_and_handles_no_observations(provider, tmp_path):
    token, calls, replies = provider
    path, times = _clip(tmp_path, 12)
    replies["detail"] = dict(REVIEW, events=[])
    result = _analyze(path, times, Mock(), lambda: token).checked(1000, "astra")
    assert result.frames == 24 and result.requests == 2 and result.events == []
    assert result.cost_usd == pytest.approx(0.024)
    assert [stage for stage, _ in calls] == ["gaze", "detail"]


@pytest.mark.parametrize("n", [13, 36, 37, 72, 539, 540])
def test_overview_bound_and_uniform_backstop(tmp_path, n):
    path, times = _clip(tmp_path, n)
    packet = cloud.survey_packet(path, times)
    assert sorted(set(packet.times_ms)) == list(packet.times_ms)
    assert packet.times_ms[0] == 0 and packet.times_ms[-1] == times[-1]
    assert len(packet.pictures) == len(packet.times_ms) == min(n, 36)
    if n > 36:
        assert {round(round(i * (n - 1) / 23) * 1000 / 12) for i in range(24)} <= set(packet.times_ms)
    assert max(b - a for a, b in pairwise(packet.times_ms)) <= 2000


def test_reject_bad_clock_or_container_before_sending(provider, tmp_path):
    token, calls, _ = provider
    path, times = _clip(tmp_path)
    for ticks in (
        [],
        times[:-1],
        [1, *times[1:]],
        [False, *times[1:]],
        [*times[:-1], 44999],
        sample_times(3000),
        sample_times(5000),
    ):
        with pytest.raises(AnalysisError):
            _analyze(path, ticks, Mock(), lambda: token)
    _clip(tmp_path, fps=24)
    with pytest.raises(AnalysisError):
        _analyze(path, times, Mock(), lambda: token)
    path.write_bytes(b"not a movie")
    with pytest.raises(AnalysisError):
        _analyze(path, times, Mock(), lambda: token)
    assert not calls


def test_motion_peak_recovers_a_change_between_anchors(tmp_path):
    path, times = _clip(tmp_path, 120, change_at=4)
    overview = cloud.survey_packet(path, times)
    # The opening anchors are frames 0 and 5. The extra picture is frame 4,
    # where a new patch appears, rather than the evenly spaced frame 2 or 3.
    assert overview.times_ms[:3] == (0, 333, 417)


def test_cancel_and_disconnect_are_checked_again_for_each_pass(provider, tmp_path):
    token, calls, _ = provider
    path, times = _clip(tmp_path)

    def progress(percent, note):
        if percent >= 38:
            raise Cancelled

    with pytest.raises(Cancelled):
        _analyze(path, times, progress, lambda: token)
    assert len(calls) == 1
    key = Mock(side_effect=[token, token, AnalysisError(token)])
    result = _analyze(path, times, Mock(), key)
    assert [s for s, _ in calls] == ["gaze", "gaze", "survey"]
    assert result.requests == 2 and result.frames == 48
    assert result.events is None and result.gaze and "connection changed" in result.warnings[0]
    assert token not in result.model_dump_json()
    with pytest.raises(AnalysisError):
        _analyze(path, times, Mock(), lambda: "")
    with pytest.raises(Cancelled):
        _analyze(path, times, Mock(), Mock(side_effect=Cancelled))
    assert len(calls) == 3


@pytest.mark.parametrize("stage", ["gaze", "survey", "detail"])
@pytest.mark.parametrize("case", ["429", "timeout", "echo", "wrong_model", "no_json"])
def test_api_errors_never_leak_or_trigger_retries(provider, tmp_path, caplog, stage, case):
    token, calls, replies = provider
    path, times = _clip(tmp_path)
    replies[stage] = {
        "429": httpx.Response(429, text=token),
        "timeout": httpx.ReadTimeout(token),
        "echo": {"echo": token},
        "wrong_model": httpx.Response(200, json=dict(_response(LOOKS), model="test")),
        "no_json": httpx.Response(200, text=token),
    }[case]
    if stage == "gaze":
        with pytest.raises(AnalysisError) as caught:
            _analyze(path, times, Mock(), lambda: token)
        text = str(caught.value)
    else:
        result = _analyze(path, times, Mock(), lambda: token)
        assert result.gaze and result.events is None and result.warnings
        assert result.cost_usd is None
        text = result.model_dump_json()
    assert len(calls) == {"gaze": 1, "survey": 2, "detail": 3}[stage]
    assert token not in caplog.text + text


def test_missing_cost_and_invalid_gaze_leave_actions_intact(provider, tmp_path):
    token, calls, replies = provider
    replies["gaze"] = httpx.Response(200, json=dict(_response({}), usage=None))
    path, times = _clip(tmp_path)
    result = _analyze(path, times, Mock(), lambda: token).checked(4000, "astra")
    assert result.cost_usd is None and len(calls) == 3
    assert result.gaze == [] and result.events and "gaze response" in result.warnings[0]


def test_bad_survey_stops_additional_billing(provider, tmp_path):
    token, calls, replies = provider
    replies["survey"] = {"picks": [3] * 10}
    path, times = _clip(tmp_path)
    result = _analyze(path, times, Mock(), lambda: token)
    assert result.gaze and result.events is None and len(calls) == 2
    assert result.cost_usd == pytest.approx(0.024) and "incomplete" in result.warnings[0]


def test_still_inference_and_eye_evidence_remain_distinct():
    packet = cloud.Packet("gaze", tuple(sample_times(4000)), (b"",) * 12)
    assert "cue inferred" in packet.prompt()
    assert "cue inferred" in packet.body()["input"][0]["content"][0]["text"]
    reply = LOOKS | {"3": dict(EYE, cue="inferred")}
    samples = cloud.parse_gaze(packet, json.dumps(reply))
    assert samples[0].basis is None and samples[0].state == "unclear"
    assert samples[2].basis == "inferred" and samples[2].state == "target"
    assert samples[3].basis == "eyes" and samples[3].state == "target"
    with pytest.raises(AnalysisError):
        cloud.parse_gaze(packet, json.dumps(LOOKS | {"3": dict(cue="inferred", x=None, y=None)}))


def test_wrong_frame_references_duplicates_and_non_json_rejected():
    packet = cloud.Packet("gaze", tuple(sample_times(4000)), (b"",) * 12)
    for raw in (
        "[]",
        '{"1":{},"1":{}}',
        "{" * 10000,
        json.dumps({"1": EYE}),
        json.dumps(dict(LOOKS, extra=EYE)),
    ):
        with pytest.raises(AnalysisError):
            cloud.parse_gaze(packet, raw)
    for cue in (dict(EYE, x=1001), dict(EYE, y=True), dict(EYE, cue="head"), dict(EYE, x=None)):
        with pytest.raises(AnalysisError):
            cloud.parse_gaze(packet, json.dumps(LOOKS | {"1": cue}))


def test_two_distinct_attempts_suppress_overlapping_cycles():
    packet = cloud.Packet("detail", tuple(sample_times(4000)), (b"",) * 12)
    a = dict(
        LIFT,
        kind="attempt",
        frame=2,
        evidence=[1, 2, 3],
        detail="An extended hand retracts empty from the upper shelf.",
    )
    b = dict(a, frame=4, evidence=[3, 4, 5])
    overlap = dict(a, frame=3, evidence=[2, 3, 4])
    reach = dict(a, kind="reach", evidence=[1, 2])
    lift = dict(LIFT, frame=7, evidence=[6, 7])
    data = dict(REVIEW, events=[b, a, a, overlap, reach, lift], moving_camera=True, visibility="limited")
    events, notes = cloud.parse_detail(packet, json.dumps(data))
    assert [e.kind for e in events] == ["attempt", "attempt", "lift"]
    assert events[0].ms == packet.times_ms[1] and events[1].ms == packet.times_ms[3]
    assert len(notes) == 3
    for order in ([overlap, b, a], [a, overlap, b], [b, overlap, a]):
        kept, warnings = cloud.parse_detail(packet, json.dumps(dict(REVIEW, events=order)))
        assert kept == events[:2]
        assert warnings


def test_conflicting_ending_omits_both_but_preserves_other_products():
    packet = cloud.Packet("detail", tuple(sample_times(4000)), (b"",) * 12)
    returned = dict(HELD, kind="return", evidence=[8, 12], detail="The bag is placed back.")
    other = dict(HELD, product="Red bag")
    events, notes = cloud.parse_detail(packet, json.dumps(dict(REVIEW, events=[returned, HELD, other])))
    assert [e.product for e in events] == ["Red bag"] and notes


def test_single_unit_cannot_be_a_near_miss_and_lifted_at_the_same_time():
    packet = cloud.Packet("detail", tuple(sample_times(4000)), (b"",) * 12)
    attempt = dict(LIFT, kind="attempt", evidence=[3, 4, 5])
    events, notes = cloud.parse_detail(packet, json.dumps(dict(REVIEW, events=[LIFT, attempt])))
    assert events is None and notes


def test_unusable_is_different_from_no_events():
    packet = cloud.Packet("detail", tuple(sample_times(4000)), (b"",) * 12)
    assert cloud.parse_detail(packet, json.dumps(dict(REVIEW, events=[]))) == ([], [])
    result, notes = cloud.parse_detail(packet, json.dumps(dict(REVIEW, visibility="unusable")))
    assert result is None and notes


@pytest.mark.parametrize(
    "changes",
    [
        dict(frame=2, evidence=[2, 4]),
        dict(evidence=[4]),
        dict(evidence=[2, 4, 4]),
        dict(evidence=[2, 3]),
        dict(evidence=[4, 2]),
        dict(evidence=[0, 4]),
        dict(evidence=[2, 4, 13]),
        dict(x=-2),
        dict(y=None),
        dict(kind="attempt"),
        dict(kind="held"),
        dict(kind="purchase"),
        dict(detail="The shopper probably wants this."),
        dict(detail="Bought the carton."),
        dict(detail="Two products.<img/>"),
        dict(product="x@example.org"),
        dict(product="123-456-789"),
        dict(detail="A\nB"),
        dict(product="x" * 65),
    ],
)
def test_unverifiable_claims_do_not_enter_counts(changes):
    packet = cloud.Packet("detail", tuple(sample_times(4000)), (b"",) * 12)
    bad = LIFT | changes
    events, notes = cloud.parse_detail(packet, json.dumps(dict(REVIEW, events=[bad, HELD])))
    assert notes and [e.kind for e in events] == ["held"]
    events, notes = cloud.parse_detail(packet, json.dumps(dict(REVIEW, events=[bad])))
    assert notes and events is None


def test_repeated_ending_is_one_observation_and_specific_return_takes_precedence():
    packet = cloud.Packet("detail", tuple(sample_times(4000)), (b"",) * 12)
    put = dict(LIFT, kind="return", frame=6, evidence=[4, 6])
    moved = dict(put, kind="misplaced")
    for claims, kinds in [
        ([HELD, HELD], ["held"]),
        ([put, put], ["return"]),
        ([put, moved], ["misplaced"]),
        ([moved, put], ["misplaced"]),
    ]:
        events, notes = cloud.parse_detail(packet, json.dumps(dict(REVIEW, events=claims)))
        assert notes and [e.kind for e in events] == kinds


def test_separate_pickup_requires_a_new_before_or_an_intervening_change():
    packet = cloud.Packet("detail", tuple(sample_times(4000)), (b"",) * 12)
    a = dict(LIFT, frame=4, evidence=[2, 4])
    b = dict(LIFT, frame=5, evidence=[2, 5])
    c = dict(LIFT, frame=6, evidence=[2, 5, 6])
    put = dict(LIFT, kind="return", frame=5, evidence=[4, 5])
    fresh = dict(LIFT, frame=8, evidence=[6, 8])
    stale = dict(LIFT, frame=8, evidence=[4, 8])
    other = dict(b, product="Another product")
    for claims, kinds in [
        ([b, a], ["lift"]),
        ([a, stale], ["lift"]),
        ([a, b, fresh], ["lift", "lift"]),
        ([a, other], ["lift", "lift"]),
        ([c, a, put], ["lift", "return", "lift"]),
    ]:
        events, _ = cloud.parse_detail(packet, json.dumps(dict(REVIEW, events=claims)))
        assert [e.kind for e in events] == kinds


@pytest.mark.parametrize("opposite", ["return", "misplaced", "restock"])
def test_can_cannot_arrive_and_leave_at_the_same_time(opposite):
    packet = cloud.Packet("detail", tuple(sample_times(4000)), (b"",) * 12)
    data = dict(REVIEW, events=[LIFT, dict(LIFT, kind=opposite)])
    events, notes = cloud.parse_detail(packet, json.dumps(data))
    assert events is None and notes
