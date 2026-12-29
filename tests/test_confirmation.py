"""Public-only checks of the paired camera scoring rules."""

from itertools import product
from types import SimpleNamespace

import pytest

from scripts.confirm_score import (
    ANSWERS,
    CELLS,
    ROOT,
    earlier,
    expand,
    intervals,
    paired_export,
    read,
    score,
    verify,
    verify_counts,
)
from scripts.confirmation import sample
from scripts.field_study import sample as previous


def test_fixed_panel_excludes_previous_photos_even_with_unbalanced_groups():
    rows = [
        SimpleNamespace(subject=p, camera=c)
        for p, c in list(product(range(20), range(2)))[:-1]
        for _ in range(6 + p % 4)
    ]
    rows.extend([rows[0]] * (512 - len(rows)))
    old = previous(rows)
    order = sample(rows, old)
    assert len(order) == 156 and not set(order) & set(old)
    assert order == sample(rows, old)
    assert len({rows[j].subject for j in order}) == 20
    with pytest.raises(ValueError):
        sample(rows, old[:-1])


def test_frozen_rules_for_every_combination_and_an_unknown_instruction():
    for t, local, manual in product(ANSWERS, repeat=3):
        result = score([(t, local, manual)])
        assert result["unscorable"] == int(t == "unknown")
        known = int(t != "unknown")
        fill = manual if local == "unknown" else local
        check = "unknown" if local in CELLS and local != manual else fill
        expected = dict(local=local, manual=manual, fill=fill, check=check)
        for name, answer in expected.items():
            p = result["policies"][name]
            assert p["correct"] == known * (t == answer)
            assert p["withheld"] == known * (answer == "unknown")
            assert p["wrong"] == known * (answer != "unknown" and t != answer)
            assert p["wrong"] == p["wrongCell"] + p["falseShelf"] + p["missedShelf"]
        assert result["diagnostics"]["extraConsultations"] == int(local in CELLS)


def test_coarsen_before_confirmation_and_keep_skips_distinct():
    cases = [("A2", "A1", "A2"), ("B2", "A2", "B2"), ("off", "A2", "A2"), ("A1", "off", "off")]
    report = paired_export(cases, {"off": 1, "A1": 2})
    assert report["selected"] == 7 and report["selected_by_target"]["off"] == 2
    assert report["missing"] == 3 and report["outside"] == 1
    assert report["diagnostics"] == dict(
        extraConsultations=3, wrongRemoved=2, correctLost=0, sharedWrong=2, sharedWrongShelf=1
    )
    assert expand(report["joint"]) == sorted(cases)
    for level, matches in (("cell", 0), ("row", 1), ("bay", 2)):
        scores = score(cases, level)["policies"]["check"]
        assert scores["correct"] == matches
        assert scores["wrong"] == 2 and scores["falseShelf"] == 1 and scores["missedShelf"] == 1
    with pytest.raises(ValueError):
        expand([{**report["joint"][0], "count": -1}])


def test_reproducible_person_intervals_and_earlier_check():
    a = [[4, 0, 2, 1], [8, 4, 4, 19]]
    first = intervals(a)
    assert intervals(a[::-1]) == first
    assert first["wrongRemoved"]["count"] == 76
    assert first["correctLost"]["interval"] == [0.5, 0.5]
    with pytest.raises(ValueError):
        intervals(a[:1])
    assert earlier()["all"]["cell"]["diagnostics"] == {
        "extraConsultations": 33,
        "wrongRemoved": 7,
        "correctLost": 7,
        "sharedWrong": 4,
        "sharedWrongShelf": 4,
    }


def test_published_comparison_and_scope():
    archive = verify()
    cell = archive["follow_up"]["all"]["cell"]
    assert cell["diagnostics"] == {
        "extraConsultations": 66,
        "wrongRemoved": 34,
        "correctLost": 15,
        "sharedWrong": 7,
        "sharedWrongShelf": 4,
    }
    assert cell["completed"] == 147 and cell["outside"] == 66
    assert archive["follow_up"]["all"]["outside_selected"] == 69
    assert archive["intervals"]["wrongRemoved"]["interval"] == pytest.approx(
        (0.15384615385, 0.28378378378)
    )
    assert archive["intervals"]["correctLost"]["interval"] == pytest.approx((0.05, 0.14743589744))


@pytest.mark.parametrize("bad", ["negative", "unknown", "overlap", "changed", "labels", "participant"])
def test_bad_counts_are_rejected_before_publication(bad):
    record = read(ROOT / "docs/confirmation.json")
    cam = record["cameras"][0]
    if bad == "negative":
        cam["status"].update(missing=-1, multiple=3)
    elif bad == "unknown":
        cam["status"]["other"] = cam["status"].pop("multiple")
    elif bad == "overlap":
        cam["above_half_iou"] = cam["report"]["completed"] + 1
    elif bad == "changed":
        cam["report"]["joint"][0]["count"] += 1
    elif bad == "labels":
        cam["report"]["missing_by_target"]["unknown"] = 1
    else:
        record["participant_counts"][0][1] += 1
    with pytest.raises(ValueError):
        verify_counts(record)
