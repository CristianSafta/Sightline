"""Synthetic checks for ordering, isolation and scoring without publishing any records."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from scripts import retail_sequences as retail

BOX = (0.0, 0.0, 0.5, 0.5)
OTHER = (0.5, 0.5, 1.0, 1.0)


def test_data_reader_accepts_only_primitives():
    # Empty list, mark, two integers, bulk append, stop.
    assert retail._records(b"](K\x01K\x02e.") == [1, 2]
    for payload in (b"cbuiltins\nprint\n.", b"]R.", b"].trailing"):
        with pytest.raises(ValueError, match="Unsupported"):
            retail._records(payload)


def test_blind_inputs_require_only_the_pinned_head_index_and_jpegs(tmp_path, monkeypatch):
    index = tmp_path / "heads.json"
    data = json.dumps({"sessions": [{"subject": 1, "frames": [[BOX, "sha"], [None, "sha"]]}]}).encode()
    index.write_bytes(data)
    monkeypatch.setattr(retail, "INDEX", index)
    monkeypatch.setattr(retail, "INDEX_SHA", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(retail, "CACHE", tmp_path)
    (session,) = retail.sessions()
    assert [f.key for f in session.frames] == [(1, 1), (1, 2)]
    assert [f.head for f in session.frames] == [BOX, None]
    images = tmp_path / "images" / "1"
    images.mkdir(parents=True)
    (images / "1.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Cached JPEG"):
        session.frames[0].rgb()
    index.write_bytes(data + b" ")
    with pytest.raises(ValueError, match="head index"):
        retail.sessions()


def test_head_coordinates_check_original_pixels_and_metadata():
    row = {"head": {"bounding_box": [0.5, 0.5, 0.5, 0.5]}}
    record = {"ann": {"hbox": [320, 240, 640, 480]}, "width": 640, "height": 480}
    assert retail._head(row, record) == OTHER
    record["ann"]["hbox"][0] += 1
    with pytest.raises(ValueError, match="does not match"):
        retail._head(row, record)
    record["ann"]["hbox"][0] = 640
    row["head"]["bounding_box"] = [1, 0.5, 0, 0.5]
    with pytest.raises(ValueError, match="Invalid"):
        retail._head(row, record)


def test_numeric_filename_join_and_gaze_scoring_are_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(retail, "CACHE", tmp_path)
    monkeypatch.setattr(retail, "_sources", lambda download: None)
    record = {"filename": "1/123456/12.jpg", "gaze_cx": 320, "gaze_cy": 120}
    monkeypatch.setattr(retail, "_records", lambda _: [record])
    oid = {"$oid": "test"}
    samples = [{"_id": oid, "subject_id": 1, "session_id": "123456"}]
    row = {
        "_sample_id": oid,
        "frame_number": 4,
        "gaze_target": {"keypoints": [{"points": [[0.5, 0.25]]}]},
    }
    (tmp_path / "samples.json").write_text(json.dumps({"samples": samples}))
    path = tmp_path / "frames.json"
    path.write_text(json.dumps({"frames": [row]}))
    with ZipFile(tmp_path / retail.ARCHIVE, "w") as z:
        z.writestr(retail.ORIGINAL, b"")
        for stem in (0, 12, 4, 8):
            z.writestr(f"{retail.PREFIX}1/123456/{stem}.jpg", b"")
    assert retail.targets() == {(1, 4): (0.5, 0.25)}
    record["gaze_cy"] = 121
    with pytest.raises(ValueError, match="Target disagrees"):
        retail.targets()
    row["frame_number"] = 2
    path.write_text(json.dumps({"frames": [row]}))
    with pytest.raises(ValueError, match="Unknown or repeated"):
        retail.targets()


def test_seed_once_advance_unlabelled_frames_and_score_only_subsequent_labels(monkeypatch):
    calls = []

    class Tracker:
        def __init__(self, image, head, fps):
            calls.append((int(image[0, 0]), head, fps))

        def advance(self, image):
            calls.append(int(image[0, 0]))
            return None if image[0, 0] == 4 else BOX

    monkeypatch.setattr(retail, "HeadTrack", Tracker)
    monkeypatch.setattr(retail.Frame, "rgb", lambda f: np.full((2, 2, 3), f.number, np.uint8))
    heads = [None, BOX, None, BOX, OTHER, None, BOX, None]
    frames = tuple(retail.Frame((1, n), head, "") for n, head in enumerate(heads, start=1))
    assert not hasattr(frames[0], "target")
    scores = retail.track(retail.Session(1, 9, frames))
    assert calls == [(2, BOX, 10), 3, 4, 5, 6, 7, 8]
    assert [s.tracked for s in scores] == [None, 0.0, 1.0]
    assert [s.early for s in scores] == [True, False, False]
    assert [s.stationary for s in scores] == [1.0, 0.0, 1.0]


def test_omission_diagnostic_distinguishes_last_internal_and_ambiguous_frames():
    original = np.arange(4, dtype=np.int16)[:, None, None]
    for omitted in (0, 1, 3):
        assert retail._best_omission(original, np.delete(original, omitted, axis=0)) == omitted
    assert retail._best_omission(original * 0, original[:-1] * 0) is None
    with pytest.raises(ValueError, match="exactly one"):
        retail._best_omission(original, original[:-2])


def test_iou_threshold_is_strict_and_withheld_keeps_its_denominator():
    assert retail.iou(BOX, OTHER) == 0
    assert retail.iou(BOX, (0, 0, 0.25, 0.5)) == 0.5
    items = [retail.Score(1, True, iou, 1.0 if iou is None else 0.0) for iou in (None, 0.5, 0.75)]
    metrics = retail.aggregate(items)
    assert metrics["scored"] == 3
    assert metrics["returned"] == 2
    assert metrics["coverage"] == 0.66667
    assert metrics["iou_gt_0_5"] == 1
    assert metrics["fraction_returned"] == 0.5
    assert metrics["fraction_all"] == 0.33333
    assert metrics["mean_iou_returned"] == 0.625
    assert metrics["stationary_fraction_all"] == 0.33333
    assert metrics["stationary_fraction_returned"] == 0
    empty = retail.aggregate(items[:1])
    assert empty["mean_iou_returned"] is empty["fraction_returned"] is None
    assert empty["coverage"] == empty["fraction_all"] == 0.0


def test_public_aggregates_reconcile_without_private_data():
    path = Path(__file__).resolve().parents[1] / "docs/retail-sequences.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    audit = report["audit"]
    assert audit["subjects"] == 11
    assert audit["sessions"] == audit["seeds"] == 42
    assert audit["matched_head_annotations"] == 3922
    assert audit["session_jpegs"] == audit["distinct_session_jpegs"] == 4658
    assert audit["matched_head_annotations"] == audit["seeds"] + report["all"]["scored"]
    assert (
        audit["advanced"]
        == report["all"]["scored"] + audit["unlabelled_internal"] + audit["after_last_label"]
    )
    assert audit["session_jpegs"] == audit["advanced"] + audit["before_seed"] + audit["seeds"]
    for key in (
        "scored",
        "returned",
        "withheld",
        "iou_gt_0_5",
        "stationary_iou_gt_0_5",
        "stationary_hits_on_returned",
    ):
        assert report["all"][key] == report["early"][key] + report["late"][key]
    for key in ("all", "early", "late"):
        group = report[key]
        assert group["returned"] + group["withheld"] == group["scored"]
        assert group["fraction_all"] == round(group["iou_gt_0_5"] / group["scored"], 5)
        assert group["fraction_returned"] == round(group["iou_gt_0_5"] / group["returned"], 5)
