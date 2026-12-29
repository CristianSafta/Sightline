"""Appending a follow-up cannot silently change the comparison population."""

import json
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace

import pytest

from scripts.archives import CHOICES, fresh_inputs, latest_inputs, verify_record
from scripts.cross_store import fingerprint, read_runs, verify_selection
from scripts.detector_transfer import agreement, change
from sightline.research import transfer
from sightline.sensitivity import _latest_match


def api_run(number, model):
    return dict(
        method="astra",
        id=number,
        status="done",
        bundled=False,
        result={"version": "same-protocol", "model": "astra", "metadata": {"resolved_model": model}},
    )


def test_swap_requires_compatible_resolved_models_and_finds_latest_match():
    first = {"runs": [api_run(4, "latest"), api_run(3, "old"), api_run(2, "old")]}
    other = {"runs": [api_run(5, "other"), api_run(1, None)]}
    assert _latest_match(first, other, "astra") is None
    assert _latest_match(other, other, "gaze") is None
    other["runs"].extend([api_run(1, "old"), api_run(0, "old")])
    assert [x["id"] for x in _latest_match(first, other, "astra")] == [3, 1]
    no_receipt = {"runs": [api_run(1, None)]}
    assert _latest_match(no_receipt, no_receipt, "astra") is None


def test_change_counts_recoveries_lost_correct_and_switches_on_shared_answers():
    before = {
        1: [
            [i, z, "B1", z != "unknown"]
            for i, z in enumerate(["unknown", "unknown", "A2", "A2", "A3", "off"])
        ]
    }
    after = ["A2", "A3", "unknown", "B2", "A2", "off"]
    rows = [
        dict(subject=i // 3, view=1, control="B1", ordinal=i, tracked=z, target="A2")
        for i, z in enumerate(after)
    ]
    d = change(rows, before)
    assert d["new_answers"] == 2 and d["new_correct"] == 1
    assert d["lost_answers"] == 1 and d["lost_correct"] == 1
    assert d["joint"] == 3 and d["joint_gains"] == d["joint_losses"] == 1
    assert d["net_correct"] == 0
    rows[-1]["control"] = "B2"
    with pytest.raises(ValueError, match="Control"):
        change(rows, before)


def test_rejecting_misaligned_samples_and_changed_inputs(tmp_path):
    path = tmp_path / "runs.jsonl"
    records = {1: (1, [SimpleNamespace(head=(0, 0, 0.5, 0.5))])}
    valid = {"view": 1, "input": fingerprint(), "samples": [[0, "unknown", "off", False]]}
    path.write_text(json.dumps(valid))
    a = read_runs(records, path)
    assert agreement(a, a)["equal_decision"] == 1
    for row in [
        dict(valid, view=3),
        dict(valid, input="wrong"),
        dict(valid, detector="bad"),
        dict(valid, samples=[]),
        dict(valid, samples=[[1, "unknown", "off", False]]),
        dict(valid, samples=[[0, "A1", "off", False]]),
        dict(valid, samples=[[0, "B1", None, True]]),
    ]:
        path.write_text(json.dumps(row))
        with pytest.raises(ValueError):
            read_runs(records, path)
    with pytest.raises(ValueError):
        agreement(a, {1: [[1, "unknown", "off", False]]})


def test_no_pairing_different_readers_devices_or_unverified_imports():
    def study(method="manual", bundled=True, **metadata):
        return {
            "runs": [
                dict(
                    method=method,
                    status="done",
                    bundled=bundled,
                    result={"version": "1", "model": "reader", "metadata": metadata},
                )
            ]
        }

    frame = study(source="codex_frame_review", session_model="example")
    video = study(source="codex_video_review", session_model="example")
    assert _latest_match(frame, video, "manual") is None
    assert _latest_match(video, video, "manual", "frames") is None
    assert _latest_match(video, video, "manual", "video") is not None
    for other in (
        study(source="import"),
        study(bundled=False, source="codex_frame_review", session_model="example"),
        study(source="codex_frame_review", session_model="different"),
    ):
        assert _latest_match(frame, other, "manual") is None
    local = study("gaze", device="cpu", tracking="flow")
    for other in (
        study("gaze", device="gpu", tracking="flow"),
        study("gaze", device="cpu", tracking="detector"),
    ):
        assert _latest_match(local, other, "gaze") is None


@pytest.mark.parametrize("field", ["sampled", "heads", "net_correct"])
def test_moving_shopper_results_reject_mixed_study_versions(tmp_path, field):
    (tmp_path / "docs").mkdir()
    root = Path(__file__).resolve().parents[1]
    for name in (
        "retail-sequences",
        "cross-store",
        "detector-results",
        "detected-gaze",
        "sequence-diagnostics",
    ):
        rel = f"docs/{name}.json"
        copyfile(root / rel, tmp_path / rel)
    assert transfer(tmp_path)["updated"]["images"] == 579
    path = tmp_path / "docs" / "detected-gaze.json"
    obj = json.loads(path.read_bytes())
    if field == "sampled":
        obj[field] += 1
    elif field == "heads":
        obj["detector"][field] = "another experiment"
    else:
        obj["change"][field] -= 1
    path.write_text(json.dumps(obj))
    with pytest.raises(ValueError):
        transfer(tmp_path)


def test_archived_reader_choices_are_ordered_and_new_workspaces_clean(tmp_path):
    for path in CHOICES:
        file = Path(__file__).resolve().parents[1] / "docs" / path
        data = json.loads(file.read_bytes())
        verify_record(file, data)
        entries = data.get("groups") or data.get("picks") or data.get("choices") or data["blocks"][0]
        entries.reverse()
        with pytest.raises(ValueError, match="answer order"):
            verify_record(file, data)
    with pytest.raises(ValueError, match="session"):
        verify_selection({1: (3, [SimpleNamespace(key="new")])})
    first = fresh_inputs("retail", tmp_path)
    (first / "answers.json").write_text("{}")
    second = fresh_inputs("retail", tmp_path)
    assert latest_inputs("retail", tmp_path) == second != first
    assert not list(second.iterdir())
    assert (first / "answers.json").read_text() == "{}"
