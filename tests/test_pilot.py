"""The downstream scorer recomputes a paired panel instead of trusting export metrics."""

import copy
import json

import pytest

from scripts.pilot import Sample, cell, load_pairs, metric_table, rehearsal, summarize
from sightline.astra.protocol import MODEL
from sightline.contracts import Analysis, Layout
from sightline.export import export_run
from sightline.media import Movie
from sightline.storage import Store, uid


def test_partial_and_unknown_windows_and_discordant_coverage():
    rows = [
        Sample("p01", "turn", 500, "A1", "A2", "A1"),
        Sample("p01", "turn", 500, "unknown", "off", "B3"),
        Sample("p01", "turn", 250, "off", "A1", "unknown"),
        Sample("p02", "turn", 500, "A1", "A1", "A2"),
        Sample("p02", "turn", 250, "B1", "unknown", "B1"),
    ]
    result = metric_table(rows, "zone")
    assert result["scorable_ms"] == 1500 and result["excluded_ms"] == 500
    assert result["shared_answers"] == 2
    assert result["paired_correct_time_difference"] == pytest.approx(1 / 6, abs=0.000001)
    assert result["baseline"]["false_shelf"] == 1
    assert result["baseline"]["coverage"] == result["candidate"]["coverage"] == 0.75
    assert result["baseline"]["joint_accuracy"] == result["candidate"]["joint_accuracy"] == 0.5
    assert result["candidate"]["share_error"]["A1"] == pytest.approx(-1 / 3, abs=0.000001)
    assert result["candidate"]["share_error_interval"]["A1"] == [-0.666667, 0.0]
    assert result["candidate"]["share_error_interval"]["B1"] is None
    assert result["candidate"]["excluded_predictions_ms"]["B3"] == 500
    assert sum(result["baseline"]["excluded_predictions_ms"].values()) == result["excluded_ms"]
    assert result["shelf_ms"] == 1250
    assert result["candidate"]["shelf_correct_time_share"] == 0.6
    assert result["candidate"]["shelf_correct_time_interval"] == [0.333333, 1.0]
    assert result["participant_interval"] == [-0.333333, 0.666667]
    assert metric_table(rows, "row")["candidate"]["correct"] == 3
    assert metric_table(rows, "bay")["baseline"]["correct"] == 2
    assert cell("B2", "column") == "2" and cell("off", "bay") == "off"


def test_abstention_is_never_an_accurate_off_shelf_call():
    rows = [Sample("p01", "steady", 500, "off", "unknown", "off")]
    data = metric_table(rows, "bay")
    assert data["participant_interval"] is None
    assert data["shared_answers"] == 0
    assert data["baseline"]["joint_accuracy"] is None
    assert data["baseline"]["accuracy"] is None
    assert data["baseline"]["correct_time_share"] == 0
    assert data["candidate"]["correct_time_share"] == 1
    assert data["candidate"]["shelf_coverage"] is None
    assert data["candidate"]["max_abs_share_error"] is None
    assert data["candidate"]["clip_errors"]["mean_max_abs_share_error"] is None


def test_opposite_region_errors_cancel_in_the_pool_but_both_leaders_are_wrong():
    rows = []
    for group, a, b in (("p01", "A1", "A2"), ("p02", "A2", "A1")):
        rows.extend(
            [
                Sample(group, "steady", 500, a, b, b),
                Sample(group, "steady", 500, a, b, b),
                Sample(group, "steady", 500, a, b, a),
                Sample(group, "steady", 500, b, b, b),
                Sample(group, "steady", 500, "off", "off", "off"),
            ]
        )
    report = metric_table(rows, "zone", zones=["A1", "A2", "A3"])
    candidate = report["candidate"]
    assert report["participant_interval"] == [0.2, 0.2]
    assert report["region_support"]["A1"] == {"reference_ms": 2000, "groups": 2}
    assert report["region_support"]["A3"] == {"reference_ms": 0, "groups": 0}
    assert candidate["max_abs_share_error"] == 0
    assert candidate["share_error_interval"]["A1"] == [-0.4, 0.4]
    assert candidate["share_error_interval"]["A3"] is None
    assert candidate["clip_errors"]["leader"]["different"] == 2
    assert candidate["clip_errors"]["leader"]["matched"] == 0
    assert candidate["clip_errors"]["mean_max_abs_share_error"] == 0.4
    assert candidate["clip_errors"]["p90_max_abs_share_error"] == 0.4
    assert metric_table(rows, "row")["candidate"]["clip_errors"]["leader"] is None


