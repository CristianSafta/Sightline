"""Audit published one-choice totals and paired cells without recordings or numeric libraries."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = "09ab24402c237d3ccda0cc614aaa6ea555210686faf5a7cb4ea77e23f1f4b6ff"
PLAN = "6697b0d05167994609b7db0db4d2580ebc53bc5f32a58073f6c62989a796cf2b"
LABELS = ("other", "reach", "withdraw", "inside", "product", "shelf")
WORDS = (*LABELS, "unknown", "invalid")


def check(test, msg):
    if not test:
        raise ValueError(msg)


def counts(row):
    check(all(type(n) is int and n >= 0 for n in row.values()), "Negative or non-count")


def compare(row, n, left, right):
    check(
        row["together"] + row["gain"] == left
        and row["together"] + row["loss"] == right
        and n == left + row["loss"] + row["neither"],
        "Pair accounting",
    )
    counts({k: row[k] for k in ["together", "gain", "loss", "neither", "missing"]})
    check(row["delta"] == (round(100 * (left - right) / n, 4) if n else None), "Paired estimate")
    check(
        (row["missing"] == 20000 and not n and row["low"] is row["high"] is None)
        or (row["missing"] < 20000 and n and -100 <= row["low"] <= row["high"] <= 100),
        "Interval bounds",
    )


def check_methods(rows, n, nonempty):
    check(
        set(rows) == {"first", "strongest", "last", "oracle", "all", "matched", "gate"},
        "Missing strategy",
    )
    for name, r in rows.items():
        counts(r)
        check(
            r["offers"] == r["extra"] + r["hits"]
            and r["clipped"] <= r["offers"]
            and r["opening"] <= r["hits"] <= min(r["inclusive"], r["anywhere"])
            and max(r["anywhere"], r["inclusive"]) <= min(n, r["offers"])
            and r["duplicates"] <= r["extra"],
            "Proposal tally",
        )
        if name in ("first", "strongest", "last", "oracle"):
            check(r["offers"] == nonempty, "Review count")
        if name != "all":
            check(
                r["offers"] <= nonempty and r["hits"] <= rows["oracle"]["hits"], "One-choice upper bound"
            )
    check(
        rows["oracle"]["hits"] <= rows["all"]["hits"] and rows["all"]["offers"] >= nonempty,
        "All proposal bounds",
    )


def audit(s):
    t = s["totals"]
    counts(t)
    active = t["single"] + t["multiple"]
    check(
        t["unreadable"] <= t["empty"]
        and active + t["empty"] == t["clips"]
        and t["same"] == t["sameMultiple"] + t["single"] <= active
        and max(t["linked"], t["intact"]) <= t["eligible"] <= t["reaches"],
        "Input accounting",
    )
    check(s["budget"] == {"parts": active, "read": 11 * active}, "Picture budget")
    m = s["methods"]
    multi = s["multiple"]
    check_methods(m, t["eligible"], active)
    check_methods(multi, t["eligible"], t["multiple"])
    for method in m:
        check(all(multi[method][field] <= n for field, n in m[method].items()), "Multiple subset")
    for name in ("first", "strongest", "last", "all", "oracle"):
        check(
            m[name]["hits"] - multi[name]["hits"] == m["first"]["hits"] - multi["first"]["hits"],
            "Single should agree",
        )
    check(
        m["all"]["offers"] == multi["all"]["offers"] + t["single"]
        and multi["all"]["offers"] >= 2 * t["multiple"],
        "Multi-offer count",
    )
    g = s["gate"]
    check(set(g) == {"yes", "no", "unknown", "invalid"}, "Gate answers")
    for row in g.values():
        counts(row)
        check(row["hits"] <= row["offers"], "Gate overcount")
    for k in ("offers", "hits"):
        check(
            sum(row[k] for row in g.values()) == m["strongest"][k] and g["yes"][k] == m["gate"][k],
            "Gate total",
        )
    check(m["gate"]["offers"] == m["matched"]["offers"], "Mismatched budgets")
    check(
        s["recommend"]
        is (
            10 * m["gate"]["hits"] >= 9 * m["strongest"]["hits"]
            and m["gate"]["hits"] > m["matched"]["hits"]
        ),
        "Decision",
    )
    paired = s["comparisons"]
    compare(paired["strongestFirst"], t["eligible"], m["strongest"]["hits"], m["first"]["hits"])
    compare(paired["gateMatched"], t["eligible"], m["gate"]["hits"], m["matched"]["hits"])
    invalid = g["invalid"]["offers"]
    methods = ("context", "still")
    truth = {}
    for arm in methods:
        matrix = s["terminal"][arm]
        check(set(matrix) == set(LABELS), "Reference categories")
        skipped = s["omitted"][arm]
        check(sum(skipped.values()) == s["excluded"], "Uncertain times")
        for row in (*matrix.values(), skipped):
            counts(row)
            check(set(row) == set(WORDS), "Answer categories")
            invalid += row["invalid"]
        truth[arm] = {k: sum(row.values()) for k, row in matrix.items()}
    check(
        truth["context"] == truth["still"] and sum(truth["context"].values()) + s["excluded"] == active,
        "Terminal population",
    )
    for key, categories in (("all", LABELS), ("inspecting", ("product", "shelf"))):
        n = sum(truth["context"][k] for k in categories)
        hits = [sum(s["terminal"][arm][k][k] for k in categories) for arm in methods]
        compare(paired[key], n, *hits)
    return {
        "clips": t["clips"],
        "reviews": active,
        "invalid": invalid,
        "kept": g["yes"]["offers"],
        "automatic": s["recommend"],
    }


def verify(root=ROOT):
    raw = (root / "docs/triage.json").read_bytes().replace(b"\r\n", b"\n")
    check(sha256(raw).hexdigest() == STUDY, "Changed study")
    s = json.loads(raw)
    check(
        sha256((root / "docs/triage-protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        == s["protocol"]
        == PLAN,
        "Changed triage plan",
    )
    check(s["model"] == "gpt-6.3-astra" and s["draws"] == 20000 and s["seed"] == 27122692, "Wrong study")
    check(
        [s["totals"][k] for k in ("people", "frames", "clips")] == [18, 78948, 166], "Different sessions"
    )
    result = audit(s)
    counts(s["issues"])
    check(result["invalid"] == sum(s["issues"].values()), "Missing failures")
    return result


if __name__ == "__main__":
    print(json.dumps(verify()))
