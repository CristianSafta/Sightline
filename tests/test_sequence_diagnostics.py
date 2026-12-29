import json
from copy import deepcopy
from pathlib import Path

import pytest

from scripts.sequence_diagnostics import assignment_counts, joint
from sightline.research import transfer, validate_strata


def test_missing_labels_have_no_contribution_to_scores():
    counts = assignment_counts(["A1", "A2", "off", "off", "unknown"], ["A1", "off"])
    assert counts["unlabelled"] == dict(cell=1, off=1, unknown=1, total=3)
    with pytest.raises(ValueError):
        assignment_counts(["A1"], ["A2"])


def test_splits_resample_whole_people_and_handle_empty_controls():
    rows = [
        dict(subject=p, target=target, astra=a, tracked=g)
        for p, target, a, g in [
            (0, "off", "A1", "off"),
            (0, "off", "A1", "off"),
            (1, "A1", "A1", "off"),
            (2, "B1", "B1", "B1"),
            (3, "A2", "unknown", "A2"),
            (4, "off", "off", "unknown"),
        ]
    ]
    all = joint(rows, "tracked", "all")
    assert all["astra_only"] == 1 and all["gaze_only"] == 2
    assert all["both_correct"] == 1 and all["answered"] == 4
    assert all["contributing_participants"] == 3
    assert all["difference_ci"] == [-1.0, 1.0]
    assert joint(rows, "tracked", "all") == all
    off = joint(rows, "tracked", "off")
    assert off["answered"] == 2 and off["contributing_participants"] == 1
    assert off["difference_ci"] is None and 0 < off["valid_draws"] < 10000
    empty = joint(rows[:2], "tracked", "on")
    assert empty["answered"] == empty["valid_draws"] == 0 and empty["difference_ci"] is None
    with pytest.raises(ValueError):
        joint(rows, "tracked", "bad")


def test_public_record_matches_archived_choices_and_counts():
    root = Path(__file__).resolve().parents[1]
    study = transfer(root)
    data = study["diagnostics"]
    record = json.loads((root / "docs" / "sequence-choices.json").read_bytes())
    all_choices = [item for block in record["blocks"] for seq in block for item in seq]
    assert data["predictions"]["astra"]["all"] == assignment_counts(all_choices, [])["all"]
    assert data["predictions"]["astra"]["unlabelled"] == dict(total=93, off=55, cell=32, unknown=6)
    det = data["strata"]["detector"]
    assert det["off"]["answered"] == 51 and det["off"]["contributing_participants"] == 7
    assert det["off"]["astra_correct"] == 27 and det["off"]["gaze_correct"] == 38
    assert det["off"]["difference_ci"][1] < 0 < det["on"]["difference_ci"][0]
    altered = deepcopy(data)
    altered["strata"]["flow"]["on"]["answered"] += 1
    with pytest.raises(ValueError):
        validate_strata(altered, study["transfer"], study["updated"])
    altered = deepcopy(data)
    altered["predictions"]["astra"]["unlabelled"]["off"] += 1
    with pytest.raises(ValueError):
        validate_strata(altered, study["transfer"], study["updated"])
