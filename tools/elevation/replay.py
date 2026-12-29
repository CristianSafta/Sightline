"""Verify rebuilt pictures and local predictions without any private Astra logs."""

import argparse
from pathlib import Path

from scripts.elevation_check import check_pairs, read
from tools.customer.trial import check, load, sha
from tools.elevation.design import AUDITS, MODES, TASK_COUNT, sequence
from tools.elevation.packets import WORK
from tools.elevation.readings import inputs, public_rows


def recorded(rows):
    """Use only the published Astra answers. Hold back every other method."""
    out = {}
    for row in rows:
        key = row["group"] + "-" + row["pose"]
        check(key not in out, "Repeated pair")
        out[key] = {k: row["methods"][k] for k in MODES}
        if "audit" in row:
            out[key].update({k: row["audit"][k] for k in AUDITS})
    check(sum(map(len, out.values())) == TASK_COUNT, "Missing answer")
    return out


def verify_frames(work, records, order):
    check(sequence(records) == order, "Different presentation order")
    for code in order:
        folder = work / "images" / code
        for file, key in (("1.png", "png"), ("read.txt", "text")):
            check(sha((folder / file).read_bytes()) == records[code][key], "Changed " + file)


def verify(work=WORK):
    rows = read("elevation")["rows"]
    check_pairs(rows)
    geometry = inputs(work)
    verify_frames(work, load(work / "records.json"), load(work / "order.json"))
    local = load(work / "local.json")
    rebuilt = public_rows(geometry, recorded(rows), local)
    check(rebuilt == rows, "Geometry or CPU results differ from the published ledger")
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=WORK)
    count = verify(parser.parse_args().work)
    print(
        f"Verified all {TASK_COUNT} presentations and local results for {count} pairs and 50 controls."
    )
    print("Used published Astra answers. No new inferences or private session checks.")
