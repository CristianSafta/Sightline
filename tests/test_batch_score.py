"""Public, synthetic batch fixtures only. Never open an operator's photos."""

import pytest

from scripts.batch_score import reconcile, verify
from sightline.app import ROOT
from sightline.examples import batch_study


def test_saved_batch_and_reopened_counts_match():
    assert verify(ROOT) == {"photos": 8, "scored": 6, "correct": 5, "unknown": 3}


@pytest.mark.parametrize(
    "change", ["order", "export", "restart", "score", "prompt", "zone", "calibration"]
)
def test_inconsistent_rehearsal_is_rejected(change):
    archive = batch_study(ROOT)
    proof = archive.pop("replay")
    first = archive["cases"][0]
    if change == "order":
        proof["matched"].reverse()
    if change == "export":
        proof["report"]["images"] = []
    if change == "restart":
        proof["reopened_posts"] = 1
    if change == "score":
        archive["scored"]["correct"] += 1
    if change == "prompt":
        first["prompt_sha256"] = "0" * 64
    if change == "zone":
        first["zone"] = "B1"
    if change == "calibration":
        first["layout"]["head"][0] += 0.01
    with pytest.raises(ValueError, match="Batch rehearsal"):
        reconcile(ROOT, archive, proof)
