"""Recount published openings offline, independently of both model installations."""

import json

import pytest
from PIL import Image

from scripts import shopbench_openings as probe
from sightline.gaze.detector import overlap


def records():
    return json.loads(probe.RECORDS.read_bytes())


def test_saved_peaks_reproduce_decisions_and_opening_denominators():
    data = records()
    summary = probe.summarize(data)
    assert summary == json.loads(probe.REPORT.read_bytes())
    assert len({r["normalized_rgb"] for r in data["openings"]}) == 120
    assert len([r for r in data["openings"] if len(r["ids"]) == 2]) == 24
    assert all(g["n"] == 20 for g in summary["by_shopper"].values())
    assert sum(g["n"] for g in summary["by_shelf"].values()) == 120
    assert summary["by_shopper"]["S01"]["multiple"] == 9
    assert summary["by_shelf"]["upper"]["page_hits"] == 50
    assert summary["by_shelf"]["lower"]["page_hits"] == 15
    for name, hits in (("gpu", 0), ("page", 69)):
        g = summary["methods"][name]
        assert g["hits"] == hits
        assert g["mapped"] + g["unclear"] + g["away"] + summary["multiple"] == 120
    assert summary["first_box"]["first"]["hits"] == 0
    assert summary["first_box"]["page_first"]["hits"] == 8
    for row in data["openings"]:
        if not row["head"]:
            assert len(row["boxes"]) == 2
            assert all(overlap(row["mesh"], box) > 0 for box in row["boxes"])


def test_offscreen_gate_is_not_the_only_reason_for_missing_points():
    rows = [r for r in records()["openings"] if r["head"]]
    assert len(rows) == 109
    visible = hidden = 0
    for row in rows:
        p = row["outputs"]["gpu"]
        assert p["state"] == row["outputs"]["cpu"]["state"]
        if p["state"] == "target":
            visible += 1
            assert (p["y"] - row["target"][1]) * 540 >= 99.5
        if probe.distance(probe.xy(p), row["target"]) <= probe.RADIUS:
            hidden += 1
            assert p["state"] == "away"
            assert p["in_frame"] < 0.5 and p["in_frame"] * p["strength"] < 0.14
    assert (visible, hidden) == (29, 26)


def test_matched_controls_keep_denominators_and_separate_moved_eyes():
    data = records()
    report = probe.summarize(data)
    controls = report["pairs"]
    assert {row["n"] for row in controls.values()} == {104}
    assert controls["same"]["raw"] == controls["other"]["raw_other"] == 104
    assert controls["same"]["hits"] == 88 and controls["other"]["other"] == 68
    assert controls["rest"]["hits"] == controls["other"]["hits"] == 0
    for r in data["openings"]:
        if r["other"] and r["head"]:
            assert probe.distance(r["target"], r["alternate"]) > probe.RADIUS
            assert probe.distance(r["other"], r["alternate"]) < probe.RADIUS
            assert r["eyes_changed_pixels"] > 0
    assert report["identical_head"]["same"]["n"] == 96
    assert report["redirect"]["eyes"]["unchanged_cell"] == 93
    assert report["redirect"]["page_turn"]["both"] == 37
    example = report["example"]
    assert example["id"] == "006b5fb34a5f" and example["product"] == "apple"
    for name in ("rest", "same", "other"):
        with Image.open(probe.ROOT / f"demo/encounters/shopbench-{name}.webp") as image:
            assert image.size == (960, 540)


def test_rejects_repeated_visits_missing_probes_and_changed_gates():
    data = records()
    target = next(r for r in data["openings"] if r["head"])
    p = target["outputs"]["gpu"]
    p["state"] = "unclear"
    with pytest.raises(ValueError, match="operating point"):
        probe.summarize(data)
    del target["outputs"]["gpu"]
    with pytest.raises(ValueError, match="probes"):
        probe.summarize(data)
    data["openings"][0]["ids"][0] = data["openings"][1]["ids"][0]
    with pytest.raises(ValueError, match="distinct openings"):
        probe.summarize(data)


@pytest.mark.skipif(not (probe.DATA / "manifest.json").exists(), reason="Optional ShopBench bundle")
def test_opening_cases_are_all_development_visits():
    cases, digest = probe.inputs()
    raw = records()
    assert raw["manifest_sha256"] == digest
    readings = probe.source_readings(cases, digest, probe.DATA, None)
    assert sorted(i for r in raw["openings"] for i in r["ids"]) == sorted(c["id"] for c in cases)
    for row in raw["openings"]:
        for key in row["ids"]:
            for method, model in (("gpu", "gazelle"), ("page", "page")):
                sample = readings[model][key]
                if row["head"]:
                    assert row["outputs"][method]["state"] == sample.state
                    if sample.state == "target":
                        assert probe.xy(row["outputs"][method]) == [sample.x, sample.y]
                else:
                    assert sample.reason == "Multiple possible heads in the picture."
