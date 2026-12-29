"""Regression checks for event coverage and the two browser reply sets."""

import copy

import pytest

from scripts import visit_replies, visit_timing


def test_full_coverage_and_edit_controls():
    result = visit_timing.verify()
    assert result["all"]["poses"]["complete"] == 14
    assert result["all"]["motion"]["first"] == 0
    assert result["reach"]["even"]["focus"] == 0
    assert result["padded"]["poses"]["complete"] == 12
    assert result["padded"]["even"]["complete"] == 4


def test_coverage_does_not_count_partial_extraction():
    cases = [
        ([23, 24, 87, 116, 149], False),
        ([23, 24, 88, 116, 149], True),
        ([24, 26, 88, 116, 149], False),
        ([0, 24, 115, 116, 148], False),
    ]
    for frames, complete in cases:
        assert visit_timing.opportunity(frames, "reach")["complete"] is complete


def test_pick_time_tamper():
    d = visit_timing.read(visit_timing.ROOT / "docs/visit-poses.json")
    log = d["report"]
    log["trials"][0]["variants"][0]["poses"][3] = 0
    with pytest.raises(ValueError, match="Repeated"):
        visit_timing.evaluate(log)


def test_scores_movie_and_support_separately():
    s = visit_replies.verify()
    for v in s.values():
        assert v["exact"] == 14
        assert v["exact_pull"] == 4
        assert v["false_lift"] == v["unknown_fields"] == 0
    assert s["poses"]["supported_pull"] == 4
    assert s["even"]["supported_pull"] == 0


def test_changed_reply_or_audit_fails_closed():
    data = visit_timing.read(visit_timing.ROOT / "docs/visit-replies.json")
    row = copy.deepcopy(data["replies"][0])
    key = row["k"]
    assert visit_replies.answer(row, 4) == "BS"
    good = row["first"]
    for reply in (
        None,
        good + good,
        good[:-1] + ',"choice":"BS"}',
        good.replace(key, "123"),
        good.replace("BS", "ASR"),
    ):
        row["first"] = reply
        assert visit_replies.answer(row, 4) == "UU"
    row["first"] = good
    row["flags"]["paths"] = False
    assert visit_replies.answer(row, 4) == "UU"
    data["manifest"]["tasks"][key]["images"].reverse()
    with pytest.raises(ValueError, match="code"):
        visit_replies.reconstruct(data["manifest"], data["replies"])
