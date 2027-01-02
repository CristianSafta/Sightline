"""All benchmark tests are offline, including the paid runner failure paths."""

import pytest

from scripts import encounter_density as benchmark
from scripts import run_encounter_density as runner
from scripts.encounter_pair import load
from sightline.contracts import AnalysisError
from sightline.encounters.examples import duration, load_study
from sightline.encounters.native_protocol import body


@pytest.mark.parametrize("case,frames", [("A", 144), ("B", 144), ("C", 216), ("D", 216)])
def test_requests_only_change_the_overview(case, frames):
    original = body("file-check", duration(case), eyes_only=True)
    assert "inferred" not in str(original)
    assert "cue inferred" in str(body("file-check", duration(case)))
    assert runner.request_for("file-check", case, "adaptive") == original
    dense = runner.request_for("file-check", case, "dense")
    first = original["input"][0]["content"][1].pop("text")
    second = dense["input"][0]["content"][1].pop("text")
    assert original == dense
    assert "using 4 fps" in first and "using 12 fps" in second
    assert f"Read all {frames} frames" in second
    assert first.split("using 4 fps")[0] == second.split("using 12 fps")[0]
    assert first.split("Read the last half-second")[1] == second.split("Read the last half-second")[1]


def test_verified_benchmark():
    report = benchmark.score(load(benchmark.ARCHIVE))
    assert report == load(benchmark.REPORT)
    for mode, row in report["totals"].items():
        assert row["requests"] == 4 and row["playback"] == 720
        assert row["labeled"] == row["missed"] + row["matched"] == 16
        assert row["reported"] == row["matched"] + row["unmatched"]
        assert row["f1"] == round(2 * row["matched"] / (16 + row["reported"]), 4)
        assert row["gaze"]["targets"] == 23
        assert row["gaze"]["common"] <= row["gaze"]["exact_time"]
        films = [pair[mode] for pair in report["films"].values()]
        assert row["cost_usd"] == pytest.approx(sum(f["cost_usd"] for f in films))
        assert row["complete"] == sum(f["frames"] == f["playback"] for f in films)
        assert row["frames"] == sum(len(set(f["full_ms"])) for f in films)


def test_reject_incomplete_or_mislabeled_reports():
    study = load_study()
    data = load(benchmark.ARCHIVE)
    for invalid in (data[:-1], data[::-1], [data[0], *data[:-1]]):
        with pytest.raises(ValueError, match="eight ordered"):
            benchmark.checked(invalid, study)
    for target, key, value in (
        (data[0], "request_sha256", data[1]["request_sha256"]),
        (data[0], "normalized_sha256", data[2]["normalized_sha256"]),
        (data[0]["usage"], "input_tokens", 100),
        (data[0]["result"]["video"], "remote_deleted", False),
    ):
        old = target[key]
        target[key] = value
        with pytest.raises(ValueError, match="eight ordered"):
            benchmark.checked(data, study)
        target[key] = old


def test_no_retry_or_overwrite_on_failure(tmp_path, monkeypatch):
    attempts = []

    def fail(path, digest, key, case, mode):
        attempts.append((case, mode))
        raise AnalysisError("Unconfirmed.")

    monkeypatch.setattr(runner, "measure", fail)
    output = tmp_path / "private"
    with pytest.raises(SystemExit, match="Unconfirmed"):
        runner.run(output, "fake", tmp_path, load_study())
    with pytest.raises(FileExistsError):
        runner.run(output, "fake", tmp_path, load_study())
    assert attempts == [("A", "adaptive")]
    assert (output / "A-adaptive.started").exists()


def test_upload_cleanup_on_failed_response(tmp_path, monkeypatch):
    from io import BytesIO

    deleted = []
    monkeypatch.setattr(runner, "_snapshot", lambda *_: BytesIO(b"synthetic"))
    monkeypatch.setattr(runner, "_upload_file", lambda *_: "file-example")
    monkeypatch.setattr(runner, "_delete", lambda client, file_id: deleted.append(file_id))

    def fail(*args):
        raise AnalysisError("Interrupted.")

    monkeypatch.setattr(runner, "submit", fail)
    with pytest.raises(AnalysisError, match="Interrupted"):
        runner.measure(tmp_path, "digest", "fake", "B", "dense")
    assert deleted == ["file-example"]
