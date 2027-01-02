"""Check the private retail verifier on invented numeric data only."""

import json

import pytest

from scripts import encounter_retail as study
from scripts import retail_sequences as retail
from sightline.encounters.models import Reading, Sample, sample_times

BOX = (0.1, 0.1, 0.4, 0.4)
OTHER = (0.6, 0.6, 0.9, 0.9)


def test_paired_distances_omit_abstentions_only_from_the_plotted_denominator():
    rows = [
        study.Opportunity(1, Sample(ms=0, state="target", x=0.125, y=0.5, head=BOX), BOX, (0, 0.5)),
        study.Opportunity(1, Sample(ms=83, state="target", x=0, y=0.5, head=OTHER), BOX, (0.5, 0.5)),
        study.Opportunity(2, Sample(ms=0, state="away", head=BOX), BOX, (0.5, 0.5)),
        study.Opportunity(2, Sample(ms=333, state="unclear"), BOX, (0.5, 0.5)),
    ]
    result = study.measure(rows)
    assert result["head_returned"] == 3 and result["head_iou_above_half"] == 2
    assert result["mapped_head_iou_above_half"] == 1
    assert result["states"] == {"target": 2, "away": 1, "unclear": 1}
    assert result["participants"] == 2 and result["labeled"] == 4
    assert result["model"] == {
        "n": 2,
        "median_pixels": 200.0,
        "within_pixels": {"40": 0, "80": 1, "120": 1},
    }
    assert result["center_paired"]["within_pixels"]["80"] == 1
    assert result["center_all"]["within_pixels"]["80"] == 3
    assert result["within_80_all_ci95"] == [0, 0.5]
    assert result["closer_than_center"] == 1
    assert study.distance((0.0, 0.0), (1.0, 1.0)) == 800.0
    assert study.measure(rows[2:])["model"]["median_pixels"] is None


def test_clock_allows_edit_rounding_and_rejects_frame_shifts():
    study.checked_clock(113, 9416)
    study.checked_clock(113, 9417)
    with pytest.raises(ValueError, match="duration"):
        study.checked_clock(113, 9414)
    with pytest.raises(ValueError, match="duration"):
        study.checked_clock(113, 9500)


def test_other_time_comparison_stays_within_each_sequence_and_weights_each_moment_once():
    def at(t, x):
        return study.Opportunity(1, Sample(ms=t, state="target", x=x, y=0.5, head=BOX), BOX, (x, 0.5))

    first = [at(0, 0.0), at(83, 1.0), study.Opportunity(1, Sample(ms=166, state="away"), BOX, (1, 0))]
    second = [at(0, 0.0), at(83, 0.5), at(166, 0.5)]
    result = study.timing_control([first, second, [], [at(0, 0.5)]])
    assert result["sessions"] == 2 and result["eligible"] == result["within_80"] == 5
    # The last two each match one of two alternatives. One session alone would be 1/3.
    assert result["other_time_rate"] == 0.2 and result["rate_difference_ci95"] == [0.8, 0.8]
    assert study.timing_control([[]])["other_time_rate"] is None


def fixture(index, labeled):
    frames = tuple(
        retail.Frame((index, i), BOX if i in labeled else None, "ignored") for i in range(1, 45)
    )
    readings = [Sample(ms=t, state="unclear") for t in sample_times(3667)]
    obj = {
        "index": index,
        "frames": len(frames),
        "duration_ms": 3667,
        "max_pixel_mae": 3.1,
        "result": Reading(model="Gaze-LLE", device="test", gaze=readings, frames=12).model_dump(
            mode="json"
        ),
    }
    return retail.Session(index, 123, frames), obj


def test_missing_labels_are_never_replaced_or_exported(tmp_path, monkeypatch):
    a, one = fixture(1, {1, 2, 44})
    b, two = fixture(2, set())
    sources = (a, b)
    (tmp_path / "current.txt").write_text("a" * 32)
    root = tmp_path / ("a" * 32)
    root.mkdir()
    for i, record in enumerate((one, two), 1):
        (root / f"{i:02d}.json").write_text(json.dumps(record))
    monkeypatch.setattr(retail, "sessions", lambda: sources)
    labels = {(1, n): (0.5, 0.5) for n in (1, 2, 44)}
    monkeypatch.setattr(retail, "targets", lambda: labels)
    result = study.score(tmp_path)
    assert result["samples"] == 24 and result["unlabeled"] == 22
    assert result["without_sampled_labels"] == 1
    assert result["results"]["participants"] == 1 and result["results"]["labeled"] == 2
    assert result["results"]["model"]["n"] == 0 and result["results"]["center_all"]["n"] == 2
    assert "123" not in json.dumps(result) and "gaze" not in result["results"]
    one["index"] = 2
    with pytest.raises(ValueError, match="session"):
        study.samples(a, one)
    two["result"]["gaze"][0]["ms"] = 83
    with pytest.raises(ValueError, match="timestamp"):
        study.samples(b, two)


def test_device_comparison_checks_the_clock_and_does_not_read_targets(monkeypatch):
    subject, item = fixture(1, {1, 44})
    first = study.samples(subject, item)
    second = study.samples(subject, item)
    first[1] = (first[1][0], Sample(ms=first[1][1].ms, state="target", x=0.125, y=0.5))
    second[1] = (second[1][0], Sample(ms=second[1][1].ms, state="target", x=0.25, y=0.5))
    second[0] = (second[0][0], Sample(ms=0, state="away"))
    runs = {
        study.RECORDS: study.Run([(1, first)], "v1", "GPU", 2, 44),
        study.CPU_RECORDS: study.Run([(1, second)], "v1", "CPU", 2, 44),
    }
    monkeypatch.setattr(study, "_read_run", runs.__getitem__)
    monkeypatch.setattr(retail, "targets", lambda: pytest.fail("Unexpected label access"))
    assert study.compare() == {
        "devices": ["GPU", "CPU"],
        "samples": 12,
        "same_state": 11,
        "both_mapped": 1,
        "same_point": 0,
        "largest_shift_pixels": 80.0,
    }
    second.reverse()
    with pytest.raises(ValueError, match="sampled images"):
        study.compare()


def test_published_retail_totals_preserve_sample_denominators():
    study_file = retail.ROOT / "docs/encounter-retail.json"
    report = json.loads(study_file.read_bytes())
    assert report["schema"] == study.VERSION
    r = report["results"]
    assert report["samples"] == 12 * report["sessions"] == 504
    assert report["samples"] - report["unlabeled"] == sum(r["states"].values()) == r["labeled"] == 421
    assert r["model"]["n"] == r["center_paired"]["n"] == r["states"]["target"] == 224
    assert r["center_all"]["n"] == r["labeled"]
    for key in ("model", "center_paired", "center_all"):
        counts = r[key]["within_pixels"]
        assert 0 <= counts["40"] <= counts["80"] <= counts["120"] <= r[key]["n"]
    assert r["model"]["within_pixels"]["80"] == 99 and r["center_paired"]["within_pixels"]["80"] == 34
    assert r["mapped_head_iou_above_half"] <= r["head_iou_above_half"] <= r["head_returned"]
    timing = report["exploratory_timing"]
    assert timing["within_80"] <= timing["eligible"] <= r["model"]["n"]
