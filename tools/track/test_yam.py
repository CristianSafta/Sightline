"""Small deterministic examples for the offline aggregate replay and optional local experiment."""

import json
import shutil

import numpy as np
import pytest

from tools.track.summary import ROOT, audit, combine, comparison, empty, verify
from tools.track.yam import flow, score_point, worker


def test_frozen_real_results():
    assert verify() == {
        "clips": 24,
        "points": 263,
        "samples": 38310,
        "visible": 28833,
        "hidden": 9477,
        "correct": {"tracker": 12601, "fixed": 11440, "flow": 16603},
        "eligible": 210,
        "selected": 132,
        "even": 121,
        "tracked": 45,
    }


def test_offset_and_query_and_occlusion():
    # Two visible predictions. Eight pixels exactly is a miss. One false report while hidden.
    xy = [(2.3, 7.1), (3.3, 8.1), (20.3, 7.1), (float("nan"), float("nan")), (18.3, 7.1)]
    rows = [
        ["observed", 0, 0],
        ["observed", 1, 1],
        ["observed", 10, 0],
        ["observed", 10, 0],
        ["missing"],
    ]
    key, counts = score_point(
        xy, [1, 1, 1, 0, 1], {"observations": rows, "picks": list(range(5))}, [None] * 4
    )
    assert key == "large"
    audit(counts, key)
    assert (counts["visible"], counts["hidden"], counts["far"]) == (3, 1, 2)
    assert counts["tracker"] == {
        "correct": 1,
        "misplaced": 1,
        "false_visible": 1,
        "bad_tracks": 1,
        "far_correct": 0,
        "far_misplaced": 1,
    }
    assert counts["five"]["both"] == 1 and counts["five"]["tracked_witness"] == 0


@pytest.mark.parametrize("status", ["untextured", "ambiguous"])
def test_rejection_counts_as_abstention(status):
    seq = [(2, 3)] * 7
    data = {"observations": [[status]] * 7, "picks": [0, 1, 2, 5, 6]}
    key, scores = score_point(seq, [1] * 7, data, [None] * 6)
    assert key == "small" and scores["visible"] == 6 and scores["fixed"]["correct"] == 6
    assert scores["gaps"][status] == 6 and scores["initial"][status] == 1
    audit(scores, key)
    data["observations"][-1] = ["observed", 0, 0]
    with pytest.raises(ValueError, match="rejected"):
        score_point(seq, [1] * 7, data, [None] * 6)


def test_no_later_samples():
    key, scores = score_point([(8, 10)], [1], {"observations": [["observed", 0, 0]], "picks": []}, [])
    assert scores["tracks"] == 1 and scores["visible"] == scores["hidden"] == 0
    assert key == "no_visible"
    audit(scores, key)


def test_five_frame_tie_rounds_up_and_hidden_peaks_never_count():
    # Length eleven means even picks 0,3,5,8,10. The only true peak is 3.
    seq = [(3, 5)] * 11
    seq[3] = (19, 5)
    seq[2] = (200, 50)
    mask = [1] * 11
    mask[2] = 0
    data = {"observations": [["observed", 0, 0]] * 11, "picks": [0, 2, 5, 8, 10]}
    data["observations"][3] = ["observed", 16, 0]
    key, scores = score_point(seq, mask, data, [None] * 10)
    assert key == "large" and scores["five"]["even_only"] == 1
    assert scores["five"]["tracked_witness"] == 0
    data["picks"][1] = 3
    key, scores = score_point(seq, mask, data, [None] * 10)
    assert scores["five"]["both"] == scores["five"]["tracked_witness"] == 1
    with pytest.raises(ValueError, match="Flow restarted"):
        score_point(seq, mask, data, [None] * 9 + [(3, 5)])


def test_clip_pairing_and_rejection_of_negative_counts():
    row = empty()
    row["visible"] = 3
    row["tracker"]["correct"] = 2
    row["fixed"]["correct"] = 1
    stats = comparison([row, empty(), row], "fixed")
    assert stats["won"] == 2 and stats["excluded"] == 1
    assert stats["interval"] == [0.33333333, 0.33333333]
    row["hidden"] = -1
    with pytest.raises(ValueError, match="Bad count"):
        combine([row])


def test_public_summary_rejects_corrupt_facts():
    result = json.loads((ROOT / "docs/track-results.json").read_bytes())
    value = result["summary"]["motion"]["large"]
    audit(value, "large")
    value["gaps"]["missing"] += 1
    with pytest.raises(ValueError, match="abstention"):
        audit(value, "large")


@pytest.mark.skipif(shutil.which("node") is None, reason="Node 24 required to execute TypeScript")
def test_real_worker_matches_first_query_including_edge_and_odd_start():
    base = np.random.default_rng(0).integers(0, 255, (180, 320, 3), dtype=np.uint8)
    frames = np.stack([np.roll(base, i, axis=1) for i in range(10)])
    row = worker([[1, 1.2, 1.4], [0, 317.7, 179.8]], frames)
    assert row["results"][0] == dict(
        observations=[["observed", n, 0] for n in range(0, 9, 2)], picks=list(range(5))
    )
    assert row["results"][1]["observations"][0] == ["observed", 0, 0]
    assert len(row["cost"]) == 8
    refs, _, _ = flow([[1, 141.0, 82.1]], frames)
    assert np.allclose(refs[0], [(141.0 + i, 82.1) for i in range(2, 9, 2)], atol=0.1)
