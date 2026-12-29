"""Score only against observed reference labels. No cue or media file is opened."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from typing import NamedTuple

from .study import joined, require


class Reading(NamedTuple):
    person: str
    first: str
    reach: str
    item: str
    state: str
    end: str
    opening: str
    head: str
    hand: str
    result: str
    late: str
    later: str


def eye(v):
    # Looking at an object already in hand falls outside the two shelf openings.
    return "X" if v == "I" else v


def normalize(visits):
    for slot, reference, answers in visits:
        state = reference["state"]
        item = "S" if state in "GTPNS" else "U" if state == "O" else state
        yield Reading(
            slot,
            eye(reference["opening"]),
            reference["reach"],
            item,
            state,
            reference["end"],
            answers["opening"]["look"],
            answers["head"]["look"],
            answers["hand"]["reach"],
            answers["hand"]["item"],
            eye(reference.get("later", "U")),
            answers["later"]["look"] if "later" in answers else "U",
        )


def ratio(num, denom):
    return round(num / denom, 6) if denom else None


def score(values):
    n = eligible = answered = correct = unsupported = 0
    for expected, observed in values:
        n += 1
        if "U" in expected:
            unsupported += int("U" not in observed)
            continue
        eligible += 1
        answered += int("U" not in observed)
        correct += int(observed == expected)
    return dict(
        n=n,
        eligible=eligible,
        answered=answered,
        correct=correct,
        wrong=answered - correct,
        unresolved=eligible - answered,
        unknown_reference=n - eligible,
        answered_on_unknown=unsupported,
        accuracy=ratio(correct, eligible),
        coverage=ratio(answered, eligible),
    )


def method(rows, row_pairs, estimate):
    def links(group, complete=False):
        for r in group:
            look, hand = estimate(r)
            if complete:
                yield r.first + r.reach + r.item, look + hand + r.result
            else:
                yield r.first + r.reach, look + hand

    return dict(
        opening=score((r.first, estimate(r)[0]) for r in rows),
        reach=score((r.reach, estimate(r)[1]) for r in rows),
        link=score(links(rows)),
        complete=score(links(rows, True)),
        row_link=score(links(row_pairs)),
        same=score(links(r for r in row_pairs if r.first == r.reach)),
        crossed=score(links(r for r in row_pairs if r.first != r.reach)),
    )


def paired(rows, baseline):
    # One unit per person. Resample wins, losses and eligible count together.
    pairs = defaultdict(Counter)
    for r in rows:
        if "U" in (r.first, r.reach):
            continue
        actual = (r.first, r.reach)
        a = (r.opening, r.hand) == actual
        b = baseline(r) == actual
        pairs[r.person][int(a) - int(b)] += 1
    blocks = list(pairs.values())
    n = sum(p.total() for p in blocks)
    win = sum(p[1] for p in blocks)
    loss = sum(p[-1] for p in blocks)
    interval = None
    if len(blocks) >= 2:
        rng = random.Random(274391)
        draws = []
        for _ in range(2000):
            sample = rng.choices(blocks, k=len(blocks))
            draws.append(ratio(sum(p[1] - p[-1] for p in sample), sum(p.total() for p in sample)))
        draws.sort()
        interval = [draws[49], draws[1949]]
    return dict(
        people=len(blocks),
        links=n,
        candidate_only=win,
        baseline_only=loss,
        difference=ratio(win - loss, n),
        cluster_interval_95=interval,
    )


def binary(rows, reference, positive, negative, observed, detected):
    yes = [r for r in rows if reference(r) in positive]
    no = [r for r in rows if reference(r) in negative]
    hits = sum(observed(r) in detected for r in yes)
    false = sum(observed(r) in detected for r in no)
    return dict(
        positives=len(yes),
        hits=hits,
        misses=len(yes) - hits,
        including_unresolved_misses=sum(observed(r) == "U" for r in yes),
        negatives=len(no),
        false_claims=false,
        unresolved_controls=sum(observed(r) == "U" for r in no),
        sensitivity=ratio(hits, len(yes)),
        false_claim_rate=ratio(false, len(no)),
        unknown_reference=len(rows) - len(yes) - len(no),
        claims_on_unknown=sum(
            reference(r) not in positive + negative and observed(r) in detected for r in rows
        ),
    )


def matrix(values, keys, labels):
    pairs = Counter(values)
    return {k: {v: pairs[k, v] for v in labels} for k in keys}


def matched_openings(rows, late, methods):
    # Use only observed conditions. Pair by capture order within a block,
    # without replacement or looking at answers when choosing the pairs.
    groups = defaultdict(lambda: {"A": [], "B": []})
    eligible = 0
    for r in rows:
        if r.first not in "AB" or r.reach not in "AB" or r.state not in "RHGT":
            continue
        if r.end != "V" or (late and r.late not in "AB"):
            continue
        groups[r.person, r.reach, r.state, r.late][r.first].append(r)
        eligible += 1
    pairs = [pair for g in groups.values() for pair in zip(g["A"], g["B"], strict=False)]

    def outcomes(estimate):
        counts = Counter()
        for a, b in pairs:
            first, second = estimate(a), estimate(b)
            looks = first[0] + second[0]
            if looks == "AB":
                counts["both_correct"] += 1
                counts["both_links"] += int(first[1] == a.reach and second[1] == b.reach)
            elif looks == "BA":
                counts["reversed"] += 1
            else:
                counts[
                    "unresolved" if "U" in looks else "elsewhere" if "X" in looks else "unchanged"
                ] += 1
        return {
            k: counts[k]
            for k in ("both_correct", "reversed", "unchanged", "elsewhere", "unresolved", "both_links")
        }

    return dict(
        comparable_visits=eligible,
        pairs=len(pairs),
        unpaired_visits=eligible - 2 * len(pairs),
        methods={k: outcomes(f) for k, f in methods.items()},
    )


def summary(meta, split, visits, status):
    rows = list(normalize(visits))
    row_pairs = [r for r in rows if r.first in "AB" and r.reach in "AB"]
    baselines = {
        "head_plus_hand": lambda r: (r.head, r.hand),
        "same_row": lambda r: (r.opening, r.opening if r.opening in "AB" else "U"),
        "hand_as_look": lambda r: (r.hand if r.hand in "AB" else "U", r.hand),
    }
    methods = {"candidate": lambda r: (r.opening, r.hand), **baselines}
    report = dict(
        schema="sightline-visit-pilot/1",
        split=split,
        synthetic=meta["synthetic"],
        slots=meta["slots"][split],
        contributors=len({r.person for r in rows}),
        planned=status.total(),
        recorded=len(rows),
        unavailable=status["M"],
        withdrawn_visits=status["W"],
        held_item_looks=sum(ref["opening"] == "I" for _, ref, _ in visits),
        reference_rows=matrix(((r.first, r.reach) for r in rows), "ABXU", "ABNU"),
        methods={k: method(rows, row_pairs, f) for k, f in methods.items()},
        matched_openings=matched_openings(rows, meta["late"], methods),
        paired_link={k: paired(rows, f) for k, f in baselines.items()},
        paired_row_link={k: paired(row_pairs, f) for k, f in baselines.items()},
        item=score((r.item, r.result) for r in rows),
        reach=binary(rows, lambda r: r.reach, "AB", "N", lambda r: r.hand, "AB"),
        removal=binary(rows, lambda r: r.state, "RHO", "GTPNS", lambda r: r.result, "RH"),
        returned=binary(rows, lambda r: r.state, "R", "HGTPNS", lambda r: r.result, "R"),
        action_table=matrix(((r.state, r.result) for r in rows), "RHOGTPNSU", "RHSU"),
        reach_table=matrix(((r.state, r.hand) for r in rows), "RHOGTPNSU", "ABNU"),
        removal_ends={
            key: score((r.item, r.result) for r in rows if r.state in "RHO" and r.end == key)
            for key in "VCU"
        },
        claims_on_covered_ends=sum(r.state in "RHO" and r.end == "C" and r.result in "RH" for r in rows),
    )
    if meta["late"]:
        targets = [r for r in rows if r.late in "AB" and r.reach in "AB"]
        changes = [r for r in rows if r.first in "AB" and r.late in "AB" and r.first != r.late]
        report["later"] = dict(
            look=score((r.late, r.later) for r in rows),
            held_item_looks=sum(ref["later"] == "I" for _, ref, _ in visits),
            reference_rows=matrix(((r.late, r.reach) for r in rows), "ABXU", "ABNU"),
            with_reach=score((r.late, r.later) for r in targets if r.late == r.reach),
            against_reach=score((r.late, r.later) for r in targets if r.late != r.reach),
            switches=score((r.first + r.late, r.opening + r.later) for r in changes),
        )
    return report


def counts(visits, synthetic):
    cells = Counter((r.opening, r.hand, r.result) for r in normalize(visits))
    require(0 < cells.total() <= 1000, "Shopper counts exports require 1 to 1,000 recorded visits.")
    return dict(
        schema="sightline-shelf-visits/1",
        source="sample" if synthetic else "local",
        reader="import",
        total=cells.total(),
        counts=[dict(look=k[0], reach=k[1], item=k[2], n=v) for k, v in sorted(cells.items())],
        legend=dict(
            looks=dict(A="Upper row", B="Lower row", X="Elsewhere", U="Unclear"),
            reaches=dict(A="Upper row", B="Lower row", N="None seen", U="Unclear"),
            items=dict(R="Out and back", H="Held out", S="No lift visible", U="Unclear"),
        ),
        scope=("Synthetic rehearsal only. " if synthetic else "")
        + "One prediction per recorded visit. Imported estimates are unverified.",
    )


def evaluate(root, split, *, export=False):
    meta, visits, status = joined(root, split)
    return summary(meta, split, visits, status), counts(visits, meta["synthetic"]) if export else None
