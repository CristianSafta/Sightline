"""Check the independent comparison verifier against complete finite assignments."""

import json
import subprocess
import sys
from copy import deepcopy
from fractions import Fraction
from itertools import combinations_with_replacement, product

import pytest

from scripts.visit_comparison import (
    DEFINITIONS,
    SCOPE,
    SetCounts,
    cell_options,
    parse,
    verify,
)


def counts(*codes):
    return {
        "source": "local",
        "reader": "operator",
        "counts": [dict(look=c[0], reach=c[1], item=c[2], n=1) for c in codes],
    }


def example():
    # Among visits with a named look, A has 0 of 2, B has 2 of 2.
    # A third visit in A never looks at the display.
    bound = {
        "a": {"n": 0, "d": 2, "changes": 0},
        "b": {"n": 2, "d": 2, "changes": 0},
        "difference": 4,
        "scale": 4,
    }
    base = {"min": deepcopy(bound), "max": deepcopy(bound), "canEmpty": False}
    return {
        "schema": "sightline-visit-comparison/1",
        "a": counts("XUH", "BBU", "BNU"),
        "b": counts("ABU", "AAS"),
        "result": {
            "question": "looked",
            "budget": 1,
            "a": dict(
                total=3,
                yes=0,
                no=2,
                outside=1,
                open=0,
                possibleYes=0,
                possibleNo=2,
                required=2,
                mayExclude=True,
            ),
            "b": dict(
                total=2,
                yes=2,
                no=0,
                outside=0,
                open=0,
                possibleYes=2,
                possibleNo=0,
                required=2,
                mayExclude=True,
            ),
            "base": base,
            "range": {
                "min": {**bound, "b": {"n": 1, "d": 2, "changes": 1}, "difference": 2},
                "max": deepcopy(bound),
                "canEmpty": False,
            },
            "lead": "b",
            "eraseAt": 2,
            "emptyAt": 2,
        },
        "definition": DEFINITIONS["looked"],
        "scope": SCOPE,
    }


def test_ui_formula_not_used():
    expected = dict(question="looked", visits=[3, 2], lead="b", eraseAt=2, emptyAt=2)
    data = example()
    assert verify(data) == expected
    # Same extremal difference, now attained by changing a visit on the other side.
    p = data["result"]["range"]["min"]
    p["a"], p["b"] = p["b"], p["a"]
    p["b"]["n"] = 2
    assert parse(json.dumps(data).encode()) == expected


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("schema", "sightline-visit-comparison/2"),
        ("definition", "Different question"),
        ("scope", "Independent groups"),
        ("a.source", "sample file"),
        ("b.reader", "video"),
        ("a.counts", []),
        ("a.counts", [{}] * 65),
        ("a.counts.0.n", True),
        ("a.counts.0.n", 1.0),
        ("a.counts.0.n", 1000),
        ("a.counts.0.look", "XA"),
        ("a.counts.1.reach", None),
        ("a.counts.0.item", "?"),
        ("a.counts.1", counts("XUH")["counts"][0]),
        ("result.a.required", 1),
        ("result.a.mayExclude", 1),
        ("result.range.min.a.n", -1),
        ("result.range.min.b.n", 2),
        ("result.range.min.b.d", 0),
        ("result.range.min.a.d", 4),
        ("result.range.min.b.changes", 0),
        ("result.range.max.a.changes", False),
        ("result.range.min.difference", 0),
        ("result.range.min.scale", 4.0),
        ("result.range.canEmpty", True),
        ("result.range", None),
        ("result.base.min.b.n", 1),
        ("result.lead", "a"),
        ("result.emptyAt", None),
        ("result.eraseAt", 1),
        ("result.eraseAt", 3),
        ("result.eraseAt", None),
        ("result.question", []),
        ("result.budget", False),
        ("result.budget", 6),
        ("result.budget", 0),
    ],
)
def test_tampered_field(path, value):
    data = example()
    parts = path.split(".")
    p = data
    for field in parts[:-1]:
        p = p[int(field) if field.isnumeric() else field]
    p[int(parts[-1]) if parts[-1].isnumeric() else parts[-1]] = value
    with pytest.raises(ValueError):
        verify(data)


def test_silent_omissions_disallowed():
    data = example()
    raw = json.dumps(data)
    with pytest.raises(ValueError, match="Repeated"):
        parse(raw.replace('"d": 2', '"d": 1, "d": 2').encode())
    with pytest.raises(ValueError, match="large"):
        parse((raw + " " * 65536).encode())
    data["a"]["counts"][0]["video"] = "forgotten"
    with pytest.raises(ValueError, match="Unexpected"):
        verify(data)


def test_conditioning_can_leave_two_options():
    assert cell_options(counts("AUR", "UUH", "UAS", "UAU", "BBR"), "topReturn") == {
        frozenset("yo"): 1,
        frozenset("no"): 1,
        frozenset("o"): 2,
        frozenset("yno"): 1,
    }
    p = SetCounts.read(counts("AAR", "BBU", "XNS"), "back")
    with pytest.raises(ValueError, match="Infeasible"):
        p.min_edits(1, 2)


@pytest.mark.parametrize("exclude", [True, False])
def test_all_small_category_sets_against_assignments(exclude):
    labels = "yno" if exclude else "yn"
    options = [
        "".join(c for j, c in enumerate(labels) if mask & (1 << j))
        for mask in range(1, 1 << len(labels))
    ]
    for total in range(1, 6):
        for cells in combinations_with_replacement(options, total):
            table = SetCounts(
                total,
                tuple(cells.count(c) for c in "yno"),
                tuple(sum(c in group for group in cells) for c in "yno"),
                exclude,
            )
            # Try every label on every visit, paying for those not already allowed.
            costs = {}
            for labels_by_visit in product(labels, repeat=total):
                goal = (labels_by_visit.count("y"), total - labels_by_visit.count("o"))
                k = sum(dest not in group for dest, group in zip(labels_by_visit, cells, strict=True))
                costs[goal] = min(k, costs.get(goal, total))
            for goal, cost in costs.items():
                assert table.min_edits(*goal) == cost
            for k in range(total + 1):
                rates = [Fraction(n, d) for (n, d), e in costs.items() if d and e <= k]
                expected = (min(rates), max(rates)) if rates else None
                assert table.extrema(k) == expected


def test_file_cli(tmp_path):
    file = tmp_path / "a report.json"
    cmd = [sys.executable, "-B", "-S", "-m", "scripts.visit_comparison", str(file)]
    file.write_text(json.dumps(example()))
    ok = subprocess.run(cmd, capture_output=True, text=True, check=True)
    assert json.loads(ok.stdout.splitlines()[-1])["eraseAt"] == 2
    file.write_bytes(b"{}")
    fail = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert fail.returncode == 1 and "Comparison rejected" in fail.stderr
