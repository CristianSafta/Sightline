"""Small synthetic alternatives, no recordings, model sessions or annotations."""

from __future__ import annotations

from itertools import count

import numpy as np
import pytest

from tools.glance.score import AUDIT, MODEL
from tools.merl.windows import Action
from tools.triage.prepare import best, questions, sequence, validate
from tools.triage.publish import resolve
from tools.triage.score import allocate, ending, gestures, inspect, interval, paired, quality


def example():
    return [
        Action(1, 25, 5),
        Action(26, 51, 1),
        Action(52, 81, 3),
        Action(82, 101, 2),
        Action(102, 124, 4),
        Action(126, 149, 1),
        Action(150, 184, 2),
        Action(185, 222, 5),
    ]


def candidate(pics, s=0.08):
    return dict(picked=pics, strength=s, values=[s, s + 0.1], clipped=False)


def trial():
    counter = count()
    parts = []

    def clip(*choices):
        parts.append(
            dict(part=next(counter), rows=list(choices), size=240, start=len(parts) * 240, failed=False)
        )

    clip(candidate([6, 14, 16, 17, 20]), candidate([22, 41, 57, 90, 119], 0.11))
    clip()
    shots = [
        dict(x, picked=[f + 480 for f in x["picked"]])
        for x in [candidate([7, 29, 61, 93, 123]), candidate([107, 131, 142, 174, 201])]
    ]
    clip(*shots)
    rec = dict(person=1, frames=720, cases=parts)
    labels = example() + [Action(a.start + 480, a.end + 480, a.kind) for a in example()]
    readings = {
        0: dict(gate="yes", still="shelf", context="product"),
        2: dict(gate="no", still="product", context="unknown"),
    }
    return rec, labels, readings


def test_award_requires_the_same_hand_action_and_not_an_overlapping_label():
    actions = example()
    pairs = gestures(actions)
    assert len(pairs) == 2 and pairs[-1].prior is None

    def choose(f):
        return inspect(1, 0, candidate(f), actions, pairs)

    assert choose([6, 28, 62, 90, 112]).opening
    assert choose([6, 28, 62, 90, 112]).exact == pairs[0]
    assert choose([7, 128, 138, 152, 202]).exact == pairs[1]
    assert choose([6, 27, 62, 90, 112]).exact is None
    assert choose([6, 27, 62, 90, 112]).inclusive == pairs[0]
    assert choose([6, 28, 62, 158, 172]).anywhere is None
    assert choose([6, 28, 91, 158, 180]).anywhere == pairs[0]
    actions.append(Action(27, 29, 5))
    assert choose([6, 28, 62, 90, 112]).exact is None
    assert choose([6, 28, 62, 90, 112]).inclusive is None


def test_invalid_join_and_unknown_reference():
    a = example()
    assert len(gestures(a[:2] + [Action(82, 99, 2)])) == 0
    assert len(gestures(a[:2] + [Action(81, 477, 2)])) == 0
    assert len(gestures(a[:2] + [Action(81, 476, 2)])) == 1
    assert ending(110, a) == "product"
    assert ending(124, a) is None
    assert ending(125, a) is None
    assert ending(224, a) is None
    assert ending(225, a) == "other"
    assert ending(191, a) == "shelf"


def test_multiple_offers_and_equal_budgets():
    rec, labels, readings = trial()
    s = quality([rec], {1: labels}, readings)
    assert s["totals"]["eligible"] == 4 and s["totals"]["empty"] == 1
    assert s["methods"]["strongest"]["hits"] == 2
    assert s["methods"]["first"]["hits"] == 1
    assert s["methods"]["all"]["hits"] == 3
    assert s["methods"]["oracle"]["hits"] == 2
    assert s["comparisons"]["strongestFirst"]["gain"] == 1
    assert s["comparisons"]["strongestFirst"]["low"] == 25
    assert s["comparisons"]["gateMatched"]["delta"] == 0
    assert s["gate"]["no"]["hits"] == 1
    assert s["excluded"] == 1 and s["comparisons"]["all"]["gain"] == 1
    assert s["comparisons"]["all"]["delta"] == 100 and not s["recommend"]
    assert s["terminal"]["still"]["product"]["shelf"] == 1
    assert s["methods"]["gate"]["offers"] == s["methods"]["matched"]["offers"] == 1


def test_single_gesture_cannot_win_twice():
    events = example()
    v = inspect(0, 0, candidate([6, 32, 59, 93, 114]), events, gestures(events))
    cost, hits = allocate([v, v])
    assert len(hits) == 1 and cost["opening"] == cost["duplicates"] == cost["extra"] == 1


