"""Count whole blocks including people, unanswered trials and failures.

Inputs in this module are in time order. Each four-letter string follows
22, 25, 52, 55. A means earlier and B means later. Only 25 and 52 have a
correct side. U is an explicit abstention. X never earns credit.
"""

from collections import Counter

from tools.turn_pairs.design import EDGES, MATCHED, PAIRS, side

CODES = "ABUX"
BASE = ("visible", "head", "intel0", "intel2", "intel5")
SUBSET = ("visible", "eyes", "lower", "quarter", "eighth", "intel2", "quarter2", "eighth2")
LOCAL = {"intel0": (0, 0), "intel2": (0, 1), "intel5": (0, 2), "quarter2": (2, 1), "eighth2": (3, 1)}
CHANGE_STATES = ("both", "reverse", "sameSide", "incomplete")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def chrono(local):
    """Earlier public Intel ledger used the order left, middle, right."""
    index = {}
    for row in local:
        if row["case"] not in ("turnSame", "turnChanged"):
            continue
        p, e = row["poses"], row["markers"]
        reverse = p == "lm"
        if reverse:
            p, e = p[::-1], e[::-1]
        require(p in PAIRS and e in EDGES, "Unknown local comparison")
        k = row["group"], p, e
        require(k not in index, "Duplicate local comparison")
        require((e[0] == e[1]) == (row["case"] == "turnSame"), "Bad control")
        calls = {key: side(row["calls"][i][j], not reverse) for key, (i, j) in LOCAL.items()}
        index[k] = (row["close"], row["steady"], calls)
    return index


def assemble(rows, local):
    evidence = chrono(local)
    result = []
    for row in rows:
        g, p = row["group"], row["poses"]
        geometry = row["geometry"]
        methods = {
            k: "".join(side(v, row["earlierLeft"]) for v in seq) for k, seq in row["answers"].items()
        }
        methods["head"] = geometry["head"]
        for i, marker in enumerate(EDGES):
            close, steady, methods_local = evidence.pop((g, p, marker))
            require(
                close is geometry["close"][i] and steady is geometry["steady"][i], "Frame flags disagree"
            )
            for key, letter in methods_local.items():
                methods[key] = methods.get(key, "") + letter
        result.append({**row, "methods": methods})
    require(not evidence, "Extra local comparison")
    return result


def classify(seq):
    require(isinstance(seq, str) and len(seq) == 4 and set(seq) <= set(CODES), "Bad panel outcomes")
    x, y = seq[1:3]
    if x == "B" and y == "A":
        return "both"
    if x == "A" and y == "B":
        return "reverse"
    if x == y and x in "AB":
        return "sameSide"
    return "incomplete"


def vector(seq):
    """Per-block numerators. Changes and controls each have two chances."""
    state = classify(seq)
    both = int(state == "both")
    withheld = seq[0] == seq[3] == "U"
    right = (seq[1] == "B") + (seq[2] == "A")
    wrong = (seq[1] == "A") + (seq[2] == "B")
    direction = (seq[0] in "AB") + (seq[3] in "AB")
    return dict(
        both=both,
        strict=int(both and withheld),
        correct=right,
        opposite=wrong,
        direction=direction,
        gap=right + wrong - direction,
        signed=right - wrong,
        controlsWithheld=int(withheld),
        resolved=int(all(v in "AB" for v in seq[1:3])),
    )


