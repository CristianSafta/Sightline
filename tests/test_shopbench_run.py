"""Exercise the real importer, schedules and resume path without weights or network access."""

import hashlib
import json
from dataclasses import replace

import av
import httpx
import numpy as np
import pytest

from scripts import shopbench_run as runner
from sightline.encounters import cloud, local, native
from sightline.encounters.models import Reading, Sample, VideoAudit, sample_times


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGHTLINE_DEVICE", "cpu")
    monkeypatch.setenv("OPENAI_API_KEY", "private-test-token")
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **k: pytest.fail("Unexpected network access"))
    root = tmp_path / "data"
    videos = root / "videos"
    videos.mkdir(parents=True)
    # No answer directory exists. A prediction must depend on the sanitized movie alone.
    with av.open(videos / "a.mp4", mode="w") as dst:
        track = dst.add_stream("libx264", rate=12)
        track.codec_context.width, track.codec_context.height = 160, 96
        track.codec_context.pix_fmt = "yuv420p"
        for i in range(24):
            frame = av.VideoFrame.from_ndarray(np.full((96, 160, 3), i * 10, np.uint8), format="rgb24")
            dst.mux(track.encode(frame))
        dst.mux(track.encode())

    cases = []
    raw = (videos / "a.mp4").read_bytes()
    for name, split in (("a", "dev"), ("b", "test"), ("c", "dev")):
        (videos / f"{name}.mp4").write_bytes(raw)
        cases.append(
            dict(
                id=name,
                split=split,
                scenario="hidden",
                video=f"videos/{name}.mp4",
                sha256=hashlib.sha256(raw).hexdigest(),
                frames=24,
                duration_ms=2000,
            )
        )
    manifest = dict(version=1, fps=12, width=160, height=96, cases=cases)
    (root / "manifest.json").write_text(json.dumps(manifest))
    return root, tmp_path / "run"


def invoke(dataset, variant, *args):
    root, out = dataset
    return runner.main([variant, "--root", str(root), "--output", str(out), *args])


@pytest.mark.parametrize("delta,broken", [(-1, False), (1, False), (-2, False), (-1, True)])
def test_runner_requires_exact_clock_before_accepting_rounded_track(dataset, monkeypatch, delta, broken):
    normalize = runner.normalize
    decode = runner.presentation_times
    monkeypatch.setattr(
        runner, "normalize", lambda *args: replace(normalize(*args), duration_ms=2000 + delta)
    )
    if broken:
        monkeypatch.setattr(runner, "presentation_times", lambda path: [None, *decode(path)[1:]])
    code = invoke(dataset, "center", "--limit", "1")
    status = dataset[1] / "_status/a.json"
    if broken or abs(delta) > 1:
        assert code == 1 and not status.exists()
    else:
        assert code == 0 and json.loads(status.read_bytes())["normalized_duration_ms"] == 2000 + delta


def test_selection_is_stable_and_rejects_bad_ids():
    cases = [dict(id="a", split="dev"), dict(id="z", split="test")]
    assert runner.select_cases(cases, "all", ["z", "a"], 1) == cases[:1]
    for ids in (["z"], ["a", "a"], ["unknown"]):
        with pytest.raises(ValueError):
            runner.select_cases(cases, case_ids=ids)
    with pytest.raises(ValueError):
        runner.select_cases(cases, limit=0)
    for name in ("../other", "a", "A", "_run"):
        with pytest.raises(ValueError):
            runner.select_cases([*cases, dict(id=name, split="dev")])


def test_baseline_checks_identity_inputs_and_outputs(dataset, monkeypatch):
    root, out = dataset
    assert invoke(dataset, "center", "--limit", "1") == 0
    prediction = out / "a.json"
    raw = prediction.read_bytes()
    expected = Reading.model_validate_json(raw).checked(2000, "local")
    assert len(expected.gaze) == 12 and expected.events is None
    assert all(sample.x == sample.y == 0.5 for sample in expected.gaze)
    assert not (out / "b.json").exists() and not (out / "c.json").exists()
    assert invoke(dataset, "center") == 0
    assert (out / "c.json").exists()
    assert (
        json.loads((out / "_status/a.json").read_bytes())["prediction_sha256"]
        == hashlib.sha256(raw).hexdigest()
    )
    monkeypatch.setattr(runner, "normalize", lambda *a: pytest.fail("Recomputed an existing case"))
    assert invoke(dataset, "center") == 0

    (root / "videos/a.mp4").write_bytes(b"changed")
    assert invoke(dataset, "center") == 1
    (root / "videos/a.mp4").write_bytes((root / "videos/b.mp4").read_bytes())
    prediction.write_bytes(raw + b" ")
    assert invoke(dataset, "center") == 1
    assert prediction.read_bytes() == raw + b" "
    with pytest.raises(SystemExit):
        invoke(dataset, "gazelle")
    meta = root / "manifest.json"
    meta.write_bytes(meta.read_bytes() + b" ")
    with pytest.raises(SystemExit):
        invoke(dataset, "center")


