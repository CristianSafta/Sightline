"""The visit pilot uses real forms throughout, even for synthetic checks."""

import csv
import json
import re
import shutil
from collections import Counter
from itertools import product

import pytest

from sightline.customer_counts import Save
from tools.visit_pilot.__main__ import main, rehearse
from tools.visit_pilot.scoring import counts, evaluate
from tools.visit_pilot.study import REFERENCE_ROLES, SPLITS, forms, joined, plan, roster, seal


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def rewrite(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)


def fill(path, values):
    header, *rows = read(path)
    rewrite(path, [header, *([code, *values(code)] for code, *_ in rows)])


@pytest.fixture(scope="module")
def example(tmp_path_factory):
    root = tmp_path_factory.mktemp("pilot") / "private-person-name"
    rehearse(root)
    return root


@pytest.fixture
def copy(example, tmp_path):
    return shutil.copytree(example, tmp_path / "trial")


@pytest.mark.parametrize("late,per_slot", [(False, 24), (True, 48)])
def test_independent_balanced_conditions_and_isolated_aliases(tmp_path, late, per_slot):
    root = tmp_path / "trial"
    plan(root, 1, 2, late)
    seen = set()
    for split, slots in zip(SPLITS, (1, 2), strict=True):
        meta, routes = roster(root, split)
        assert not meta["synthetic"]
        assert len(routes) == per_slot * slots
        people = {r["slot"] for r in routes}
        assert len(people) == slots and seen.isdisjoint(people)
        seen.update(people)
        for key in ("capture", *forms(late)):
            codes = {r[key] for r in routes}
            assert len(codes) == len(routes) and seen.isdisjoint(codes)
            seen.update(codes)
        _, *cards = read(root / "private" / (split + "-cues.csv"))
        _, *status = read(root / "private" / (split + "-status.csv"))
        assert status == [[r[2], ""] for r in cards]
        for person in people:
            assigned = [r for r in cards if r[0] == person]
            assert [int(r[1]) for r in assigned] == list(range(1, per_slot + 1))
            assert {r[2] for r in assigned} == {r["capture"] for r in routes if r["slot"] == person}
            for action in ["short", "grip", "back", "keep", "covered", "held", "still"]:
                expected = product(
                    "AB", "AB" if late else "-", "-" if action in ("held", "still") else "AB"
                )
                assert Counter(tuple(c[3:6]) for c in assigned if c[6] == action) == Counter(expected)
            assert Counter(c[7] for c in assigned if c[6] == "covered") == {
                "Hold it": per_slot // 12,
                "Replace it": per_slot // 12,
            }
            for index in (3, 4, 5) if late else (3, 5):
                cells = Counter((c[index], c[7]) for c in assigned if c[6] == "covered")
                assert len(cells) == 4 and set(cells.values()) == {per_slot // 24}
        printed = (root / "private" / (split + "-cards.html")).read_text(encoding="utf-8")
        assert printed.count("<main>") == len(routes) // 6
        assert printed.count("<article>") == len(routes)
        assert {p.stem for p in (root / split).iterdir()} == set(REFERENCE_ROLES)
        for role in REFERENCE_ROLES:
            header, *rows = read(root / split / (role + ".csv"))
            assert header == [role + "_id", *forms(late)[role]]
            assert [row[0] for row in rows] == sorted(r[role] for r in routes)
            assert all(not any(row[1:]) for row in rows)
    with pytest.raises(FileExistsError):
        plan(root, 1, 1)
    with pytest.raises(ValueError, match="at least one"):
        plan(tmp_path / "zero", 0, 1)


def test_synthetic_rehearsal_golden_totals_no_raw_fields(example):
    report, sample = evaluate(example, "held-out", export=True)
    assert report == json.loads((example / "rehearsal.json").read_bytes())
    assert report["synthetic"] and report["contributors"] == 2
    assert report["recorded"] == report["planned"] == 96
    candidate = report["methods"]["candidate"]
    assert candidate["link"] == dict(
        n=96,
        eligible=80,
        answered=68,
        correct=60,
        wrong=8,
        unresolved=12,
        unknown_reference=16,
        answered_on_unknown=8,
        accuracy=0.75,
        coverage=0.85,
    )
    assert candidate["complete"]["correct"] == 36
    assert candidate["complete"]["eligible"] == 72
    assert candidate["row_link"]["eligible"] == 56
    assert candidate["same"]["n"] == 32 and candidate["crossed"]["n"] == 24
    assert report["methods"]["same_row"]["crossed"]["correct"] == 0
    assert report["paired_link"]["head_plus_hand"] == dict(
        people=2,
        links=80,
        candidate_only=28,
        baseline_only=8,
        difference=0.25,
        cluster_interval_95=[0.2, 0.3],
    )
    assert report["paired_link"]["hand_as_look"]["difference"] == 0.45
    assert report["paired_link"]["same_row"]["difference"] == 0.55
    assert report["paired_row_link"]["same_row"]["links"] == 56
    assert report["paired_row_link"]["same_row"]["candidate_only"] == 24
    matched = report["matched_openings"]
    assert matched["pairs"] == 8 and matched["unpaired_visits"] == 16
    assert matched["methods"]["head_plus_hand"]["unchanged"] == 8
    assert matched["methods"]["same_row"]["both_correct"] == 8
    assert matched["methods"]["same_row"]["both_links"] == 0
    assert matched["methods"]["candidate"]["both_links"] == 8
    assert report["later"]["against_reach"]["n"] == 16
    assert report["later"]["against_reach"]["correct"] == 0
    assert report["later"]["switches"]["correct"] == 16
    assert report["later"]["held_item_looks"] == 16
    assert report["reference_rows"]["X"]["N"] == 16
    assert report["removal"] == dict(
        positives=40,
        hits=16,
        misses=24,
        including_unresolved_misses=16,
        negatives=48,
        false_claims=12,
        unresolved_controls=0,
        sensitivity=0.4,
        false_claim_rate=0.25,
        unknown_reference=8,
        claims_on_unknown=0,
    )
    assert report["returned"]["unknown_reference"] == 16
    assert report["returned"]["false_claims"] == 8
    assert report["action_table"]["G"]["R"] == 8
    assert report["action_table"]["P"]["H"] == report["reach_table"]["P"]["A"] == 4
    assert report["removal_ends"]["C"]["n"] == 16
    assert report["removal_ends"]["C"]["eligible"] == 8
    assert report["claims_on_covered_ends"] == 8
    assert sample == json.loads((example / "rehearsal-counts.json").read_bytes())
    assert sample.keys() == {"schema", "source", "reader", "total", "counts", "legend", "scope"}
    assert sample["schema"] == "sightline-shelf-visits/1"
    assert sample["source"] == "sample" and sample["reader"] == "import"
    saved = Save(id="0" * 32, source="sample", reader="import", counts=sample["counts"])
    assert sum(c.n for c in saved.counts) == sample["total"] == 96
    body = json.dumps([report, sample])
    assert example.name not in body and not re.search(r"v[0-9a-f]{16}|[0-9a-f]{64}", body)


def test_scoring_ignores_private_cues_row_order_and_practice(copy):
    expected = evaluate(copy, "held-out", export=True)
    (copy / "private" / "held-out-cues.csv").write_text("name,path\nPat,Pat.mp4", encoding="utf-8")
    (copy / "private" / "held-out-cards.html").unlink()
    (copy / "practice" / "hand.csv").unlink()
    for path in (copy / "held-out").glob("*.csv"):
        header, *rows = read(path)
        rewrite(path, [header, *reversed(rows)])
    assert evaluate(copy, "held-out", export=True) == expected


def test_matched_pairs_stay_fixed_through_abstentions_and_reversals(copy):
    routes = roster(copy, "held-out")[1]
    changes = {}
    for index, guesses in enumerate(("BA", "BB", "XA", "UX")):
        for offset, guess in zip((0, 9), guesses, strict=True):
            changes[routes[12 * index + offset]["opening"]] = guess
    path = copy / "held-out" / "opening.csv"
    header, *rows = read(path)
    rewrite(path, [header, *([code, changes.get(code, answer)] for code, answer in rows)])
    report, _ = evaluate(copy, "held-out")
    matched = report["matched_openings"]
    assert matched["pairs"] == 8
    assert matched["methods"]["candidate"] == dict(
        both_correct=4, reversed=1, unchanged=1, elsewhere=1, unresolved=1, both_links=4
    )


@pytest.mark.parametrize(
    "failure", ["missing", "duplicate", "other_role", "practice", "blank", "name", "extra"]
)
def test_blinded_prediction_forms_are_closed_sets(copy, failure, capsys):
    path = copy / "held-out" / "opening.csv"
    rows = read(path)
    if failure == "missing":
        rows.pop()
    elif failure == "duplicate":
        rows.append(rows[1])
    elif failure == "other_role":
        rows[1][0] = read(copy / "held-out" / "head.csv")[1][0]
    elif failure == "practice":
        rows[1][0] = read(copy / "practice" / "opening.csv")[1][0]
    elif failure == "blank":
        rows[1][1] = ""
    elif failure == "name":
        rows[1][1] = "Pat/Pete.mp4"
    else:
        rows[0].append("Pat/Pete.mp4")
    rewrite(path, rows)
    target = copy / "score.json"
    with pytest.raises(SystemExit):
        main(["score", str(copy), "--split", "held-out", "--report", str(target)])
    err = capsys.readouterr().err
    assert not target.exists() and "Pat/Pete.mp4" not in err and rows[1][0] not in err


@pytest.mark.parametrize("fault", ["missing", "edit", "routes", "reseal"])
def test_seal_detects_later_changes(copy, fault):
    if fault == "missing":
        (copy / "private" / "held-out.lock").unlink()
    elif fault == "edit":
        path = copy / "held-out" / "eye.csv"
        rows = read(path)
        rows[1][1] = "A" if rows[1][1] != "A" else "B"
        rewrite(path, rows)
    elif fault == "routes":
        path = copy / "private" / "routes.csv"
        rewrite(path, read(path))
    else:
        with pytest.raises(ValueError, match="already sealed"):
            seal(copy, "held-out")
        return
    with pytest.raises(ValueError, match="seal|routes"):
        evaluate(copy, "held-out")


def test_missing_and_withdrawn_never_release_data_or_substitute_for_unknown(tmp_path):
    root = tmp_path / "example"
    main(["plan", str(root), "--practice", "1", "--held-out", "2"])
    split = root / "held-out"
    routes = roster(root, "held-out")[1]
    status = root / "private" / "held-out-status.csv"
    with pytest.raises(ValueError, match="blank"):
        seal(root, "held-out")
    for role, val in (("eye", "U"), ("side", "UU"), ("view", "U")):
        fill(split / (role + ".csv"), lambda _, v=val: v)
    fill(status, lambda c: "W" if c == routes[0]["capture"] else "Y")
    with pytest.raises(ValueError, match="entire volunteer"):
        seal(root, "held-out")
    withdrawn = {r["capture"] for r in routes[:24]}
    only = routes[-1]
    fill(status, lambda c: "W" if c in withdrawn else "Y" if c == only["capture"] else "M")
    side = split / "side.csv"
    fill(side, lambda _: "NR")
    with pytest.raises(ValueError, match="Conflicting"):
        seal(root, "held-out")
    fill(side, lambda _: "AR")
    with pytest.raises(ValueError, match="only U"):
        seal(root, "held-out")
    fill(side, lambda c: "AR" if c == only["side"] else "UU")
    main(["seal", str(root), "--split", "held-out"])
    for role, val in (("opening", "B"), ("head", "U"), ("hand", "UU")):
        path = split / (role + ".csv")
        assert read(path)[1:] == [[only[role], *([""] * len(val))]]
        fill(path, lambda _, v=val: v)
    actual, sample = evaluate(root, "held-out", export=True)
    assert actual["planned"] == 48 and actual["unavailable"] == 23 and actual["withdrawn_visits"] == 24
    assert actual["contributors"] == actual["recorded"] == 1 and "later" not in actual
    assert actual["methods"]["candidate"]["opening"]["answered_on_unknown"] == 1
    assert actual["methods"]["candidate"]["link"]["accuracy"] is None
    assert actual["paired_link"]["same_row"]["cluster_interval_95"] is None
    assert actual["removal"]["misses"] == actual["removal"]["including_unresolved_misses"] == 1
    assert sample["source"] == "local" and sample["counts"] == [dict(look="B", reach="U", item="U", n=1)]


def test_missing_cohort_has_no_scores_and_cannot_release_stale_predictions(tmp_path):
    root = tmp_path / "pilot"
    plan(root, 1, 1)
    split = root / "practice"
    fill(root / "private" / "practice-status.csv", lambda _: "M")
    for role in REFERENCE_ROLES:
        value = "U" * len(forms(False)[role])
        fill(split / (role + ".csv"), lambda _, v=value: v)
    stale = split / "hand.csv"
    stale.write_text("other subject", encoding="utf-8")
    with pytest.raises(ValueError, match="already exists"):
        seal(root, "practice")
    assert not (split / "opening.csv").exists()
    stale.unlink()
    seal(root, "practice")
    report, _ = evaluate(root, "practice")
    assert report["recorded"] == report["contributors"] == 0 and report["unavailable"] == 24
    assert report["removal"]["false_claim_rate"] is None
    assert report["methods"]["candidate"]["row_link"]["coverage"] is None
    assert report["matched_openings"]["pairs"] == 0
    with pytest.raises(ValueError, match="1,000"):
        evaluate(root, "practice", export=True)


def test_counts_are_optional_and_outputs_must_be_new(example, tmp_path):
    _, visits, _ = joined(example, "held-out")
    assert counts([visits[0]] * 1000, True)["total"] == 1000
    with pytest.raises(ValueError, match="1,000"):
        counts([visits[0]] * 1001, True)
    report, sample = tmp_path / "result.json", tmp_path / "table.json"
    command = [
        "score",
        str(example),
        "--split",
        "practice",
        "--report",
        str(report),
        "--counts",
        str(sample),
    ]
    with pytest.raises(SystemExit):
        main([*command[:5], str(tmp_path / "missing" / "result.json"), *command[6:]])
    assert not sample.exists()
    main(command)
    actual = json.loads(report.read_bytes())
    assert actual["recorded"] == 48 and actual["split"] == "practice"
    assert actual["paired_link"]["same_row"]["cluster_interval_95"] is None
    assert json.loads(sample.read_bytes())["total"] == 48
    with pytest.raises(SystemExit):
        main(command)
    assert json.loads(report.read_bytes()) == actual
