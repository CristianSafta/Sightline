"""Synthetic checks for the photo suggestion study. No model files or private photos required."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from scripts import placement_score as score
from scripts import placement_study as study
from sightline.contracts import Layout

ROOT = Path(__file__).resolve().parents[1]
HEAD = (0.0, 0.0, 0.25, 0.25)
OTHER = (0.6, 0.6, 0.8, 0.8)
TINY = (0.0, 0.0, 0.016, 0.25)
HALF = (0.0, 0.0, 0.125, 0.25)
GRID = Layout(corners=((0, 0), (1, 0), (1, 1), (0, 1)), head=HEAD)


def fixture(target="A1", archived="A1"):
    return study.Input(
        "test", 0, np.zeros((96, 96, 3), np.uint8), GRID, target, archived, "Intel GPU test"
    )


@pytest.mark.parametrize("boxes", [[], [TINY], [OTHER, TINY], [HEAD, OTHER]])
def test_never_rank_filter_or_expand_candidates(boxes):
    assert study.single(GRID, boxes) is None
    assert study.single(GRID, [OTHER]).head == OTHER
    assert GRID.head == HEAD


def test_disjoint_singleton_still_reaches_gaze_but_multiple_does_not(monkeypatch):
    photo = fixture()
    seen = []

    def gaze(rgb, layout):
        assert rgb is photo.rgb
        seen.append(layout.head)
        return SimpleNamespace(zone="A1" if layout.head == HEAD else "unknown", version=photo.version)

    monkeypatch.setattr(study.photos, "_gaze", gaze)
    one = study.measure(SimpleNamespace(predict=lambda rgb: [OTHER]), photo)
    multiple = study.measure(SimpleNamespace(predict=lambda rgb: [OTHER, HEAD]), photo)
    assert seen.count(HEAD) == 2 and seen.count(OTHER) == 1
    assert one.suggested == "unknown" and multiple.suggested is None
    result = study.scores([one, multiple])
    score.check_counts(result)
    assert result["suggestible"] == result["suggestible_disjoint"] == 1
    assert result["suggestible_hits"] == 0
    assert result["multiple_any_hit"] == result["multiple_includes_disjoint"] == 1
    assert result["paired"]["suggested"]["withheld"] == 1
    assert result["reference_all"]["correct"] == 2


def test_strict_overlap_and_transition_denominators():
    trials = [
        study.Trial(fixture(), [], [], 1, "A1", None),
        study.Trial(fixture(), [HALF], [0.5], 2, "A1", "unknown"),
        study.Trial(fixture("unknown"), [HEAD], [1.0], 3, "A1", "B1"),
        study.Trial(fixture("off", "unknown"), [HEAD], [1.0], 4, "unknown", "A1"),
    ]
    group = study.scores(trials)
    score.check_counts(group)
    assert group["zero"] == 1 and group["one"] == 3 and group["multiple"] == 0
    assert group["any_positive"] == 3 and group["any_hit"] == group["suggestible_hits"] == 2
    p = group["paired"]
    assert p["n"] == 3 and p["suggested"]["scored"] == 2
    assert p["suggested"]["all_photo_decisions"] == {"unknown": 1, "B1": 1, "A1": 1}
    assert p["suggested"]["wrong"] == p["suggested"]["false_shelf"] == 1
    assert p["scored_changed_to_unknown"] == p["scored_changed_from_unknown"] == 1
    assert p["shared_answered"] == 0
    p["shared_answered"] += 1
    with pytest.raises(ValueError, match="paired"):
        score.check_counts(group)


def test_resample_people_with_both_views():
    assert score.pair_interval([0, 30, 0], 30) == [0.5, 0.5]
    assert score.pair_interval([15, 0, 15], 30)[0] < 0.5
    for invalid in ([0, 29, 0], [-1, 32, -1], [0.0, 30, 0], [0, 0, 30]):
        with pytest.raises(ValueError):
            score.pair_interval(invalid, 30)


def test_reject_inconsistent_camera_sums():
    first = {"paired": {"shared_answered": 2}, "multiplicity": {"1": 4}}
    second = {"paired": {"shared_answered": 1}, "multiplicity": {"0": 2}}
    total = {"paired": {"shared_answered": 3}, "multiplicity": {"0": 2, "1": 4}}
    score.check_totals(total, first, second)
    total["paired"]["shared_answered"] = 4
    with pytest.raises(ValueError, match="Views disagree"):
        score.check_totals(total, first, second)


def test_frozen_results_and_unchanged_plan(tmp_path):
    data = score.verify(ROOT)
    assert data["pilot"]["suggestible_hits"] == 57
    assert data["pilot"]["paired"]["shared_same"] == 42
    assert data["synthetic"]["paired"]["scored_lost_hits"] == 1
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "placement-results.json").write_bytes((ROOT / "docs/placement-results.json").read_bytes())
    (docs / "placement-protocol.md").write_text("Altered plan", encoding="utf-8")
    with pytest.raises(ValueError, match="plan"):
        score.verify(tmp_path)
