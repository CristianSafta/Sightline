"""No private research footage or hosted API calls are needed."""

import json
from copy import deepcopy

import pytest

from scripts import encounter_native_reach as study
from sightline.encounters.models import Event, Reading, VideoAudit

PLAN = "fixed"
INPUT = "source"
REFERENCE = {"start": 3001, "intervals": [[3014, 3018], [3030, 3037]]}


def sample():
    times = [0, 500, 583, 1000, 1167, 17917]
    reading = Reading(
        model=study.MODEL,
        version=study.VERSION,
        gaze=[],
        requests=1,
        frames=len(times),
        events=[
            Event(ms=ms, evidence_ms=[0, ms], kind=kind, detail="Example")
            for ms, kind in [(500, "reach"), (583, "reach"), (1000, "touch")]
        ],
        video=VideoAudit(reads=3, full_ms=times, gaze_ms=[None] * 12, remote_deleted=True),
        cost_usd=0.2,
    )
    return dict(
        normalized_sha256=INPUT,
        protocol_sha256=PLAN,
        status="done",
        elapsed_ms=600,
        result=reading.model_dump(mode="json"),
    )


def test_reach_uses_only_verified_anchors_and_deduplicates_matches():
    row = study.grade(REFERENCE, sample(), INPUT, PLAN)
    assert row["reported"] == 2 and row["covered"] == 2 and row["two_inside"] == 2
    assert row["exact"] == row["tolerant"] == [0]
    assert row["reads"] == 3 and row["frames"] == 6 and row["deleted"]
    assert "events" not in row and "result" not in row


def test_an_attempt_is_distinct_from_a_missing_or_unfinished_report():
    receipt = sample() | dict(status="failed", result=None)
    row = study.grade(REFERENCE, receipt, INPUT, PLAN)
    assert not row["usable"] and row["reported"] == 0 and row["exact"] == []
    assert row["estimate"] is None and not row["deleted"]
    for key, value in [
        ("status", "running"),
        ("extra", "private"),
        ("protocol_sha256", "other"),
        ("normalized_sha256", "other"),
    ]:
        with pytest.raises(ValueError):
            study.grade(REFERENCE, receipt | {key: value}, INPUT, PLAN)
    with pytest.raises(ValueError):
        study.summarize([], PLAN)


def test_private_evidence_validation_does_not_echo_captions():
    receipt = sample()
    receipt["result"]["events"][0].update(detail="private input", ms=750, evidence_ms=[0, 750])
    with pytest.raises(ValueError, match="Invalid evidence") as err:
        study.grade(REFERENCE, receipt, INPUT, PLAN)
    assert "private input" not in str(err.value)
    false = sample()
    false["result"]["frames"] = 5
    with pytest.raises(ValueError, match="Invalid evidence"):
        study.grade(REFERENCE, false, INPUT, PLAN)


def test_equal_match_counts_can_hide_non_overlapping_reaches():
    def row(a, b):
        return {"labeled": 2, "native": {"exact": a}, "chosen": {"exact": b}}

    result = study.paired([row([0], [1]), row([0], [0, 1]), row([], [])], "chosen", "exact")
    assert result == {
        "both": 1,
        "native_only": 1,
        "stills_only": 2,
        "neither": 2,
        "people_native_more": 0,
        "people_stills_more": 1,
        "people_tied": 2,
    }


def test_published_arithmetic_rejects_inconsistent_counts():
    data = json.loads((study.ROOT / study.REPORT).read_bytes())
    baseline = json.loads((study.ROOT / study.REFERENCE).read_bytes())
    assert study.audit() == data["native"]
    for field in ("reported", "usable", "covered"):
        changed = deepcopy(data)
        changed["native"][field] += 100
        with pytest.raises(ValueError):
            study.verify(changed, baseline, study.protocol_hash())
    for mode in ("exact", "tolerant"):
        changed = deepcopy(data)
        changed["paired"]["chosen"][mode]["both"] += 1
        with pytest.raises(ValueError):
            study.verify(changed, baseline, study.protocol_hash())
