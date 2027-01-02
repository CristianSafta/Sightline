"""Check the PaGE comparison without requiring models, private clips or API access."""

import json

import pytest

from scripts.encounter_page import (
    CHECKS,
    DEMO,
    OUTPUT,
    SCRIPTS,
    canonical_results,
    compare_film,
    load,
    load_study,
)
from sightline.encounters.models import TICKS, Reading


def test_replay_normalizes_optional_fields_but_keeps_changes_to_evidence():
    original = load(OUTPUT)
    normalized = canonical_results(original)
    current = load(OUTPUT)
    sample = current["films"]["A"]["predictions"]["gaze"][0]
    sample["basis"] = None
    assert canonical_results(current) == normalized
    sample["ms"] += 1
    assert canonical_results(current) != normalized
    current = load(OUTPUT)
    current["films"]["A"]["scores"]["common"] -= 1
    assert canonical_results(current) != normalized
    assert original == load(OUTPUT)


@pytest.mark.parametrize("case", sorted(SCRIPTS))
def test_scripted_page_metrics_share_actual_frames(case):
    result = load(OUTPUT)["films"][case]
    film = load_study().films[case]
    script = load(DEMO / (SCRIPTS[case] + ".json"))
    page = Reading.model_validate_json(json.dumps(result["predictions"])).checked(
        script["duration_ms"], "local"
    )
    assert page.model == "PaGE" and page.frames == TICKS
    assert [s.head for s in page.gaze] == [s.head for s in film.local.gaze]
    assert result["scores"] == compare_film(film, script, page)
    assert result["scores"]["methods"].keys() == {"video", "stills", "local", "page"}
    assert result["scores"]["common"] <= result["scores"]["common_schedule"]
    with pytest.raises(ValueError, match="different film"):
        compare_film(film, script | {"sha256": "0" * 64}, page)


def test_fields_publish_only_aggregate_coverage_for_the_original_clips():
    records = load(OUTPUT)
    assert records.keys() == {"films", "fields"}
    assert records["films"].keys() == SCRIPTS.keys()
    rows = records["fields"]
    assert rows.keys() == {r["scene"] for r in load(CHECKS)["rows"]}
    for values in rows.values():
        assert values.keys() == {"target", "away", "unclear"}
        assert all(type(n) is int and n >= 0 for n in values.values())
        assert sum(values.values()) == TICKS
