"""Check what the offline viewer publishes from a small synthetic clip."""

import hashlib
import json
import re

import pytest

from scripts.shopbench_gallery import TOKEN, build


@pytest.fixture
def dataset(tmp_path):
    video, truth = "videos/demo.mp4", "truth/demo.json"
    (tmp_path / "videos").mkdir()
    (tmp_path / "truth").mkdir()
    data = b"test media for the checksum only"
    (tmp_path / video).write_bytes(data)
    row = dict(
        id="demo",
        video=video,
        truth=truth,
        sha256=hashlib.sha256(data).hexdigest(),
        frames=12,
        duration_ms=1000,
        scenario="short_reach",
        shopper="S1",
        split="dev",
        tags=["</script><script>alert(0)</script>"],
    )
    manifest = dict(version=1, fps=12, width=960, height=540, cases=[row])
    gaze = [dict(ms=round(i * 1000 / 12), state="ignore") for i in range(12)]
    gaze[0].update(state="target", x=0.25, y=0, product="A")
    gaze[-1].update(state="away")
    record = dict(
        id="demo",
        gaze=gaze,
        events=[
            dict(kind="held", start_ms=917, end_ms=1000, product="A"),
            dict(kind="reach", start_ms=83, end_ms=250, product="A"),
        ],
        first_look="A",
        first_reach="A",
        products=[dict(id="A", name="Berry can", initial="upper", final="hand", aliases=["red"])],
        extra="not needed by the viewer",
    )
    return manifest, record


def write(root, manifest, record):
    (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "truth/demo.json").write_text(json.dumps(record), encoding="utf-8")


def test_offline_gallery_preserves_frames_and_half_open_windows(tmp_path, dataset):
    write(tmp_path, *dataset)
    page = build(tmp_path).read_text(encoding="utf-8")
    assert TOKEN not in page and "</script><script>alert" not in page
    assert "not needed by the viewer" not in page and str(tmp_path) not in page
    payload = re.search(r'<script type="application/json" id="dataset">(.*?)</script>', page)
    (case,) = json.loads(payload[1])["cases"]
    assert case["tags"] == dataset[0]["cases"][0]["tags"]
    assert case["video"] == "videos/demo.mp4" and case["truth"] == "truth/demo.json"
    assert case["gaze"] == [[0.25, 0, "A"]] + ["ignore"] * 10 + ["away"]
    assert case["products"][0]["final"] == "hand"
    assert [(e["first"], e["stop"]) for e in case["events"]] == [(1, 3), (11, 12)]
    assert build(tmp_path).read_text(encoding="utf-8") == page


@pytest.mark.parametrize("problem", ["external", "parent", "hash", "truth", "clock", "empty", "bounds"])
def test_reject_mismatched_references_before_writing(tmp_path, dataset, problem):
    manifest, truth = dataset
    row = manifest["cases"][0]
    match = {
        "external": "local videos",
        "parent": "local truth",
        "hash": "digest",
        "truth": "Reference",
        "clock": "clock",
        "empty": "window",
        "bounds": "outside",
    }
    if problem == "external":
        row["video"] = "https://example.org/video.mp4"
    elif problem == "parent":
        row["truth"] = "truth/../other.json"
    elif problem == "hash":
        row["sha256"] = "0" * 64
    elif problem == "truth":
        truth["id"] = "another"
    elif problem == "clock":
        truth["gaze"][1]["ms"] += 1
    elif problem == "empty":
        truth["events"][0]["start_ms"] = 918
    else:
        truth["gaze"][0]["x"] = -0.1
    write(tmp_path, *dataset)
    with pytest.raises(ValueError, match=match[problem]):
        build(tmp_path)
    assert not (tmp_path / "index.html").exists()
