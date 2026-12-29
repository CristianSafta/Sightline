"""Replay predeclared choices about when to seek an independent second reading."""

import argparse
import json
from hashlib import sha256

import numpy as np

from scripts.elevation_check import ROOT, check_pairs, read, require, result
from tools.elevation.report import SEED, N, resamples

PROTOCOL = "99e6033a686082f0abb9d666a364f974ebdf9852b9d0e59e6740903d8c3ca8f6"
RULES = ("intel", "intel2", "astra", "fill", "small", "agree", "strong")
PATH = "docs/elevation-routing.json"
CHANGE = ("right", "wrong", "unclear")
SAME = ("direction", "unclear")


def choose(rule, *, base, strong, reader):
    """Return the selected direction and whether the rule asks Astra for a reading."""
    require(base in ("A", "B", "U") and strong in (base, "U") and reader in ("A", "B", "U"), "bad input")
    match rule:
        case "intel":
            return base, False
        case "intel2":
            return strong, False
        case "astra":
            return reader, True
        case "fill":
            return (reader, True) if strong == "U" else (strong, False)
        case "small":
            if strong != "U":
                return strong, False
            return (base if reader == base else "U"), base != "U"
        case "agree" | "strong":
            local = base if rule == "agree" else strong
            return (local if reader == local else "U"), local != "U"
        case _:
            raise ValueError("Unknown route")


def score(rows, rule, *, controls=False):
    totals = dict.fromkeys(SAME if controls else CHANGE, 0)
    gains = losses = requests = 0
    for r in rows:
        answers = r["audit"]["localSame"] if controls else r["methods"]
        reader = r["audit"]["same"] if controls else r["methods"]["visible"]
        call, ask = choose(rule, base=answers["gaze"], strong=answers["gaze2"], reader=reader)
        requests += ask
        if controls:
            totals["direction" if call != "U" else "unclear"] += 1
        else:
            totals[result(call, r["answer"])] += 1
            originally = answers["gaze2"] == r["answer"]
            gains += int(not originally and call == r["answer"])
            losses += int(originally and call != r["answer"])
    totals.update(requests=requests, pairs=len(rows), people=len({r["group"] for r in rows}))
    if not controls:
        totals.update(gained=gains, lost=losses)
    return totals


def differences(weights, a, b, denominator):
    delta = np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)
    values = (weights @ delta) / denominator
    lo, hi = np.quantile(values, [0.025, 0.975], method="linear")
    return dict(count=int(delta.sum()), lower=round(float(lo), 8), upper=round(float(hi), 8))


def measure(rows, root=ROOT):
    check_pairs(rows, root)
    source = (root / "docs/elevation-routing-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha256(source).hexdigest() == PROTOCOL, "routing procedure")
    small = [r for r in rows if r["methods"]["gaze2"] == "U" and r["methods"]["gaze"] != "U"]
    missing = [r for r in rows if r["flags"]["fallback"]]
    require(len(small) == 63 and len(missing) == 5, "local withheld groups")
    groups = {
        "all": rows,
        "small": small,
        "failed": missing,
        "opposes": [r for r in rows if r["methods"]["head"] != r["answer"]],
    }
    controls = [r for r in rows if "audit" in r]
    weights = resamples()
    ids = sorted({r["group"] for r in rows})
    by_person = {}
    for k in RULES:
        values = []
        for person in ids:
            changed = score([r for r in rows if r["group"] == person], k)
            same = score([r for r in controls if r["group"] == person], k, controls=True)
            values.append([changed["right"], changed["wrong"], same["direction"]])
        by_person[k] = np.asarray(values).T
    rules = {}
    for k in RULES:
        values = {group: score(selected, k) for group, selected in groups.items()}
        values["same"] = score(controls, k, controls=True)
        values["difference"] = {
            name: differences(weights, by_person[k][i], by_person["intel2"][i], n)
            for i, (name, n) in enumerate([("right", 150), ("wrong", 150), ("direction", 50)])
        }
        rules[k] = values
    return dict(
        schema="sightline-elevation-routing/1",
        source="Sightline analysis of Gaze4HRI, Sezer et al., CC BY 4.0, https://gazeforhri.github.io/",
        protocol=PROTOCOL,
        seed=SEED,
        draws=N,
        differences="Rule minus Intel 2 degrees. Count difference and paired 95% participant percentile bounds as proportions of all 150 changed or 50 control pairs.",
        rules=rules,
    )


def verify(root=ROOT):
    data = measure(read("elevation", root)["rows"], root)
    require(data == json.loads((root / PATH).read_bytes()), "routing comparison")
    return data["rules"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    path = ROOT / PATH
    if args.publish and not path.exists():
        result = measure(read("elevation")["rows"])
        with path.open("xb") as out:
            out.write((json.dumps(result, indent=2) + "\n").encode())
    rules = verify()
    print("Rule            right  wrong  unclear   calls  control-directions   calls")
    for k, v in rules.items():
        r, s = v["all"], v["same"]
        print(
            f"{k:<14} {r['right']:6} {r['wrong']:6} {r['unclear']:8} {r['requests']:7} {s['direction']:19} {s['requests']:7}"
        )


if __name__ == "__main__":
    main()