def test_stable_strength_and_prompt_ordering():
    rec, _, _ = trial()
    choices = rec["cases"][-1]["rows"]
    assert best(choices) is choices[0]
    assert validate(choices[0]) == 0.08
    with pytest.raises(ValueError):
        validate(dict(choices[0], strength=0.15))
    rows = sequence({"trials": [rec]})
    assert len({code for code, _, _ in rows}) == 6
    assert rows == sequence({"trials": [rec]})
    prompts = questions()
    assert prompts["context"].split(b"\n\n")[1] == prompts["still"].split(b"\n\n")[1]
    assert prompts["gate"].endswith(b"unknown.\n")


def test_bad_attempts_remain_misses():
    rows = [("d", 0, "gate"), ("e", 0, "still"), ("f", 0, "context")]
    receipts = [
        dict(id=k, session=k, audit=dict.fromkeys(AUDIT, True), model=MODEL, reply="yes")
        for k, _, _ in rows
    ]
    receipts[2]["audit"]["picture"] = False
    decisions, issues = resolve(rows, receipts)
    assert decisions == {0: {"gate": "yes", "still": "invalid", "context": "invalid"}}
    assert issues == {"presentation": 1, "format": 1}
    receipts[1]["session"] = "d"
    with pytest.raises(ValueError):
        resolve(rows, receipts)


def test_empty_bootstrap_arms_have_no_numeric_statistic():
    matrix = np.array([[0], [0], [0]])
    result = interval([paired(set(), set(), 0)], matrix)
    assert result["missing"] == 3 and result["low"] is result["high"] is result["delta"] is None


def test_masks_recount_exact_inclusive_opening_and_endpoints():
    from tools.triage.recount import labels

    rec, events, _ = trial()
    source = np.empty(5, dtype=object)
    for k in range(5):
        source[k] = [(e.start, e.end) for e in events if e.kind == k + 1]
    boundaries, links, prior, check = labels(source, rec["frames"])
    targets = gestures(events)
    assert len(boundaries) == len(events)
    assert len(links) == len(targets) == 4 and len(prior) == 2
    rng = np.random.default_rng(251)
    samples = [[6, 41, 62, 90, 113], [20, 27, 60, 90, 114], [6, 28, 91, 158, 180]]
    samples.extend(sorted(rng.choice(rec["frames"], 5, replace=False) + 1) for _ in range(2000))
    samples.extend([1, 3, 4, 5, k] for k in range(6, rec["frames"] + 1))
    for picked in samples:
        alt = check(picked)
        observed = inspect(1, 0, candidate(picked), events, targets)
        for key, goal in (
            ("hits", observed.exact),
            ("inclusive", observed.inclusive),
            ("anywhere", observed.anywhere),
        ):
            assert alt[key] == (None if goal is None else events.index(goal.reach))
        assert observed.opening == (alt["opening"] is not None)
        assert observed.last == alt["ending"]


def test_independent_weights_allow_missing_reference_denominators():
    from tools.triage.recount import audit_pair

    draws = np.random.default_rng(27122692).integers(0, 18, (20000, 18))
    one = paired({0}, set(), 1)
    two = paired(set(), {0}, 2)
    empty = paired(set(), set(), 0)
    expected = interval([one, two] + 16 * [empty], draws)
    assert expected["missing"] > 0
    audit_pair({(9, 0)}, {(10, 0)}, {(9, 0), (10, 0), (10, 1)}, expected)
    audit_pair(set(), set(), set(), interval(18 * [empty], draws))


def test_public_count_check_matches_synthetic_private_report():
    from scripts.triage_check import audit

    rec, labels, reads = trial()
    report = quality([rec], {1: labels}, reads)
    assert audit(report) == {"clips": 3, "reviews": 2, "invalid": 0, "kept": 1, "automatic": False}
    # Invalid replies must be accounted for even on excluded endings.
    for group in reads.values():
        group.update(gate="invalid", context="invalid", still="invalid")
    invalid = quality([rec], {1: labels}, reads)
    assert audit(invalid)["invalid"] == 6
    assert not audit(invalid)["automatic"]


@pytest.mark.parametrize(
    "path",
    [
        "budget.read",
        "totals.intact",
        "totals.eligible",
        "totals.same",
        "methods.first.offers",
        "methods.all.hits",
        "multiple.oracle.offers",
        "gate.yes.offers",
        "gate.unknown.hits",
        "methods.matched.offers",
        "comparisons.gateMatched.gain",
        "comparisons.all.loss",
        "comparisons.all.delta",
        "comparisons.inspecting.low",
        "comparisons.strongestFirst.neither",
        "terminal.context.product.unknown",
        "omitted.still.shelf",
        "excluded",
        "recommend",
    ],
)
def test_public_arithmetic_rejects_inconsistent_tables(path):
    from scripts.triage_check import audit

    rec, labels, reads = trial()
    report = quality([rec], {1: labels}, reads)
    parent = report
    *pieces, end = path.split(".")
    for k in pieces:
        parent = parent[k]
    parent[end] = not parent[end] if path == "recommend" else parent[end] + 1
    with pytest.raises(ValueError):
        audit(report)