def tally(rows, method):
    answers = Counter()
    people = {k: set() for k in ("both", "strict", "opposite", "direction")}
    groups = set()
    states = Counter()
    failed = 0
    withheld = 0
    for r in rows:
        seq = r["methods"][method]
        m = vector(seq)
        for k in people:
            if m[k]:
                people[k].add(r["group"])
        groups.add(r["group"])
        states[classify(seq)] += 1
        failed += "X" in seq
        withheld += m["controlsWithheld"]
        answers.update(zip(EDGES, seq, strict=True))

    def counts(k):
        return {letter: answers[k, letter] for letter in CODES}

    a, b, c, d = map(counts, EDGES)
    correct = b["B"] + c["A"]
    opposite = b["A"] + c["B"]
    directions = a["A"] + d["A"] + a["B"] + d["B"]
    return dict(
        blocks=len(rows),
        people=len(groups),
        states={k: states[k] for k in CHANGE_STATES},
        strict=sum(vector(r["methods"][method])["strict"] for r in rows),
        bothWithheld=withheld,
        anyFailed=failed,
        withAtLeastOne={k: len(v) for k, v in people.items()},
        changes=dict(right=correct, opposite=opposite, unclear=b["U"] + c["U"], failed=b["X"] + c["X"]),
        same=dict(
            direction=directions,
            earlier=a["A"] + d["A"],
            later=a["B"] + d["B"],
            unclear=a["U"] + d["U"],
            failed=a["X"] + d["X"],
        ),
        byMarker={k: counts(k) for k in EDGES},
        signed=correct - opposite,
        gap=correct + opposite - directions,
    )


def transitions(rows, first, second):
    """No filtering out U or X. Counts use the same two changes and two controls."""
    changes = Counter()
    controls = Counter()
    states = Counter()
    binary = {k: Counter() for k in ("both", "strict", "resolved", "controlsWithheld")}
    for row in rows:
        a, b = (row["methods"][key] for key in (first, second))
        u, v = vector(a), vector(b)
        states[classify(a), classify(b)] += 1
        for k in binary:
            binary[k][u[k], v[k]] += 1
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            if i == 1:
                # The correct choice on 25 is B. Unify with 52 where it is A.
                x, y = side(x, False), side(y, False)
            (controls if i in (0, 3) else changes)[x, y] += 1

    def grid(counter, levels):
        return [[counter[x, y] for y in levels] for x in levels]

    return dict(
        changes=grid(changes, CODES),
        controls=grid(controls, CODES),
        states=grid(states, CHANGE_STATES),
        **{k: grid(count, (1, 0)) for k, count in binary.items()},
    )


def edge_groups(r, i):
    g = r["geometry"]
    if i in (0, 3):
        if g["close"][i]:
            yield "close"
            if g["steady"][i]:
                yield "closeSteady"
        return
    if i == 2:
        if g["head"][i] == "B":
            yield "earlierConflict"
            if g["cameraHead"][i] == "B":
                yield "earlierBothConflict"
        if g["earlierBothOverOne"]:
            yield "earlierStrongConflict"
        if g["headRelativeFlip"]:
            yield "headRelativeReversal"
    correct = "B" if i == 1 else "A"
    yield "screen" + side(correct, r["earlierLeft"])


def edge_tallies(rows, method):
    out = {}
    for r in rows:
        for i, answer in enumerate(r["methods"][method]):
            for key in edge_groups(r, i):
                group = out.setdefault(key, (set(), Counter()))
                group[0].add(r["group"])
                group[1][side(answer, i != 1)] += 1
    return {
        k: dict(people=len(ids), pairs=c.total(), counts=[c[z] for z in CODES])
        for k, (ids, c) in out.items()
    }


def block_groups(rows):
    yield "all", rows
    for p in PAIRS:
        yield p, [r for r in rows if r["poses"] == p]
    close = [r for r in rows if r["geometry"]["close"][0] and r["geometry"]["close"][3]]
    yield "close", close
    yield "steady", [r for r in rows if all(r["geometry"]["steady"])]
    yield "closeSteady", [r for r in close if all(r["geometry"]["steady"])]


def delays(rows, method):
    by_id = {(r["group"], r["poses"]): r for r in rows}
    grid = Counter()
    for p, a, b in MATCHED:
        later, earlier = by_id[a, p], by_id[b, p]
        require(later["earlierLeft"] == earlier["earlierLeft"], "Crossed match layout")
        grid[side(later["methods"][method][1], False), earlier["methods"][method][2]] += 1
    return [[grid[x, y] for y in CODES] for x in CODES]
