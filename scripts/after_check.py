"""Check public MERL Shopping follow-up totals without the research-only footage."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = "995db84070eb6e7e8232e9e0d312f1f0602b4c42a589d6d9381f1365bc8b8559"
OUTCOMES = ("product", "shelf")
READERS = ("still", "context")
OMITTED = {"unknown", "invalid", "failed"}
REPLIES = {*OUTCOMES, "inside", "other", "reach", "withdraw", *OMITTED}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def subtotal(counter, permitted, total):
    require(set(counter) <= permitted, "Unexpected category")
    require(all(type(n) is int and n > 0 for n in counter.values()), "Invalid count")
    require(sum(counter.values()) == total, "Unbalanced total")


def per_session(group):
    n = group["n"]
    cross = group["full_pairs"]
    subtotal(cross, {"both", "neither", *READERS}, n)
    for method in (*READERS, *(["trained"] if "trained" in group else [])):
        arm = group[method]
        conf = arm["confusion"]
        require(set(conf) == set(OUTCOMES), "Inspection labels")
        for label in OUTCOMES:
            subtotal(conf[label], REPLIES, n)
        hits = [conf[k].get(k, 0) for k in OUTCOMES]
        skipped = sum(conf[k].get(v, 0) for k in OUTCOMES for v in OMITTED)
        require(
            arm["answered"] == 2 * n - skipped and sum(hits) == arm["correct"], "Unbalanced decisions"
        )
        require(max(0, sum(hits) - n) <= arm["complete"] <= min(hits), "Impossible paired score")
        if method in READERS:
            require(arm["complete"] == cross.get("both", 0) + cross.get(method, 0), "Pair disagreement")


def check(data):
    all_episodes = data["all"]
    require(data["n_people"] == 11 and data["n_pairs"] == all_episodes["n"] == 20, "Unexpected cohort")
    per_session(all_episodes)
    per_session(data["trained_comparison"])
    splits = ("first", "later")
    for name, recordings in zip(splits, (15, 13), strict=True):
        counts = data["counts"][name]
        candidates = sum(n for k, n in counts.items() if k not in ("withdrawals", "pairs", "no_pair"))
        require(candidates == counts["withdrawals"], "Missing withdrawal")
        require(
            counts["pairs"] == data[name]["n"] == recordings - counts["no_pair"], "Recording dropout"
        )
        require(min(counts[k] for k in OUTCOMES) >= counts["pairs"], "Ineligible case")
        per_session(data[name])
    require(
        Counter(all_episodes["full_pairs"])
        == Counter(data["first"]["full_pairs"]) + Counter(data["later"]["full_pairs"]),
        "Unbalanced recording split",
    )
    for method in READERS:
        for k in OUTCOMES:
            first, later = [Counter(data[name][method]["confusion"][k]) for name in splits]
            require(first + later == Counter(all_episodes[method]["confusion"][k]), "Group disagreement")
            require(
                Counter(data["trained_comparison"][method]["confusion"][k]) <= first + later,
                "Trained comparison outside selected sessions",
            )
    a, b = (all_episodes[m] for m in READERS)
    gain = b["complete"] - a["complete"]
    errors = b["confusion"]["shelf"].get("product", 0) - a["confusion"]["shelf"].get("product", 0)
    require(data["context_gate"] is (gain > 0 and errors <= 0), "Different decision rule")
    n = data["n_pairs"]
    for metric, value in (
        ("pairs", gain / n),
        ("individual", (b["correct"] - a["correct"]) / (2 * n)),
        ("false_product", errors / n),
    ):
        record = data["paired_differences"][metric]
        low, high = record["ci"]
        require(record["delta"] == value and -1 <= low <= high <= 1, "Inconsistent change")
    return data


def verify(root=ROOT):
    content = (root / "docs/after.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(content).hexdigest() == PIN, "Different aggregate file")
    data = json.loads(content)
    protocol = (root / "docs/after-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(protocol).hexdigest() == data["protocol"], "Protocol changed")
    return check(data)


if __name__ == "__main__":
    result = verify()
    print(result["n_pairs"], "pairs", result["all"]["full_pairs"])
