import json

import pytest

from tools.barcodes.score import ROOT, calculate, compare, verify


def test_published():
    result = verify()
    assert (result["gained"], result["lost"]) == (65, 1)
    assert result["six"]["hit"] == 220
    assert result["six"]["multiple"] == 1
    assert result["six"]["wrong"] == 0
    assert result["six"]["none"] == 206


def test_distinguish_absent_labels_from_camera_misses():
    result = compare(
        [
            (1, None, "unscored", "none"),
            (2, 1, "none", "hit"),
            (2, 2, "hit", "multiple"),
            (2, 2, "wrong", "error"),
        ]
    )
    assert result["blank"] == 1
    assert result["first"]["macro"] == 0.25
    assert result["first"]["wrong"] == 1
    assert result["six"]["macro"] == 0.5
    assert result["six"]["none"] == 0
    assert result["six"]["error"] == 1
    assert result["gained"] == result["lost"] == 1


@pytest.mark.parametrize("defect", ["group", "split", "missing", "category", "inconsistent", "fake"])
def test_bad_replay(defect):
    data = json.loads((ROOT / "docs/barcode-readings.json").read_bytes())
    rows = data["rows"]
    if defect == "group":
        rows[0][1] = True
    elif defect == "split":
        rows[-1][0] = 1
    elif defect == "missing":
        rows.pop()
    elif defect == "category":
        rows[0][2] = "incorrect"
    elif defect == "inconsistent":
        rows[0][2:] = ["hit", "none"]
    else:
        next(r for r in rows if r[1] is None)[3] = "hit"
    with pytest.raises(ValueError):
        calculate(data)