def test_leader_counts_separate_ties_and_abstentions_with_one_clip_per_condition():
    rows = [
        Sample("p01", "turn", 500, "A1", "A1", "A1"),
        Sample("p01", "turn", 500, "A2", "A2", "A2"),
        Sample("p01", "steady", 500, "A1", "A1", "A1"),
        Sample("p01", "steady", 500, "A1", "A1", "A2"),
        Sample("p01", "occlusion", 250, "A2", "A2", "unknown"),
        Sample("p02", "turn", 250, "A1", "A1", "A1"),
        Sample("p02", "steady", 500, "off", "off", "A2"),
    ]
    report = metric_table(rows, "zone")
    assert report["groups"] == 2
    clips = report["candidate"]["clip_errors"]
    assert clips["clips_with_shelf_targets"] == 4
    assert clips["mean_max_abs_share_error"] == 0.375
    assert clips["leader"] == {
        "reference_ties": 1,
        "unique_references": 3,
        "matched": 1,
        "different": 0,
        "prediction_ties": 1,
        "no_prediction": 1,
    }


def test_good_overall_coverage_cannot_hide_abstention_on_every_control():
    rows = []
    for group in ("p01", "p02"):
        rows.extend([Sample(group, "turn", 500, "A1", "A1", "A1")] * 7)
        rows.append(Sample(group, "turn", 500, "off", "off", "unknown"))
    candidate = metric_table(rows, "zone")["candidate"]
    assert candidate["coverage"] == 0.875
    assert candidate["false_shelf_share"] == 0
    assert candidate["off_coverage"] == 0
    assert candidate["off_coverage_interval"] == [0, 0]
    assert candidate["shelf_coverage_interval"] == [1, 1]


def test_practice_panel_excludes_clip_and_group_identifiers():
    examples = list(rehearsal())
    data = summarize(examples, "zone", practice=True)
    assert data["primary"]["groups"] == 1
    assert data["primary"]["participant_interval"] is None
    assert data["methods"]["candidate"]["costed_clips"] == 0
    assert data["methods"]["candidate"]["estimated_usd_per_clip_minute"] is None
    raw = json.dumps(data)
    assert all(
        s not in raw
        for s in ("Chilled drinks", "animation", "windows", "digest", "media_id", "observation")
    )
    with pytest.raises(ValueError, match="synthetic"):
        summarize(examples, "zone")
    with pytest.raises(ValueError, match="Repeated"):
        summarize(examples + examples, "zone", practice=True)


def test_only_the_same_calibration_reference_and_samples_can_be_compared():
    group, condition, left, right = next(iter(list(rehearsal())))
    left["run"]["metrics"] = {"correct": -5}

    def joined(a, b):
        return summarize([(group, condition, a, b)], "zone", practice=True)

    assert joined(left, right)["primary"]["baseline"]["correct"] >= 0
    for field in ("revision", "reference", "windows"):
        changed = copy.deepcopy(right)
        changed[field] = None
        with pytest.raises(ValueError, match="same study"):
            joined(left, changed)
    with pytest.raises(ValueError, match="different completed"):
        joined(left, left)


