"""Validate anonymous continuous results against counts, paired decisions and the frozen design."""

from __future__ import annotations

import hashlib
import json
from itertools import pairwise
from pathlib import Path

from scripts.action_metrics import CLASSES, OUTPUTS, fraction
from scripts.stream_metrics import COMPARISONS, METHODS, SAMPLES, SEED, THRESHOLD, decision

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "ef105306e33011a387ff654d221f3a590cb83795a5a760a6e2e02101981d4c69"


def require(test, message):
    if not test:
        raise ValueError(message)


def score(row, total, alerts):
    a, b, c = [row[k] for k in ("tp", "fp", "fn")]
    require(
        min(a, b, c) >= 0
        and a + c == total
        and a + b == alerts
        and row["precision"] == fraction(a, alerts)
        and row["recall"] == fraction(a, total)
        and row["f1"] == fraction(2 * a, total + alerts),
        "Inconsistent rates",
    )


def check(data):
    s = data["methods"]
    n, t, p = data["minutes"], data["total"], data["proposals"]
    require(
        n == 12 and p == 137 and 0 <= data["short"] <= t and 0 <= data["truncated"] <= t, "Wrong cohort"
    )
    require(
        set(s) == {*METHODS, "uncapped"} and set(data["whole_event"]) == set(METHODS),
        "Missing comparison",
    )
    gate, strict = s["gate"], s["strict"]
    require(gate["alerts"] == p and s["uncapped"]["alerts"] == p + data["over_cap"], "Lost trigger")
    require(data["outputs"] == list(OUTPUTS), "Unknown response order")
    cells = data["replies"]
    require(
        len(cells) == len(OUTPUTS)
        and all(len(r) == len(OUTPUTS) and all(type(v) is int and v >= 0 for v in r) for r in cells)
        and sum(map(sum, cells)) == p,
        "Malformed reply table",
    )
    i = OUTPUTS.index("reach")
    for k, choices in [("two", sum(cells[i])), ("five", sum(r[i] for r in cells))]:
        both, either = s["confirm_" + k], s["rescue_" + k]
        require(
            s[k]["alerts"] == choices
            and both["alerts"] <= min(strict["alerts"], choices)
            and either["alerts"] == strict["alerts"] + choices - both["alerts"],
            "Contradictory routing",
        )
        require(
            s[k]["calls"] == both["calls"] + either["calls"] == p and both["calls"] == strict["alerts"],
            "Wrong call count",
        )
    for k, row in s.items():
        count = row["alerts"]
        score(row, t, count)
        bound = s["uncapped"] if k == "uncapped" else gate
        error = row["errors"]
        require(
            row["tp"] <= bound["tp"]
            and row["fp"] <= bound["fp"]
            and row["fp_per_minute"] == fraction(row["fp"], n)
            and 0 <= row["short_tp"] <= min(data["short"], row["tp"])
            and (row["tp"] == 0 or 0 <= row["median_delay_s"] <= row["p90_delay_s"] < 1)
            and (k not in {"gate", "strict", "uncapped"} or row["calls"] == 0)
            and row["images"] == row["calls"] * (2 if k.endswith("two") else 5),
            "Wrong review workload or time",
        )
        require(
            all(0 <= v <= row["fp"] for v in error.values())
            and error["reach"] == error["late"] + error["duplicate"]
            and sum(error[c] for c in CLASSES) >= row["fp"] + error["multiple"],
            "Invalid error breakdown",
        )
        if k != "uncapped":
            whole = data["whole_event"][k]
            score(whole, t, count)
            require(whole["tp"] >= row["tp"], "Extending the clock lost a match")
    curve = data["frontier"]
    require(
        len(curve) == 97
        and all(
            row[k] == curve[idx][k]
            for row, idx in [(gate, 0), (strict, THRESHOLD)]
            for k in ("tp", "fp")
        )
        and all(0 <= b[k] <= a[k] for a, b in pairwise(curve) for k in ("tp", "fp")),
        "Wrong threshold sweep",
    )
    grid = data["grid"]
    hits = grid["hits"]
    require(
        len(hits) == 90
        and 0 <= grid["minimum"] == min(hits) <= max(hits) == grid["maximum"] <= t
        and grid["mean"] == round(sum(hits) / 90, 6),
        "Clock grid mismatch",
    )
    pairs = data["contrasts"]
    require(
        data["resamples"] == SAMPLES
        and data["seed"] == SEED
        and set(pairs) == {a + "_to_" + b for a, b in COMPARISONS},
        "Wrong interval design",
    )
    for item in pairs.values():
        for key in ("recall_pp", "false_reduction_pct"):
            ci = item[key]
            require(
                0 <= ci["undefined"] <= SAMPLES
                and (ci["undefined"] == SAMPLES or ci["low"] <= ci["high"] <= 100),
                "Malformed interval",
            )
    require(data["outcome"] == decision(s, pairs), "Decision inconsistent with the protocol")


def verify(root=ROOT):
    def digest(raw):
        return hashlib.sha256(raw).hexdigest()

    def read(name):
        return (root / name).read_bytes().replace(b"\r\n", b"\n")

    raw = read("docs/stream.json")
    data = json.loads(raw)
    protocol = read("docs/stream-protocol.md")
    require(
        digest(raw) == DIGEST
        and data["schema"] == "sightline-stream/1"
        and data["model"] == "gpt-6.3-astra"
        and data["origin"] == "Codex"
        and data["protocol"] == digest(protocol)
        and data["detector"] == digest(read("tools/merl/stream_trigger.py")),
        "Changed stream study",
    )
    leads = [s[2:] for s in protocol.decode().splitlines() if s.startswith("> ")]
    rule = [s[2:] for s in read("docs/action-protocol.md").decode().splitlines() if s.startswith("> ")][
        -1
    ]
    r = data["results"]
    for n, lead in zip(("2", "5"), leads, strict=True):
        f = data["presentations"][n]
        require(
            f["readings"] == r["proposals"]
            and f["prompt"] == digest((lead + "\n\n" + rule + "\n").encode("ascii"))
            and 0 <= f["failed"] + f["invalid"] <= f["readings"],
            "Invalid prompt or sample",
        )
    check(r)
    return dict(
        minutes=r["minutes"],
        proposals=r["proposals"],
        reaches=r["total"],
        decision=r["outcome"],
        readings=2 * r["proposals"],
        thresholds=len(r["frontier"]),
    )


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
