"""Verify a downloaded two-report comparison independently. Python 3.12 standard library."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from pathlib import Path

# For a complete visit the first pattern gives the numerator and the
# second gives eligibility. No imputed relationships between the fields.
RULES = {
    "same": ("AA.|BB.", "[AB][AB]."),
    "return": ("..R", "..[RH]"),
    "topReturn": (".AR", ".A[RH]"),
    "bottomReturn": (".BR", ".B[RH]"),
    "lifted": ("..[RH]", "..."),
    "back": ("..R", "..."),
    "looked": ("A..", "[AB].."),
    "reached": (".A.", ".[AB]."),
}
CODES = ["".join(k) for k in product("ABX", "ABN", "RHS")]
ALL = "yno"
DEFINITIONS = {
    "same": "Among visits with two named rows, how often do the first look and the reach agree?",
    "return": "Among items seen out of place, how often did the clip show a return? A held item might go back later.",
    "topReturn": "Among visible lifts with an upper-row reach, how often did the clip show a return?",
    "bottomReturn": "Among visible lifts with a lower-row reach, how often did the clip show a return?",
    "lifted": "What share of all reviewed visits showed an item out of place, whether held out or returned?",
    "back": "What share of all reviewed visits showed an item come out and go back?",
    "looked": "Among visits with a first look at either row, how often was it the upper one?",
    "reached": "Among visits with a visible reach to either row, how often was it the upper one?",
}
SCOPE = "Two reported counts evaluated independently. The same clip could occur in both. Unclear fields can take every named value. One correction can replace all three observations for one visit. The budget is shared across the reports. Differences are B minus A, conditional on both rates being defined."


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def keys(data, fields):
    check(type(data) is dict and set(data) == set(fields.split()), "Unexpected comparison fields")


def signed(code, rule):
    yes, eligible = RULES[rule]
    return "y" if re.fullmatch(yes, code) else "n" if re.fullmatch(eligible, code) else "o"


def cell_options(report, question):
    keys(report, "source reader counts")
    check(
        report["source"] in ("sample", "local") and report["reader"] in ("operator", "import"),
        "Source or reader",
    )
    rows = report["counts"]
    check(type(rows) is list and 1 <= len(rows) <= 64, "Table size")
    seen = set()
    cells = Counter()
    for r in rows:
        keys(r, "look reach item n")
        check(type(r["n"]) is int and r["n"] > 0, "Visit count")
        code = "".join(
            r[field]
            for field in ("look", "reach", "item")
            if type(r[field]) is str and len(r[field]) == 1
        )
        check(
            re.fullmatch("[ABUX][ABNU][RHSU]", code) and code not in seen,
            "Invalid or repeated combination",
        )
        seen.add(code)
        cells[
            frozenset(signed(s, question) for s in CODES if re.fullmatch(code.replace("U", "."), s))
        ] += r["n"]
    check(cells.total() <= 1000, "Visit count limit")
    return cells


@dataclass(frozen=True)
class SetCounts:
    total: int
    fixed: tuple[int, int, int]
    possible: tuple[int, int, int]
    may_exclude: bool

    @classmethod
    def read(cls, report, question):
        cells = cell_options(report, question)
        return cls(
            cells.total(),
            tuple(cells[frozenset((k,))] for k in ALL),
            tuple(sum(n for group, n in cells.items() if k in group) for k in ALL),
            "o" in {signed(s, question) for s in CODES},
        )

    def public(self):
        yes, no, outside = self.fixed
        return {
            "total": self.total,
            "yes": yes,
            "no": no,
            "outside": outside,
            "open": self.total - yes - no - outside,
            "possibleYes": self.possible[0],
            "possibleNo": self.possible[1],
            "required": self.total - self.possible[2],
            "mayExclude": self.may_exclude,
        }

    def min_edits(self, hits, eligible):
        # With three destinations, all nontrivial Hall deficits concern a
        # single category or its complement. An unmatched visit costs one.
        goals = (hits, eligible - hits, self.total - eligible)
        check(min(goals) >= 0 and (self.may_exclude or not goals[2]), "Infeasible endpoint")
        return max(
            0,
            *(
                v
                for x, lo, hi in zip(goals, self.fixed, self.possible, strict=True)
                for v in (lo - x, x - hi)
            ),
        )

    def extrema(self, budget):
        # Independent of the UI's greedy construction. Enumerate every
        # possible positive denominator, then bound its yes and no counts.
        f_yes, f_no, f_out = self.fixed
        p_yes, p_no, p_out = self.possible
        lower = max(1, self.total - p_out - budget) if self.may_exclude else self.total
        upper = min(self.total, self.total - f_out + budget)
        minimum, maximum = None, None
        for d in range(lower, upper + 1):
            lo = max(0, f_yes - budget, d - p_no - budget)
            hi = min(d, p_yes + budget, d - f_no + budget)
            if lo > hi:
                continue
            if minimum is None or lo * minimum[1] < minimum[0] * d:
                minimum = lo, d
            if maximum is None or hi * maximum[1] > maximum[0] * d:
                maximum = hi, d
        if minimum is None:
            return None
        return Fraction(*minimum), Fraction(*maximum)


def point(s, cell):
    keys(cell, "n d changes")
    n, d, spent = (cell[k] for k in ("n", "d", "changes"))
    check(all(type(x) is int for x in (n, d, spent)) and d > 0, "Invalid fraction")
    check(s.min_edits(n, d) == spent, "Incorrect correction count")
    return Fraction(n, d)


def verify(data):
    from functools import lru_cache

    keys(data, "schema a b result definition scope")
    check(data["schema"] == "sightline-visit-comparison/1", "Not a comparison export")
    answer = data["result"]
    keys(answer, "question budget a b base range lead eraseAt emptyAt")
    q = answer["question"]
    check(type(q) is str and q in RULES, "Unknown question")
    check(data["definition"] == DEFINITIONS[q] and data["scope"] == SCOPE, "Changed question or scope")
    a, b = (SetCounts.read(data[name], q) for name in ("a", "b"))
    for name, table in (("a", a), ("b", b)):
        expected = table.public()
        check(
            answer[name] == expected
            and all(type(answer[name][k]) is type(v) for k, v in expected.items()),
            "Wrong totals",
        )
    empty = min((t.total - t.possible[2] for t in (a, b) if t.may_exclude), default=None)
    check(
        answer["emptyAt"] == empty and type(answer["emptyAt"]) is type(empty),
        "Wrong emptiness threshold",
    )

    @lru_cache(maxsize=2002)
    def rate(t, k):
        return t.extrema(k)

    def bounds(k):
        check(type(k) is int and 0 <= k <= a.total + b.total, "Invalid correction allowance")
        low, high = None, None
        for i in range(max(0, k - b.total), min(k, a.total) + 1):
            x = rate(a, i)
            y = rate(b, k - i)
            if x and y:
                left, right = y[0] - x[1], y[1] - x[0]
                low = left if low is None else min(low, left)
                high = right if high is None else max(high, right)
        return (low, high) if low is not None else None

    def interval(field, budget):
        expected = bounds(budget)
        proposed = answer[field]
        if expected is None:
            check(proposed is None, "Neither rate can be compared")
            return None
        keys(proposed, "min max canEmpty")
        check(proposed["canEmpty"] is (empty is not None and empty <= budget), "Missing empty case")
        for kind, target in zip(("min", "max"), expected, strict=True):
            edge = proposed[kind]
            keys(edge, "a b difference scale")
            observed = point(b, edge["b"]) - point(a, edge["a"])
            check(
                edge["a"]["changes"] + edge["b"]["changes"] <= budget,
                "Correction count exceeds allowance",
            )
            n, d = edge["difference"], edge["scale"]
            check(
                type(n) is type(d) is int and d == edge["a"]["d"] * edge["b"]["d"],
                "Wrong common denominator",
            )
            check(Fraction(n, d) == observed == target, "Wrong extreme difference")
        return expected

    base = interval("base", 0)
    interval("range", answer["budget"])
    lead = None
    if base and empty != 0:
        lead = "a" if base[1] < 0 else "b" if base[0] > 0 else None
    check(answer["lead"] == lead, "Wrong leading side")
    erased = answer["eraseAt"]
    if lead:
        check(type(erased) is int and 0 < erased <= a.total + b.total, "Missing threshold")
        before, after = bounds(erased - 1), bounds(erased)
        ok = before[1] < 0 <= after[1] if lead == "a" else before[0] > 0 >= after[0]
        check(ok, "Wrong first allowance that can remove the lead")
    else:
        check(erased is None, "Invented threshold")
    return {
        "question": q,
        "visits": [a.total, b.total],
        "lead": lead,
        "eraseAt": erased,
        "emptyAt": empty,
    }


def unique(pairs):
    check(len(pairs) == len(dict(pairs)), "Repeated JSON field")
    return dict(pairs)


def parse(raw):
    check(len(raw) <= 65536, "Comparison file too large")
    return verify(json.loads(raw, object_pairs_hook=unique))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="Comparison JSON downloaded from Shopper")
    args = parser.parse_args()
    try:
        with args.file.open("rb") as fp:
            result = parse(fp.read(65537))
    except (OSError, ValueError, TypeError, RecursionError) as error:
        parser.exit(1, f"Comparison rejected. {error}\n")
    print("Recounted both reports and verified attainable limits.")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