def mock_pair(key="a"):
    """Exercise the direct-run parser with fabricated records, never a live request."""
    _, _, a, b = next(case for case in list(rehearsal()) if case[1] == "turn")
    for data in (a, b):
        data["revision"] = data["first_enqueue_revision"] = 1
        data["reference_kind"] = "review"
        data["media"].update(demo=False, digest=key * 64)
        data["run"].update(
            bundled=False, reference_revision_at_enqueue=1, reference_complete_at_enqueue=True
        )
        data["run"]["result"]["metadata"].pop("fixture_key")
    b["run"].update(method="astra", elapsed_ms=5400)
    b["run"]["result"].update(
        model=MODEL,
        metadata={
            "source": "openai",
            "resolved_model": MODEL,
            "cost_usd": 0.55,
            "nearest_frame_ms": [(start + end) // 2 for start, end in b["windows"]],
            "verified_frames": True,
            "video_reads": 1,
            "full_frames": len(b["windows"]),
            "remote_deleted": True,
        },
    )
    return a, b


def test_pilot_manifest_operating_metrics_and_boundaries(tmp_path):
    root = tmp_path / "panel"
    root.mkdir()
    rows = []
    for code, digest in (("p10", "a"), ("p20", "b")):
        pair = mock_pair(digest)
        paths = [code + "-" + str(i) + ".json" for i in range(2)]
        for path, data in zip(paths, pair, strict=True):
            (root / path).write_text(json.dumps(data))
        rows.append(dict(participant=code, condition="turn", baseline=paths[0], candidate=paths[1]))
    plan = root / "plan.json"
    plan.write_text(json.dumps({"level": "bay", "clips": rows}))
    level, pairs = load_pairs(plan)
    pairs = list(pairs)
    result = summarize(pairs, level)
    assert result["timed_reviews"]["clips_without_cue_record"] == 2
    assert result["timed_reviews"]["agreement"] is None
    assert result["primary"]["level"] == "bay"
    assert result["primary"]["groups_with_off_shelf_controls"] == 2
    assert result["primary"]["off_shelf_resamples"] == 10000
    candidate = result["primary"]["candidate"]
    assert candidate["off_samples"] == 6
    assert candidate["false_shelf_share"] == candidate["false_shelf"] / 6
    assert candidate["false_shelf_interval"] is not None
    assert candidate["coverage_interval"] == [candidate["coverage"]] * 2
    assert result["methods"]["candidate"]["estimated_usd_per_clip_minute"] == 1.65
    assert result["methods"]["candidate"]["runtime_ms_per_clip_minute"] == 16200
    assert all(
        value not in json.dumps(result) for value in ("p10", "p20", "Chilled", "digest", "fixture_key")
    )
    pairs[1][3]["run"]["result"]["metadata"]["resolved_model"] = MODEL + "-2026-12-25"
    with pytest.raises(ValueError, match="pool"):
        summarize(pairs, level)
    rows[0]["candidate"] = "../other.json"
    plan.write_text(json.dumps({"level": "bay", "clips": rows}))
    with pytest.raises(ValueError, match="directory"):
        list(load_pairs(plan)[1])


def test_pilot_excludes_movement_from_agreement_and_rejects_changed_or_development_cues():
    a, b = mock_pair()
    states = ["unknown", "A1", "off", "A1", "A1"] * 8
    states[1:4] = ["unknown"] * 3
    cue = dict(
        schema="sightline-cues/1",
        condition="turn",
        cohort="held-out",
        reviews=2,
        agreed_held=30,
        agreed_unknown=1,
        disputed=1,
        supported=30,
        scorable=29,
        revision=1,
    )
    for item in (a, b):
        item["cue_review"] = cue
        item["reference"] = states
    data = [("p12", "turn", a, b)]
    assert summarize(data, "bay")["timed_reviews"] == dict(
        clips=1,
        clips_without_cue_record=0,
        double_reviewed_clips=1,
        double_reviewed_holds=32,
        agreed_held=30,
        agreed_unknown=1,
        disputed=1,
        additional_exclusions=1,
        agreement=0.96875,
    )
    for patch in [
        {"condition": "steady"},
        {"cohort": "development"},
        {"cohort": "practice"},
        {"scorable": 30},
        {"disputed": 2},
        {"revision": 2},
        {"reviews": 1},
        {"supported": True},
    ]:
        a["cue_review"] = b["cue_review"] = cue | patch
        with pytest.raises(ValueError):
            summarize(data, "bay")
    a["cue_review"] = b["cue_review"] = cue
    states[0], states[4] = states[4], states[0]
    with pytest.raises(ValueError, match="half-seconds"):
        summarize(data, "bay")


def test_pilot_withholds_off_intervals_without_independent_controls():
    rows = [
        Sample("p01", "turn", 500, "off", "unknown", "B3"),
        Sample("p02", "turn", 500, "A1", "unknown", "A2"),
    ]
    result = metric_table(rows, "zone")
    assert result["candidate"]["false_shelf_interval"] is None
    assert result["baseline"]["off_answers"] == 0
    assert result["baseline"]["false_shelf_share"] == 0
    assert metric_table(rows[1:], "row")["candidate"]["false_shelf_share"] is None


def test_pilot_rejects_non_direct_runs_bad_costs_and_unreviewed_samples():
    left, right = mock_pair()
    records = [("p07", "turn", left, right)]
    right["run"]["method"] = "manual"
    with pytest.raises(ValueError, match="direct"):
        summarize(records, "zone")
    right["run"]["method"] = "astra"
    right["run"]["result"]["metadata"]["cost_usd"] = True
    with pytest.raises(ValueError, match="cost"):
        summarize(records, "zone")
    left["reference"][0] = right["reference"][0] = None
    with pytest.raises(ValueError, match="Review"):
        summarize(records, "zone")


def test_pilot_rejects_relabelled_runs_and_missing_or_legacy_review_history():
    pair = mock_pair()
    for arm in (0, 1):
        for key, value in (
            ("first_enqueue_revision", -1),
            ("first_enqueue_revision", None),
            ("first_enqueue_revision", True),
            ("reference_revision_at_enqueue", None),
            ("reference_revision_at_enqueue", 0),
            ("reference_complete_at_enqueue", False),
            ("reference_complete_at_enqueue", 1),
        ):
            a, b = copy.deepcopy(pair)
            study = (a, b)[arm]
            obj = study if key == "first_enqueue_revision" else study["run"]
            if value is None:
                obj.pop(key)
            else:
                obj[key] = value
            with pytest.raises(ValueError, match="first run"):
                summarize([("p01", "turn", a, b)], "zone")
    for study in pair:
        study["revision"] += 1
        study["run"]["reference_revision_at_enqueue"] += 1
    with pytest.raises(ValueError, match="first run"):
        summarize([("p01", "turn", *pair)], "zone")


def test_pilot_requires_direct_arms_in_the_registered_order():
    a, b = mock_pair()
    with pytest.raises(ValueError, match="baseline"):
        summarize([("p01", "turn", b, a)], "zone")
    rerun = copy.deepcopy(a)
    rerun["run"]["id"] += "-retry"
    with pytest.raises(ValueError, match="candidate"):
        summarize([("p01", "turn", a, rerun)], "zone")


def test_two_fresh_exports_with_matching_but_late_revisions_are_rejected(tmp_path):
    a, b = mock_pair()
    store = Store(tmp_path)
    mid = uid()
    store.add_media(mid, Movie(320, 180, 20000, "a" * 64, 8))
    sid = store.create_study(mid, "Test", Layout.model_validate(a["layout"]))
    store.reference(sid, 0, a["reference"])
    ids = []
    for case in (a, b):
        rid = store.enqueue(sid, case["run"]["method"])
        store.finish(rid, 100, result=Analysis.model_validate(case["run"]["result"]))
        ids.append(rid)

    def evaluate():
        study = store.detail(sid)
        pair = [export_run(study, rid) for rid in ids]
        return summarize([("p01", "turn", *pair)], "zone")

    assert evaluate()["primary"]["groups"] == 1
    store.reference(sid, 1, ["off"] * len(a["reference"]))
    with pytest.raises(ValueError, match="first run"):
        evaluate()


def test_pilot_receipts_reject_unverified_answers_but_count_missing_evidence_and_cleanup():
    a, b = mock_pair()
    result = b["run"]["result"]
    meta = result["metadata"]
    index = next(i for i, z in enumerate(a["reference"]) if z != "unknown")
    rows = [("p01", "turn", a, b)]
    obs = result["observations"][index]
    obs["zone"] = "A1"
    times = meta["nearest_frame_ms"]
    for invalid in (True, obs["start_ms"] + 124, obs["end_ms"], None):
        times[index] = invalid
        with pytest.raises(ValueError, match="frame"):
            summarize(rows, "zone")
    meta.update(verified_frames=False, remote_deleted=False, cleanup_warning="private-warning")
    with pytest.raises(ValueError, match="confirmed full frame"):
        summarize(rows, "zone")
    obs["zone"] = "unknown"
    times[a["reference"].index("unknown")] = None
    result["observations"][a["reference"].index("unknown")]["zone"] = "unknown"
    report = summarize(rows, "zone")
    assert report["methods"]["candidate"]["resolved_model"] == MODEL
    assert report["methods"]["candidate"]["receipts"] == {
        "samples": 40,
        "missing_frame_samples": 2,
        "missing_scorable_frame_samples": 1,
        "clips_with_missing_frames": 1,
        "clips_without_confirmed_deletion": 1,
    }
    assert "private-warning" not in json.dumps(report)
    for key, value in (
        ("video_reads", 0),
        ("full_frames", 37),
        ("nearest_frame_ms", None),
        ("nearest_frame_ms", times[:-1]),
    ):
        previous = meta[key]
        meta[key] = value
        with pytest.raises(ValueError, match="frame"):
            summarize(rows, "zone")
        meta[key] = previous
