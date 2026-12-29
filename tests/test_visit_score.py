"""Exercise the static audit with only the published synthetic movies and evidence."""

import json

import pytest

from scripts import visit_score as score
from sightline.app import ROOT
from sightline.demo import read_demo


def test_visits_count_all_pictures_but_score_only_stable_targets():
    summary = score.verify()
    assert (summary["reports"], summary["queries"], summary["head_changes"]) == (4, 7, 8)
    manual, gaze = summary["manual"], summary["gaze"]
    assert (manual["changed"], gaze["changed"]) == (0, 1)
    assert manual["scores"] == [dict(correct=1, wrong=0, unknown=5)] * 2
    assert gaze["scores"] == [dict(correct=3, wrong=0, unknown=3), dict(correct=2, wrong=1, unknown=3)]
    for arm in [manual, gaze]:
        assert len(arm["products"]) == 6
        assert sum(p["position_pp"] for p in arm["products"].values()) == 0
        for product in arm["products"].values():
            assert product["position_pp"] + product["destination_pp"] == product["change_pp"]
    assert manual["products"]["Blood orange"]["counts"] == [0, 0, 0]
    # The local total at A1 matches the target total despite using the wrong picture.
    assert gaze["products"]["Blood orange"] == dict(
        origin="A2",
        destination="A1",
        counts=[2, 0, 1],
        position_pp=-25.0,
        destination_pp=12.5,
        change_pp=-12.5,
        later_assigned=[6],
        later_target=[7],
    )


def test_archive_digest_rejects_swapping_photos_even_if_totals_match(monkeypatch):
    data = json.loads((ROOT / "docs/visits.json").read_bytes())
    changed = data["reports"][3]["choices"]
    changed[5], changed[6] = changed[6], changed[5]
    # A counts-only audit could no longer distinguish the miss at photo 7.
    monkeypatch.setattr(score, "RECORD", score.digest(data))
    with pytest.raises(ValueError, match="changed archived evidence"):
        score.verify()


@pytest.fixture(scope="module")
def frames():
    # Decode both movies once across the mutation tests.
    return {
        folder: list(score.jpeg_samples(read_demo(folder)[1]))
        for folder in [ROOT / "demo", ROOT / "demo/rotation"]
    }


@pytest.mark.parametrize(
    "change", ["frame", "normalization", "head", "reply", "manual", "position", "hash", "order", "bound"]
)
def test_semantic_checks_still_reject_inconsistent_evidence(change, frames, monkeypatch):
    monkeypatch.setattr(score, "jpeg_samples", lambda clip: frames[clip.path.parent])
    data = json.loads((ROOT / "docs/visits.json").read_bytes())
    first = data["inputs"]["images"]["original"][0]
    later = data["inputs"]["images"]["rotated"][0]
    if change == "frame":
        later["image_sha256"] = first["image_sha256"]
    elif change == "normalization":
        first["normalized_sha256"] = later["normalized_sha256"]
    elif change == "head":
        later["head"] = first["head"]
    elif change == "reply":
        data["answers"][first["check"]] = data["answers"][later["check"]]
    elif change == "manual":
        data["reports"][0]["choices"].reverse()
    elif change == "position":
        data["reports"][3]["report"]["zones"][0]["name"] = "Green apple"
    elif change == "hash":
        data["reports"][2]["counts_sha256"] = data["reports"][3]["counts_sha256"]
    elif change == "order":
        data["queries"][0]["matches"].reverse()
    elif change == "bound":
        data["queries"][1]["filter"]["start"] = "2026-06-02T08:55"
        data["queries"][1]["filter"]["end"] = "2026-06-02T09:00"
    with pytest.raises(ValueError, match="Shelf visits"):
        score.reconcile(ROOT, data)
