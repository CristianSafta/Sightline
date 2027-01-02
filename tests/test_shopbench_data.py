"""Check the design independently of rendering. Exercise real references when the data is installed."""

import json
from collections import Counter, defaultdict
from math import hypot

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from scripts import shopbench_score
from scripts.shopbench_study import SUMMARY, study
from sightline.encounters import shopbench
from sightline.encounters.models import Event, Reading, Sample, sample_times
from sightline.storage import Missing
from tools.scene.shopbench.director import CAST, DATA, SIZE, STORIES, Visit, visits
from tools.scene.shopbench.verify import verify_motion


def test_each_shopper_has_all_scenarios_and_only_one_split():
    design = list(visits())
    assert len(set(CAST)) == len(STORIES) == 24
    assert len({v.id for v in design}) == len(design) == 576
    assert {(v.rig, v.scenario) for v in design} == {(r, s) for r in CAST for s in STORIES}
    assert Counter(v.split for v in design) == {"dev": 144, "test": 432}
    assert set(v.rig for v in design if v.split == "dev").isdisjoint(
        v.rig for v in design if v.split == "test"
    )
    assert Counter(v.first for v in design if v.actions) == {0: 264, 1: 264}
    assert sum("no_lift" in v.tags for v in design) == 168
    assert sum("multi_action" in v.tags for v in design) == 288
    assert {e["kind"] for v in design for e in v.events} == set(shopbench_score.KINDS)


def test_pairs_share_the_clock_and_opening_pose_but_have_distinct_outcomes():
    pairs = defaultdict(list)
    for v in visits():
        if v.pair:
            pairs[v.pair].append(v)
    assert len(pairs) == 96
    same_final_stock = 0

    def outcome(v):
        return [(e["kind"], e["product"]) for e in v.events if e["kind"] in {"lift", "return", "held"}]

    for a, b in pairs.values():
        assert (a.split, a.rig, a.frames, a.fork) == (b.split, b.rig, b.frames, b.fork)
        assert outcome(a) != outcome(b)
        same_final_stock += a.products == b.products
        for f in (0, a.fork - 1):
            for key in ("point", "wrist", "params"):
                np.testing.assert_array_equal(a.pose(f)[key], b.pose(f)[key])
    # A temporary lift and return is invisible in the final inventory.
    assert same_final_stock == 24


with_data = pytest.mark.skipif(
    not (DATA / "manifest.json").exists(), reason="ShopBench video bundle supplied separately"
)


@with_data
def test_reference_readings_recover_every_eligible_answer():
    """Round-trip through Sightline's actual input validation and scorer without calling any model."""
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    assert len(manifest["cases"]) == 576
    radius = hypot(*SIZE) * 0.05
    total = Counter()
    for c in manifest["cases"]:
        ref = shopbench_score._reference(DATA, c)
        ticks = sample_times(c["duration_ms"])
        frames = {g["ms"]: g for g in ref["gaze"]}
        points = [
            Sample(ms=t, state="unclear" if g["state"] == "ignore" else g["state"], x=g["x"], y=g["y"])
            for t, g in frames.items()
            if t in ticks
        ]
        claims = [
            Event(
                kind=e["kind"],
                product=e["product"],
                ms=e["start_ms"],
                evidence_ms=[e["start_ms"]],
                detail="Test",
            )
            for e in ref["events"]
        ]
        oracle = Reading(model="reference", gaze=points, events=claims, frames=len(points))
        r = shopbench_score._reading(oracle.model_dump_json().encode(), c)
        gaze = shopbench_score.gaze(frames, r, ticks, SIZE, radius)
        assert gaze["hits"] == gaze["eligible"]
        result = shopbench_score.actions(ref, r.events)
        assert result.exact_path and result.outcomes and not result.missed and not result.extra
        assert result.matched == result.expected
        total.update(result.matched)
        decision = shopbench_score.link(ref, r, SIZE, radius)
        assert decision == ("hit" if ref["first_reach"] else "ineligible"), c["id"]
    assert total.total() == 2688


@with_data
def test_audit_rejects_a_wrong_ending_or_shifted_target():
    v = Visit(0, "take")
    truth = json.loads((DATA / "truth" / f"{v.id}.json").read_bytes())
    verify_motion(truth, v)
    truth["gaze"][0]["x"] += 0.01
    with pytest.raises(ValueError, match="projection"):
        verify_motion(truth, v)
    truth["gaze"][0]["x"] -= 0.01
    truth["products"][0]["final"] = "basket"
    with pytest.raises(ValueError, match="product label mismatch"):
        verify_motion(truth, v)


@pytest.mark.skipif(not (DATA / "comparison.json").is_file(), reason="Separate recorded baselines")
def test_dashboard_replays_development_readings():
    assert study() == json.loads(SUMMARY.read_bytes())


def test_optional_viewer_only_serves_the_benchmark_files(tmp_path):
    from fastapi.responses import Response

    assert not shopbench.available(None) and not shopbench.available(tmp_path)
    folder = tmp_path / "shopbench"
    (folder / "videos").mkdir(parents=True)
    (folder / "truth").mkdir()
    (folder / "index.html").write_text("viewer")
    (folder / "gallery.js").write_text("untrusted")
    (folder / "manifest.json").write_text("{}")
    (folder / "videos/012345abcd67.mp4").write_bytes(b"synthetic")
    (folder / "truth/012345abcd67.json").write_bytes(b"{}")
    (folder / "truth/ignored.json").write_bytes(b"{}")
    assert shopbench.available(tmp_path)
    app = FastAPI()
    app.add_exception_handler(Missing, lambda *_: Response(status_code=404))
    app.include_router(shopbench.make_router(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1/api/shopbench/") as browser:
        assert browser.get("index.html").text == "viewer"
        assert browser.get("gallery.js").content == shopbench.VIEWER.read_bytes()
        assert browser.get("truth/012345abcd67.json").json() == {}
        assert browser.get("videos/012345abcd67.mp4", headers={"Range": "bytes=0-2"}).content == b"syn"
        assert browser.get("truth/ignored.json").status_code == 404
        assert browser.get("videos/012345abcd67.json").status_code == 404
