"""The public check must account for unanswered and unavailable photos separately."""

import pytest

from scripts import field_score as score
from scripts.field_study import ROOT


def test_lower_total_can_hide_entirely_different_pictures():
    matrix = score.make_matrix([("A1", "A1"), ("B1", "unknown"), ("off", "B1"), ("off", "off")])
    skipped = {"A1": 0, "B1": 0, "off": 1}
    report = score.browser_score(matrix, 1)
    assert report["zones"][1] == {
        "id": "B1",
        "intended": 1,
        "predicted": 1,
        "matched": 0,
        "withheld": 1,
    }
    assert report["falseShelf"] == 1
    assert report["outside"]["scorable"] == 2
    assert report["scorable"] == 4
    assert report["total"] == 5
    assert score.totals(matrix, skipped) == {
        "correct": 2,
        "wrong": 1,
        "withheld": 1,
        "unprocessed": 1,
        "outside": 3,
        "false_shelf": 1,
        "lower": {"intended": 1, "assigned": 1, "matched": 0},
    }


def test_resample_people_not_rates():
    result = score.paired([[2, 0, 2], [4, 4, 0]])
    assert result["selected"] == 6
    assert result["difference"] == pytest.approx(1 / 3)
    assert result["interval"] == [-1, 1]


def test_published_camera_check_recalculates():
    result = score.verify(ROOT)
    assert result["selected"] == 78
    assert (result["astra"], result["gaze"]) == (53, 43)
    assert result["interval"] == pytest.approx([-0.0375, 0.30])
    raw = (ROOT / "docs/camera-results.json").read_text(encoding="utf-8")
    for key in ("answer", "head", "image", "photo", "coordinates", "person_num", "subject"):
        assert f'"{key}"' not in raw


def test_reject_drift_between_methods():
    data = score.read(ROOT / "docs/camera-results.json")
    local = data["cameras"][0]["gaze"]
    matrix = local["matrix"]
    source = next(t for t in score.TARGETS if sum(matrix[t].values()) > 0)
    alt = next(t for t in score.TARGETS if t != source)
    zone = next(p for p in score.CHOICES if matrix[source][p])
    matrix[source][zone] -= 1
    matrix[alt][zone] += 1
    local["summary"] = score.totals(matrix, data["cameras"][0]["skipped"])
    with pytest.raises(ValueError, match="Different target sets"):
        score.validate(data)


def test_study_distinguishes_skipped_photos_from_model_abstentions():
    data = score.read(ROOT / "docs/camera-results.json")
    camera = data["cameras"][1]
    browser = score.browser_score(camera["astra"]["matrix"], 4)
    assert browser["outside"]["scorable"] == 16
    assert camera["astra"]["summary"]["outside"] == 18
    assert browser["withheld"] == 5
    camera["status"] = {"suggested": 34, "invalid": -1, "multiple": 5}
    with pytest.raises(ValueError, match="Detector count"):
        score.validate(data)


def test_reject_inconsistent_participant_and_camera_counts():
    data = score.read(ROOT / "docs/camera-results.json")
    data["participants"][0][1] -= 1
    data["paired"] = score.paired(data["participants"])
    with pytest.raises(ValueError, match="Paired counts"):
        score.validate(data)