@pytest.mark.parametrize("variant", ["gazelle", "gazelle-dense", "page", "page-dense"])
def test_local_models_receive_only_the_normalized_movie_and_clock(dataset, monkeypatch, variant):
    calls = []

    def analyze(path, times, progress, *, local_model):
        calls.append((path.name, local_model, times))
        with av.open(path) as movie:
            assert len(movie.streams) == 1 and movie.streams.video[0].average_rate == 12
        return Reading(
            model=local_model, gaze=[Sample(ms=t, state="away") for t in times], frames=len(times)
        )

    monkeypatch.setattr(local, "analyze", analyze)
    assert invoke(dataset, variant, "--split", "test") == 0
    times = sample_times(2000, every_frame=variant.endswith("-dense"))
    assert calls == [("silent.mp4", variant.split("-")[0], times)]


def test_failed_local_case_does_not_hide_later_results_and_can_resume(dataset, monkeypatch):
    attempts = []

    def fail_once(variant, path, movie, key):
        attempts.append(path.name)
        assert not key
        if len(attempts) == 1:
            raise RuntimeError("internal error")
        return Reading(model="offline", gaze=[Sample(ms=t, state="away") for t in sample_times(2000)])

    monkeypatch.setattr(runner, "_predict", fail_once)
    out = dataset[1]
    assert invoke(dataset, "gazelle") == 1
    assert not (out / "a.json").exists() and (out / "c.json").exists()
    assert json.loads((out / "_status/a.json").read_bytes())["state"] == "failed"
    assert invoke(dataset, "gazelle") == 0
    assert len(attempts) == 3


def test_explicit_paid_gate_failure_and_no_retry(dataset, monkeypatch, capsys):
    attempts = []

    def fail(path, times, progress, get_key, digest):
        assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
        attempts.append(path)
        raise RuntimeError(get_key())

    monkeypatch.setattr(cloud, "analyze", fail)
    for args in ([], ["--approve-paid", "video"]):
        with pytest.raises(SystemExit):
            invoke(dataset, "astra-stills", *args)
    assert not attempts and not dataset[1].exists()
    for _ in range(2):
        assert invoke(dataset, "astra-stills", "--approve-paid", "stills") == 1
    assert len(attempts) == 1
    logs = capsys.readouterr()
    assert "private-test-token" not in logs.out + logs.err
    assert all("private-test-token" not in p.read_text() for p in dataset[1].rglob("*.json"))


@pytest.mark.parametrize("variant", ["astra-video", "astra-video-dense"])
def test_video_keeps_twelve_gaze_ticks_and_checks_deletion(dataset, monkeypatch, variant):
    calls = []

    def fake(path, times, progress, get_key, digest, *, every_frame, study):
        assert study
        assert get_key() and digest == hashlib.sha256(path.read_bytes()).hexdigest()
        calls.append((every_frame, times))
        return Reading(
            model="offline",
            gaze=[Sample(ms=t, state="unclear") for t in times],
            events=[],
            frames=12,
            requests=1,
            cost_usd=0.1,
            video=VideoAudit(reads=1, full_ms=times, gaze_ms=times, remote_deleted=False),
        )

    monkeypatch.setattr(native, "analyze", fake)
    for _ in range(2):
        assert invoke(dataset, variant, "--approve-paid", "video") == 1
    assert calls == [(variant.endswith("-dense"), sample_times(2000))]
    assert (dataset[1] / "a.json").exists() and not (dataset[1] / "c.json").exists()


def test_partial_result_remains_scoreable_and_is_not_retried(dataset, monkeypatch):
    calls = []

    def partial(path, times, progress, get_key, digest):
        calls.append(path)
        return Reading(
            model="offline",
            gaze=[Sample(ms=t, state="unclear") for t in times],
            requests=1,
            cost_usd=None,
            frames=12,
        )

    monkeypatch.setattr(cloud, "analyze", partial)
    for _ in range(2):
        assert invoke(dataset, "astra-stills", "--approve-paid", "stills") == 1
    assert len(calls) == 1
    assert json.loads((dataset[1] / "_status/a.json").read_bytes())["state"] == "partial"
    assert Reading.model_validate_json((dataset[1] / "a.json").read_bytes()).events is None
