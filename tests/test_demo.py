"""Regression checks over the small distributable data. No network or model access."""

import json
from pathlib import Path
from shutil import copyfile

import pytest

from scripts.audit_release import audit_scene, audit_video_log
from scripts.video_review import normalize_log
from sightline.demo import install_demo, read_demo
from sightline.sensitivity import sensitivity
from sightline.storage import SAMPLES, Store

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"


def test_all_measured_scenes_install_once_in_the_expected_order(tmp_path):
    store = Store(tmp_path, DEMO)
    install_demo(store)
    install_demo(store)
    catalog = store.catalog()
    assert [s["id"] for s in catalog] == list(SAMPLES.values())
    for item in catalog:
        assert item["demo"] and item["reference_kind"] == "scripted"
        assert len(item["runs"]) == 4
        assert [r["source"] for r in item["runs"][:2]] == ["codex_video_review", "codex_frame_review"]
        assert [r["tracking"] for r in item["runs"][2:]] == ["detector", "flow"]
        audit_scene(store.path(item["media_id"]).parent, decode=False)
    data = sensitivity(store)
    pairs = {p["variant"]: p for p in data["pairs"]}
    assert set(pairs) == {"video", "frames", "flow", "detector"}
    for variant in ("video", "frames"):
        assert pairs[variant]["both_right"] == pairs[variant]["eligible"] == 31
        assert pairs[variant]["states"].count("transition") == 9
    assert pairs["flow"]["changed"] == 3
    assert pairs["detector"]["changed"] == 4
    assert pairs["detector"]["both_right"] == pairs["flow"]["both_right"] == 9
    assert pairs["flow"]["unchanged"] == 10 and pairs["detector"]["unchanged"] == 9
    assert pairs["detector"]["states"][19] == "changed"


@pytest.mark.parametrize("problem", ["bytes", "calibration", "duration", "reference"])
def test_demo_must_match_its_manifest_and_have_gapless_labels(tmp_path, problem):
    for name in ("scene.mp4", "manifest.json", "scene.json"):
        copyfile(DEMO / name, tmp_path / name)
    path = tmp_path / "scene.json"
    data = json.loads(path.read_bytes())
    if problem == "bytes":
        with (tmp_path / "scene.mp4").open("r+b") as f:
            f.write(b"oops")
    elif problem == "calibration":
        data["layout"]["names"]["A3"] = "Wrong item"
    elif problem == "duration":
        data["duration_ms"] -= 1
    else:
        # Even a gap between midpoints cannot be allowed.
        data["labels"][0]["end_ms"] -= 1
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="packaged"):
        read_demo(tmp_path)


def test_video_review_requires_evidence_on_the_entire_grid():
    _, clip, _, _ = read_demo(DEMO)
    times = [t / 1000 for t in range(0, clip.duration_ms, 250)]

    def notes(stamps):
        return {
            "metadata": dict(
                duration_seconds=20, width=1280, height=720, has_audio=False, source_fps=24
            ),
            "requested_midpoints_ms": clip.times_ms(),
            "pages": [
                {
                    "requested": dict(
                        window_seconds=[0, 20],
                        fps=4,
                        resolution={"width": 768, "height": 432},
                        modalities=["frames"],
                    ),
                    "returned": dict(
                        timestamp_basis="research_fps_grid",
                        frame_timestamps_seconds=stamps,
                        image_count=len(stamps),
                        reported_frame_count=len(stamps),
                    ),
                }
            ],
        }

    extra = notes([1.75, 3.75])["pages"][0]
    extra["requested"].update(
        window_seconds=[1.75, 20], fps=0.5, resolution={"width": 1280, "height": 720}
    )
    with_extra = notes(times)
    with_extra["pages"].append(extra)
    extra["returned"]["timestamp_basis"] = "source_pts"
    combined = normalize_log(with_extra, clip)
    assert combined["returned_image_count"] == 82 and combined["unique_frame_count"] == 80
    audit_video_log(clip, combined)
    without = notes([t for t in times if t != 1.75])
    without["pages"].append(extra)
    with pytest.raises(ValueError, match="full requested grid"):
        normalize_log(without, clip)
    log = normalize_log(notes(times), clip)
    audit_video_log(clip, log)
    assert log["returned_image_count"] == log["unique_frame_count"] == 80
    with pytest.raises(ValueError, match="full requested grid"):
        normalize_log(notes(times[1:]), clip)
    with pytest.raises(ValueError, match="timestamps"):
        normalize_log(notes([*times, 20.5]), clip)
    bad = notes(times)
    bad["metadata"]["has_audio"] = True
    with pytest.raises(ValueError, match="demo video"):
        normalize_log(bad, clip)
    log["returned_image_count"] += 1
    with pytest.raises(ValueError, match="inconsistent"):
        audit_video_log(clip, log)
