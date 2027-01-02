"""No online calls. Check the experiment against the same inputs exposed to reviewers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import encounter_video as experiment
from scripts.encounter_pair import DEMO, load
from sightline.encounters.examples import MODES, SHOWCASE, checked, load_study, replay
from sightline.encounters.models import Event, Reading


def test_video_results_regenerate_from_verified_inputs():
    study = load_study(verify_media=True)
    saved = load(experiment.INPUT)
    results = experiment.score(saved)
    assert results == load(experiment.REPORT)
    totals = results["totals"]
    for mode, requests, matched, cost in [("video", 4, 10, 0.785272), ("stills", 12, 11, 0.992472)]:
        row = totals[mode]
        assert row["requests"] == requests and row["cost_usd"] == cost
        assert row["product_outcomes"] == 4
        assert row["matched"] == matched and row["labeled"] == 16
        assert row["tolerant"] == 12 and row["unmatched"] == 17 - matched
        assert row["two_attempts"] == row["final_action"] == 2
    # Same A reference, same old stills replies. Do not quietly replace the first answer.
    original = load(DEMO / "report.json")
    for lane, job in original["lanes"].items():
        old = Reading.model_validate_json(json.dumps(job["result"]))
        assert old.model_dump(mode="json") == replay(study, "A", "stills")["lanes"][lane]["result"]
    # B has 11 scored targets. The last target is ambiguous, and seven other
    # video inputs fall on a different clock tick. Compare only shared timestamps.
    second = results["films"]["B"]["gaze"]
    assert second["reference_targets"] == 11
    assert second["methods"]["video"]["mapped"] == 11
    assert second["methods"]["video"]["exact_time"] == 4
    assert second["common"] == 3 and second["common_schedule"] == 7
    assert results["films"]["D"]["video"]["cycles"]["third_timing"] is False
    assert results["films"]["D"]["stills"]["cycles"]["third_timing"] is True


def test_timing_never_uses_the_same_reference_twice_or_counts_unscored_kinds():
    script = [
        dict(kind="reach", start_ms=1000, end_ms=2000),
        dict(kind="other", start_ms=1000, end_ms=2000),
    ]

    def item(t, kind="reach"):
        return Event(kind=kind, ms=t, evidence_ms=[t], detail="Observation")

    assert experiment.timing(script, [item(1000), item(1500), item(1600, "other")]) == dict(
        labeled=1, reported=2, matched=1, missed=0, unmatched=1, matching_kinds=["reach"]
    )
    assert experiment.timing(script, [item(2000)])["matched"] == 0
    assert experiment.timing(script, [item(2000)], 200)["matched"] == 1
    assert experiment.timing(script, [item(2200)], 200)["matched"] == 0
    assert experiment.timing(script, [item(1500, "touch")])["matched"] == 0
    assert experiment.timing(script, None)["missed"] == 1


def test_no_silent_release_credit_and_no_wrong_product():
    study = load_study()
    for mode in MODES:
        events = getattr(study.films["B"], mode).result.events
        assert events and events[-1].kind == "other" and "empty" in events[-1].detail
        assert experiment.first_pair_outcome("B", events)
        assert not experiment.first_pair_outcome("B", events[:-1])
        swapped = [e.model_copy(update={"product": "green can"}) for e in events]
        assert not experiment.first_pair_outcome("B", swapped)
    assert not experiment.first_pair_outcome("B", None)


def test_public_replays_refuse_extra_fields_and_wrong_evidence_without_echoing_data(tmp_path: Path):
    blob = load(experiment.INPUT)
    film = blob["films"]["C"]
    for bad in (
        {"media_id": "sensitive-value"},
        {"video": film["stills"]},
        {"sha256": "sensitive-value"},
    ):
        raw = blob | {"films": blob["films"] | {"C": film | bad}}
        with pytest.raises(ValueError, match="sanitized") as e:
            checked(json.dumps(raw).encode())
        assert "sensitive-value" not in str(e.value)
    # Reject a publication if it points to unverified media even with valid model results.
    (tmp_path / "video-study.json").write_bytes(experiment.INPUT.read_bytes())
    (tmp_path / SHOWCASE["video.mp4"][0]).write_bytes(b"another video")
    with pytest.raises(ValueError, match="does not match"):
        load_study(tmp_path, verify_media=True)
    film["video"]["result"]["events"][0]["detail"] = "C:/Users/sensitive-value/input.mp4"
    with pytest.raises(ValueError, match="sanitized"):
        checked(json.dumps(blob).encode())
    film["video"]["result"]["events"][0]["detail"] = "visible reach"
    film["video"]["result"]["events"][0]["evidence_ms"] = [5]
    with pytest.raises(ValueError, match="sanitized"):
        checked(json.dumps(blob).encode())
