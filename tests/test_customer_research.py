"""Counterexamples to shortcuts in the customer studies. No private images required."""

from collections import Counter
from fractions import Fraction

import numpy as np
import pytest

from scripts import after_check
from scripts import attention_order as order
from tools.customer import score
from tools.customer.trial import SLOTS, TAILS, key, plan, prompts
from tools.merl.after import eligible


def test_followup_reconciles():
    study = after_check.verify()
    study["all"]["full_pairs"]["both"] += 1
    with pytest.raises(ValueError, match="Unbalanced"):
        after_check.check(study)


def test_inspection_requires_stable_before_and_after():
    cases = [
        (1, [[50, 79]]),  # reaches before a withdrawal are fine
        (2, [[80, 100], [220, 249], [350, 390], [500, 540], [700, 720], [800, 820]]),
        (4, [[101, 155], [240, 300], [391, 420], [560, 590], [821, 890]]),
        (5, [[752, 799]]),
    ]

    def timeline():
        data = [np.empty((0, 2), dtype=int) for _ in range(5)]
        for k, intervals in cases:
            data[k - 1] = np.asarray(intervals)
        return data

    counts = Counter()
    assert list(eligible(timeline(), 905, {830}, counts)) == [
        (4, (80, 100, 101, 155)),
        (4, (500, 540, 560, 590)),
    ]
    assert counts == dict(withdrawals=6, product=2, overlap=1, unstable_next=1, gap=1, previous=1)
    conflict = timeline()
    conflict[2] = np.array([[120, 121]])
    assert (4, (80, 100, 101, 155)) not in list(eligible(conflict, 905, set(), Counter()))


def test_same_marginals_different_pairs():
    a = "1231?x-"
    b = "2311?x-"
    assert Counter(a) == Counter(b)
    assert order.exchangeable(a, "12", "12") == Fraction(2, 12)
    assert order.exchangeable(b, "23", "12") == Fraction(2, 12)
    assert order.exchangeable(b, "2?", "12") == 0
    assert order.exchangeable(a, "12", "11") == Fraction(2, 12)
    assert order.between("1", "1-121") == "!"
    assert order.between("1", "1111") == "="
    assert order.between("1", "1-1") == "?"
    assert order.between("1", "1x1") == "!"
    assert order.between("x", "") == "."


def test_pair_transitions():
    report = order.verify()["summary"]
    assert report["repeated"]["changed"] == 50
    assert report["cell"]["astra"]["event_exact"] == 76
    assert report["row"]["astra"]["exact"] == 265
    assert report["cell"]["astra"]["exact"] == 124
    assert report["triples"]["event"] == 34


def test_shuffled_protocol_binding():
    scripts = prompts()
    pictures = {"00" * 32, "ab" * 32}
    items = sorted(pictures)
    assert key(scripts[1], items) != key(scripts[1], items[::-1])
    assert key(scripts[1], items) != key(scripts[4], items)
    assert sum(map(len, plan().values())) == 100
    assert score.interpret(1, "U") == "U"
    assert score.interpret(4, "NS") == "NS"
    assert score.interpret(4, "SX") == "UU"
    assert score.interpret(5, "AAR extra") == "UUU"
    assert score.interpret(5, "BBS", False) == "UUU"
    assert score.interpret(5, "XNH") == "XNH"


def test_never_derive_look_from_reach():
    split = {k: k for k in SLOTS} | {t: score.given(t) for t in TAILS}
    shortcut = {
        f"{start}-{t}": (split[t][0] if t != "idle" else start) + split[t]
        for start in SLOTS
        for t in TAILS
    }
    rows, stats = score.score(split | shortcut)
    assert len(rows) == 14
    assert stats["split"]["all"] == 14
    assert stats["joint"]["aligned"] == stats["joint"]["links"] == 2
    assert stats["joint"]["crossed"] == 0
    assert stats["variedOpenings"] == 2
    split.update(gripA="AH", approachB="BR", idle="UU")
    _, stats = score.score(split | shortcut)
    assert stats["unique"]["falsePulls"] == 2
    assert stats["unique"]["falseReturns"] == 1
    assert stats["split"]["falsePulls"] == 4
    assert stats["split"]["unresolved"] == 2
