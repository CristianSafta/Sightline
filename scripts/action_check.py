"""Recheck public counts, hand-phase pooling, timing sensitivity, costs and uncertainty."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.action_metrics import audit_summary, summarize

ROOT = Path(__file__).resolve().parents[1]
PILOT = "567b561d5376120fd9f68dd8fcafbf6765e5fc7ffaa8fe028d13d8dc3144a31a"
TEST = "89a96e8c95ed3eac23caba9528497df66466aec2c7d59d0dc4fb027780f71d26"


def require(test, message):
    if not test:
        raise ValueError(message)


def verify(root=ROOT):
    def digest(data):
        return hashlib.sha256(data).hexdigest()

    def read(name):
        return (root / "docs" / name).read_bytes().replace(b"\r\n", b"\n")

    def results(name, expected, design):
        raw = read(name)
        require(digest(raw) == expected, "Changed action study " + name)
        data = json.loads(raw)
        source = read(design)
        require(digest(source) == data["protocol"], "Changed study design")
        lines = [s[2:] for s in source.decode().splitlines() if s.startswith("> ")]
        return data, lines

    pilot, (one, five, rule) = results("action-pilot.json", PILOT, "action-protocol.md")
    test, (two,) = results("action-test.json", TEST, "action-test-protocol.md")
    require(
        test["model"] == pilot["model"] == "gpt-6.3-astra"
        and pilot["presentations"] == 84
        and test["presentations"] == 261,
        "Unexpected reader count",
    )
    for key, text in (("still", one), ("ends", two), ("forward", five)):
        require(
            test["prompts"][key] == digest((text + "\n\n" + rule + "\n").encode()), "Prompt mismatch"
        )
    require(pilot["prompts"] == [test["prompts"][key] for key in ("still", "forward")], "Changed cues")
    for key in ("still", "forward"):
        table = summarize(pilot["results"][key])
        require(
            table["n"] == 36
            and all(table[k] == v for k, v in pilot["results"]["across"]["all"][key].items()),
            "Pilot mismatch",
        )
    data = test["results"]
    audit_summary(data)
    for scores in (test["motion"], test["reference"]["stable"], test["reference"]["same_chunk"]):
        for record in scores.values():
            require(record == summarize(record["matrix"]), "Inconsistent comparison")
    reference = test["reference"]
    require(
        reference["uncovered"] == reference["ties"] == 0
        and reference["length_warnings"] == sum(reference["warnings"].values())
        and reference["different_labels"] <= reference["different_chunks"]
        and reference["different_chunks"]
        <= reference["ambiguous"]
        <= reference["different_chunks"] + reference["length_warnings"],
        "Inconsistent timing or recording length diagnostics",
    )
    for section, paired_key in (("stable", "paired"), ("same_chunk", "paired_same_chunk")):
        scores = reference[section]
        n = reference["n"] if section == "stable" else data["n"] - reference["different_chunks"]
        for name, counts in reference[paired_key].items():
            require(
                sum(counts.values()) == n == scores[name]["n"] == scores["reference"]["n"]
                and counts["both"] + counts["gained"] == scores[name]["correct"]
                and counts["both"] + counts["lost"] == scores["reference"]["correct"],
                "Incorrect paired specialist comparison",
            )
    require(
        reference["n"] + reference["ambiguous"] == data["n"] and len(reference["phases"]) == 8,
        "Unaccounted reference cases",
    )
    require(
        all(s["n"] == reference["n"] for s in reference["stable"].values()),
        "Different reference coverage",
    )
    for key in ("ends", "forward"):
        score = test["motion"]["motion_" + key]
        paired = test["paired_motion"][key]
        require(
            score["n"] == data["arms"][key]["direction"]["n"] == sum(paired.values())
            and score["correct"] == paired["both"] + paired["lost"]
            and data["arms"][key]["direction"]["correct"] == paired["both"] + paired["gained"],
            "Motion record mismatch",
        )
    return {k: r["correct"] for k, r in data["arms"].items()}


if __name__ == "__main__":
    print(verify())
