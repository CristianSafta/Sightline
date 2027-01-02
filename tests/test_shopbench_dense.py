"""Cross-check the two clocks without requiring local model weights or a GPU."""

import json

from scripts.shopbench_dense import DENSE, DOCS


def test_every_frame_results_preserve_shared_predictions_and_coverage():
    dense = json.loads(DENSE.read_bytes())
    regular = json.loads((DOCS / "shopbench-dev.json").read_bytes())
    hand = json.loads((DOCS / "shopbench-hand.json").read_bytes())
    assert dense["manifest_sha256"] == regular["manifest_sha256"] == hand["manifest_sha256"]
    assert dense["split"] == "dev" and dense["overall"]["clips"] == 144
    assert set(dense["tags"]) == set(regular["tags"])
    assert dense["frames"] == 17682
    assert dense["overall"]["eligible"] + dense["excluded"]["ignore"] == dense["frames"]
    for name, shared in dense["overlap"].items():
        assert shared["common"] == shared["identical"] == 1728
        assert shared["opening"] == 144
        assert dense["phases"]["opening"][name]["hits"] == hand["phases"]["opening"][name]["hits"]
        for row in (dense["overall"], *dense["tags"].values()):
            assert 0 <= row[name]["hits"] <= row[name]["answered"] <= row["eligible"]
            assert row[name]["hits"] + row[name]["false_away"] <= row[name]["answered"]


def test_action_windows_do_not_double_count_subset_frames():
    dense = json.loads(DENSE.read_bytes())
    phases = dense["phases"]
    main = [phases[k] for k in ("opening", "approach", "attempt", "grip", "other")]
    assert sum(g["samples"] for g in main) + sum(dense["excluded"].values()) == dense["frames"]
    assert phases["approach"]["samples"] + phases["attempt"]["samples"] == 3016
    assert phases["grip"]["samples"] == 5575
    assert phases["conflict"]["samples"] == 50 and phases["moving_conflict"]["samples"] == 27
    assert phases["before_motion"]["visits"] == 132
    assert phases["before_motion"]["samples"] == 2079
    assert phases["before_motion"]["gazelle"]["hits"] == 0
    assert dense["any_before_motion"] == {"gazelle": 0, "page": 89}
    for row in phases.values():
        assert row["visits"] <= row["samples"] and row["distinct_frames"] <= row["samples"]
        for name in dense["overlap"]:
            model = row[name]
            assert model["away"] + model["mapped"] + model["unclear"] == row["samples"]
            assert model["hits"] + model["wrong_product"] <= model["mapped"]
