"""The hand comparison keeps missing answers, mapped points and scripted motion separate."""

import json
from pathlib import Path

import pytest

from scripts import shopbench_hand as hand
from sightline.encounters.models import Sample
from tools.scene.shopbench.director import DATA, ROOT

ANSWERS = ROOT / "docs/shopbench-hand.json"


def test_distance_and_destination_ask_different_questions():
    aim = dict(product="top", x=0.3, y=0.2)
    units = dict(top={"xy": (0.3, 0.2)}, bottom={"xy": (0.3, 0.8)})

    def point(x, y):
        return hand.classify(Sample(ms=0, state="target", x=x, y=y), aim, units)

    assert point(0.3, 0.3)["hits"] == 1  # 54 pixels vertically.
    far = point(0.4, 0.2)  # 96 pixels horizontally.
    assert far["closer_look"] == far["other_miss"] == 1 and not far["hits"]
    assert point(0.3, 0.8)["wrong_product"] == 1
    assert point(0.8, 0.7)["closer_other"] == 1 and not point(0.8, 0.7)["wrong_product"]
    assert point(0.3, 0.5)["ties"] == 1
    for state in ("away", "unclear"):
        assert hand.classify(Sample(ms=0, state=state), aim, units) == {state: 1}
    assert hand.classify(None, aim, units) == {"missing": 1}
    del units["bottom"]
    assert point(0.3, 0.2)["hits"] == 1 and not point(0.3, 0.2)["compared"]


def test_public_counts_reconcile_and_conflicts_exclude_future_reaches():
    report = json.loads(ANSWERS.read_bytes())
    groups = report["openings"]
    phases = report["phases"]
    assert (groups["matched"]["samples"], groups["crossed"]["samples"]) == (66, 60)
    assert sum(g["distinct_frames"] for g in groups.values()) == 120
    assert groups["matched"]["hand_proxy"] == {"eligible": 66, "hits": 66}
    assert groups["crossed"]["hand_proxy"] == {"eligible": 60, "hits": 0}
    assert groups["no_reach"]["hand_proxy"]["eligible"] == 0
    for g in [*groups.values(), *phases.values()]:
        for name in hand.MODELS:
            m = g[name]
            assert m["mapped"] + m["missing"] + m["unclear"] + m["away"] == g["samples"]
            assert m["hits"] + m["wrong_product"] + m["other_miss"] == m["mapped"]
            assert m["compared"] == m["closer_look"] + m["closer_other"] + m["ties"]
    ticks = sum(g["samples"] for k, g in phases.items() if k != "conflict")
    assert ticks + sum(report["excluded"].values()) == report["visits"] * 12
    full, observed = report["conflicts"]["full"], report["conflicts"]["sampled"]
    assert full["grip_conflicts"] == observed["grip_conflicts"] == 0
    assert full["approach_conflicts"] == 50 and full["after_onset"] == 27
    assert observed["approach_conflicts"] == phases["conflict"]["samples"] == 2
    assert observed["after_onset"] == observed["max_wrist_displacement_mm"] == 0
    assert observed["grip_targets"] == phases["grip"]["samples"]
    assert observed["approach_targets"] == phases["approach"]["samples"] + phases["attempt"]["samples"]


with_data = pytest.mark.skipif(
    not (DATA / "manifest.json").exists(), reason="ShopBench bundle supplied separately"
)


@with_data
def test_saved_readings_reproduce_development_report_only(monkeypatch):
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    allowed = {c["id"] for c in manifest["cases"] if c["split"] == "dev"}
    opened = set()
    original = Path.read_bytes

    def read(path):
        if path.parent == DATA / "truth":
            assert path.stem in allowed
            opened.add(path.stem)
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", read)
    assert hand.study() == json.loads(ANSWERS.read_bytes())
    assert opened == allowed


@with_data
def test_run_directories_count_incomplete_work_as_missing(tmp_path):
    digest = json.loads(ANSWERS.read_bytes())["manifest_sha256"]
    for name in hand.MODELS:
        directory = tmp_path / name
        directory.mkdir()
        stamp = directory / "_run.json"
        stamp.write_text(json.dumps(dict(variant=name, manifest_sha256=digest)))
    result = hand.study(tmp_path)
    for g in result["openings"].values():
        assert g["samples"] == g["gazelle"]["missing"] == g["page"]["missing"]
    stamp.write_text(json.dumps(dict(variant="gazelle", manifest_sha256=digest)))
    with pytest.raises(ValueError, match="page run"):
        hand.study(tmp_path)
