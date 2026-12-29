from scripts.paired import evaluate, paired_report
from sightline.sensitivity import paired_counts


def test_both_incorrect_is_stable_but_not_accurate():
    data = paired_counts(
        ["A3", "off", "A2", "unknown", "A1", "B3"],
        ["A3", "off", "A1", "B1", "unknown", "B2"],
        ["A1", "off", "A2", "B1", "A1", "unknown"],
    )
    assert data == {
        "eligible": 5,
        "both": 3,
        "unchanged": 2,
        "changed": 1,
        "both_right": 1,
        "states": ["same", "same", "changed", "withheld", "withheld", "transition"],
    }


def test_unsupported_comparison_without_joint_answers():
    a = ["A3", "off", "unknown", "unknown"]
    b = ["unknown", "unknown", "A2", "B1"]
    truth = ["A3", "off", "B2", "off"]
    result = paired_report(truth, a, b, [0, 0, 1, 1])
    assert result["joint"]["answered"] == 0
    assert result["joint"]["difference_ci"] is None
    assert result["gaze"]["false_shelf"] == 1
    assert result["astra"]["on_answered"] == 1


def test_paired_abstention_and_resolution():
    truth = ["A1", "A2", "B1", "off", "off", "B3"]
    a = ["A1", "B2", "unknown", "A1", "off", "B3"]
    b = ["A2", "A2", "B1", "off", "A2", "unknown"]
    data = evaluate(truth, a)
    assert data == {
        "total": 6,
        "answered": 5,
        "correct": 3,
        "on_answered": 3,
        "on_correct": 2,
        "on_total": 4,
        "false_shelf": 1,
        "row": 3,
        "column": 4,
        "bay": 4,
    }
    both = paired_report(truth, a, b, [0, 0, 1, 1, 2, 2])["joint"]
    assert both["answered"] == 4 and both["astra_correct"] == both["gaze_correct"] == 2
    assert both["difference_ci"][0] < 0 < both["difference_ci"][1]
