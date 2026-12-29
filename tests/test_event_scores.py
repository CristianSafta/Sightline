"""Small hand-checked untrimmed clock cases with no private files."""

from collections import Counter

import pytest

from tools.merl.windows import Action, chains
from tools.shelf_events.picker import bracket, from_pair
from tools.shelf_events.score import index, match, measure, pair_counts, possible, role_scores


def example():
    actions = [
        Action(1, 36, 5),
        Action(37, 62, 1),
        Action(63, 84, 3),
        Action(85, 109, 2),
        Action(110, 137, 4),
        Action(141, 180, 1),
        Action(181, 203, 2),
    ]
    targets = {c.reach: c for c in chains(actions, Counter())}
    assert list(targets) == [actions[1]]
    return actions, targets


def test_hit_requires_this_chain_and_interior_labels():
    actions, targets = example()
    chain = next(iter(targets.values()))
    good = [8, 43, 72, 103, 133]
    assert all(role_scores(actions, chain, good).values())
    assert role_scores(actions, chain, [8, 43, 72, 103, 134])["five"]
    assert not role_scores(actions, chain, [8, 43, 72, 103, 136])["five"]
    assert not role_scores(actions, chain, [8, 43, 72, 182, 195])["both"]
    assert not role_scores(actions, chain, [38, 43, 72, 103, 133])["prior_both"]
    assert not role_scores(actions + [Action(35, 47, 5)], chain, good)["both"]
    assert not role_scores(actions, chain, [8, 38, 72, 103, 133])["reach"]
    assert role_scores(actions, chain, [8, 39, 72, 103, 133])["reach"]


def test_distinct_match_gives_the_first_cue_and_counts_review_cost():
    a = Action(30, 70, 1)
    b = Action(30, 45, 1)
    c = Action(94, 155, 1)
    proposals = bracket([32, 33, 42, 84, 124], [], 160)
    counts, used = match(proposals, [a, b, c])
    assert [used[e].cue for e in (a, b, c)] == [33, 32, 124]
    assert counts["offers"] == 5
    assert counts["matches"] == 3 and counts["timely"] == 2 and counts["late"] == 1
    assert counts["duplicate"] == counts["inactive"] == 1
    assert counts["failed"] == 2
    assert counts["span_steps"] == sum(q.picked[-1] - q.picked[0] for q in proposals)
    assert counts["unique_steps"] == 158


def test_missed_gesture_and_control_without_annotation_lookahead():
    events, targets = example()
    seq = [from_pair(43, 103, 203)]
    covered, matched = measure("paired", seq, events, targets)
    assert covered.stats["prior_both"] == covered.stats["five"] == 1
    assert covered.stats["exact"] == 1 and covered.stats["with_reverse"] == 1
    assert covered.success == set(targets)
    assert possible(events, targets, seq, matched, 203)["prior_both"] == 1
    missed, matched = measure("paired", [], events, targets)
    assert not missed.success and missed.stats["prior_both"] == 0 and not matched
    assert not possible(events, targets, [], {}, 203)["prior_both"]
    fallback = bracket([43], [], 203)
    other, matched = measure("paired", fallback, events, targets)
    assert other.costs["fallback"] == other.stats["without_reverse"] == 1
    assert not other.stats["exact"]
    assert possible(events, targets, fallback, matched, 203)["exact"] == 1
    stop = bracket([43, 66], [], 203)
    no, matched = measure("paired", stop, events, targets)
    assert not possible(events, targets, stop, matched, 203)["exact"]
    # The last picture still catches this withdrawal in the flexible score.
    assert no.stats["prior_both"] == 1 and no.stats["exact"] == 0
    assert pair_counts(covered.success, missed.success, len(targets)) == {
        "gain": 1,
        "loss": 0,
        "together": 0,
        "neither": 0,
    }


def test_ordering_pictures_cannot_shift_a_trigger():
    good = dict(cue=52, backward=None, picked=[10, 30, 50, 70, 90], clipped=False)
    assert index([good], 100)[0].cue == 52
    for bad in (
        dict(cue=False),
        dict(backward=52),
        dict(picked=[10, 50, 30, 70, 90]),
        dict(clipped="false"),
    ):
        with pytest.raises(ValueError):
            index([{**good, **bad}], 100)
    with pytest.raises(ValueError):
        index([good, good], 100)
