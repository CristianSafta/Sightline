"""Reference examples for paired comparisons of anonymous action estimates."""

from copy import deepcopy

import numpy as np
import pytest

from scripts.action_metrics import (
    ARMS,
    CLASSES,
    audit_summary,
    compare,
    confusion,
    resample,
    scores,
    summarize,
)


@pytest.fixture
def synthetic():
    return [
        dict(group=2, target="other", still="other", ends="reach", forward="unknown"),
        dict(group=1, target="reach", still="inside", ends="reach", forward="reach"),
        dict(group=1, target="withdraw", still="withdraw", ends="unknown", forward="withdraw"),
        dict(group=2, target="product", still="shelf", ends="product", forward="shelf"),
        dict(group=2, target="shelf", still="withdraw", ends="product", forward="product"),
        dict(group=2, target="inside", still="unknown", ends="inside", forward="inside"),
    ]


def test_fixed_replay_keeps_abstentions_and_counts_images(synthetic):
    results = compare(synthetic)
    audit_summary(results)
    assert results["referrals"] == 3
    assert results["workload"]["replay"] == [12, 9]
    assert results["arms"]["replay"]["unknown"] == 2
    assert results["arms"]["replay"]["correct"] == 2
    assert results["arms"]["replay"]["matrix"][2][-1] == 1
    assert results["arms"]["replay"]["matrix"][3][-1] == 1
    assert results["arms"]["replay"]["shelf_as_product"] == 1
    assert results["arms"]["replay"]["product_as_shelf"] == 1
    assert "replay" not in synthetic[0]


def test_unknown_is_neither_wrong_nor_correct_but_remains_in_denominator(synthetic):
    result = scores(synthetic, ("still",))["still"]
    assert (
        result["n"] == 6 and result["correct"] == 2 and result["wrong"] == 3 and result["unknown"] == 1
    )
    assert result["conditional"] == 0.4 and result["accuracy"] == pytest.approx(1 / 3)
    assert result["hand"]["false"] == 1 and result["hand"]["hit"] == 2
    assert result["pooled_correct"] == 3 and result["hand"]["n"] == 3
    assert result["macro_recall"] == pytest.approx(1 / 3)
    table = confusion([dict(target=t, still="unknown") for t in CLASSES], "still")
    assert summarize(table)["conditional"] is None
    assert summarize(table)["accuracy"] == 0


def test_cluster_draws_retain_all_moments_and_pairing(synthetic):
    results = compare(synthetic)
    assert [g["n"] for g in results["clusters"]] == [2, 4]
    effect = results["contrasts"]["still_to_forward"]
    assert effect["participants"] == {"up": 1, "same": 1, "down": 0}
    assert effect["gained"] == 2 and effect["lost"] == 1
    assert effect["delta_pp"] == pytest.approx(100 / 6)
    assert effect["low_pp"] == 0 and effect["high_pp"] == 50
    assert compare(list(reversed(synthetic))) == results
    same = [dict(n=1, **dict.fromkeys(ARMS, 1))]
    assert resample(same)["ends_to_forward"]["low_pp"] == 0


@pytest.mark.parametrize("corrupt", ["gain", "work", "interval", "matrix", "participant"])
def test_summary_rejects_inconsistent_counts(synthetic, corrupt):
    data = deepcopy(compare(synthetic))
    if corrupt == "gain":
        data["contrasts"]["ends_to_forward"]["lost"] += 1
    elif corrupt == "work":
        data["workload"]["replay"][1] += 1
    elif corrupt == "interval":
        data["contrasts"]["ends_to_forward"]["low_pp"] -= 1
    elif corrupt == "participant":
        data["clusters"][0]["forward"] -= 1
    else:
        data["arms"]["still"]["matrix"][0][1] += 1
    with pytest.raises(ValueError):
        audit_summary(data)


def test_invalid_code_never_silently_excluded():
    with pytest.raises(ValueError):
        confusion([dict(target="reach", still="take")], "still")
    with pytest.raises(ValueError):
        summarize(np.zeros((6, 6), dtype=np.int64))
    with pytest.raises(ValueError):
        compare([])
