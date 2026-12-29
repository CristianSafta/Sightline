"""Check sealed choices, inputs and first replies before opening the clock labels."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict

from tools.customer.score import MODEL
from tools.glance.score import AUDIT
from tools.merl.prepare import DOCS, digest, require, save
from tools.triage.prepare import LOCK, SEALED, WORK, collect, packets, sequence
from tools.triage.score import GATE, WORDS, actions, quality

PREDICTIONS = "959e4d48d017e1aabff80d6f09106b21d99239ab44e1020bc8edaa423b4d489e"
PACKETS = "d006a1c783221bf4a4041bacbe0033752a91cf016ade1edf837d4ab523c0d735"
ORDER = "2e9ec6510bafac0370ee335fce9edbc7f2c2ade2c5b52e1ed0753ae72012154a"
ANSWERS = "139dbf05ee129331af57008e00eb23751b4cbb3561107e7831b12590d63a2276"
OUTPUT = DOCS / "triage.json"


def resolve(records, replies):
    answers = defaultdict(dict)
    issues = Counter(format=0, presentation=0)
    require(
        len({r["session"] for r in replies}) == len(replies) == len(records), "Missing or reused reader"
    )
    for (code, part, arm), row in zip(records, replies, strict=True):
        require(row["id"] == code and set(row["audit"]) == AUDIT, "Wrong packet")
        require(isinstance(row["reply"], str) and arm not in answers[part], "Invalid transcript")
        text = row["reply"].strip()
        valid = GATE[:-1] if arm == "gate" else WORDS[:-1]
        if row["model"] != MODEL or not all(v is True for v in row["audit"].values()):
            text = "invalid"
            issues["presentation"] += 1
        elif text not in valid:
            text = "invalid"
            issues["format"] += 1
        answers[part][arm] = text
    return answers, issues


def material():
    choices = collect()
    require(
        digest(choices) == PREDICTIONS and json.loads(SEALED.read_bytes()) == choices, "Wrong selection"
    )
    plan, order = packets(choices)
    require((digest(plan), digest(order)) == (PACKETS, ORDER), "Assignment material changed")
    return choices


def score(choices):
    receipts = json.loads((WORK / "receipts.json").read_bytes())
    require(digest(receipts) == ANSWERS, "Changed readings")
    answers, issues = resolve(sequence(choices), receipts)
    metrics = quality(choices["trials"], actions(), answers)
    return dict(
        schema="sightline-triage/1",
        protocol=LOCK,
        sealed=PREDICTIONS,
        material=PACKETS,
        order=ORDER,
        model=MODEL,
        browser=choices["version"],
        issues=issues,
        **metrics,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--source-only", action="store_true")
    mode.add_argument("--publish", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = material()
    if not args.source_only:
        counts = score(data)
        if args.publish:
            save(OUTPUT, counts)
        require(json.loads(OUTPUT.read_bytes()) == counts, "Different study")
        print("Report digest", digest(counts))


if __name__ == "__main__":
    main()
