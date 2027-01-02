"""Repeat only previously purchased ShopBench readings affected by the corrected motion.

No network or spend by default. A fresh receipt and a fixed ceiling cover all
calls including the pilot, both video policies and the three-pass stills runs.
"""

import argparse
import json
import time
from collections import Counter
from decimal import Decimal

import httpx

from scripts import shopbench_phase2 as base
from scripts.shopbench_run import _bind, _identity, _read_video, _sha, select_cases

DATA = base.DATA.parent / "shopbench-reach"
ROOT = base.OUT.parent / "reach"
OUT = ROOT / "astra"
LIMIT = Decimal("25")
SOURCE = "3586f9a9a5f6a52570af07c546655d20d3fd0c754458e5d4f99b142742457c10"
FIRST = "d6c901f84def"
REPEATED = "806e994d067f"


def design():
    raw = (DATA / "manifest.json").read_bytes()
    if _sha(raw) != SOURCE:
        raise ValueError("Expected reviewed correction.")
    dev = {c["id"]: c for c in select_cases(json.loads(raw)["cases"])}
    if len(dev) != 42:
        raise ValueError("Bad correction cohort")
    original = base.cases()
    previous = base.ledger(original)
    plan = json.loads((base.OUT / "_plan.json").read_bytes())
    if base.protocols() != plan["requests"] or base.total(previous) != Decimal("38.054744"):
        raise ValueError("Original protocol or study changed")
    # Order the original matched cases by mode, then opaque ID, except for
    # an announced early check of the disputed clip and a repeated attempt.
    jobs = [(m, i) for m in base.VERSIONS for i in sorted(dev) if (m, i) in previous]
    if Counter(m for m, _ in jobs) != {base.ADAPT: 22, base.DENSE: 12, base.STILLS: 17}:
        raise ValueError("Study overlap changed")
    pilot = [(base.ADAPT, FIRST), (base.ADAPT, REPEATED)]
    jobs = pilot + [job for job in jobs if job not in pilot]
    for i, c in dev.items():
        if c["sha256"] == original[i]["sha256"] or c["duration_ms"] != original[i]["duration_ms"]:
            raise ValueError("Expected a new movie with the same clock")
        _read_video(DATA, c)
        receipt = json.loads((ROOT / "local/page/_status" / (i + ".json")).read_bytes())
        if receipt["state"] != "complete" or receipt["sha256"] != c["sha256"]:
            raise ValueError("Missing corrected PaGE receipt")
    pipelines = {m: _identity(m, raw) for m in base.VERSIONS}
    for m, p in pipelines.items():
        if p != dict(plan["pipelines"][m], manifest_sha256=SOURCE):
            raise ValueError("Pipeline changed")
    return (
        dev,
        jobs,
        dict(
            requests=base.protocols(),
            pipelines=pipelines,
            revision=plan["revision"],
            schedule=[list(j) for j in jobs],
            limit=str(LIMIT),
            source=SOURCE,
        ),
    )


def next_job(jobs, rows):
    if not set(rows).issubset(jobs) or any(row["state"] != "complete" for row in rows.values()):
        raise ValueError("Review unexpected or incomplete receipt")
    spent = base.total(rows)
    if spent > LIMIT:
        raise ValueError("Exceeded approved budget")
    for mode, cid in jobs:
        if (mode, cid) in rows:
            continue
        if spent + base.RESERVE[mode] + base.BUFFER <= LIMIT:
            return mode, cid
    return None


def run(limit):
    dev, jobs, plan = design()
    rows = base.ledger(dev, OUT)
    print(
        "Verified",
        len(dev),
        "corrected visits.",
        len(rows),
        "of",
        len(jobs),
        "readings. USD",
        base.total(rows),
        flush=True,
    )
    if not limit or len(rows) >= limit:
        return
    with httpx.Client(
        base_url="http://127.0.0.1:8766",
        timeout=45,
        trust_env=False,
        follow_redirects=False,
        headers={"X-Sightline": "1"},
    ) as client:
        if base.call(client, "GET", "health").get("application") != "sightline":
            raise ValueError("Expected Sightline")
        conn = base.call(client, "GET", "openai/connection")
        if conn["source"] == "none" or conn["revision"] != plan["revision"]:
            raise ValueError("Use the original connected session")
        for mode, meta in plan["pipelines"].items():
            _bind(OUT / mode, meta)
        stamp = OUT / "_plan.json"
        if not stamp.exists():
            with stamp.open("x") as f:
                json.dump(plan, f, indent=2)
        if json.loads(stamp.read_bytes()) != plan:
            raise ValueError("Run definition changed")
        lock = OUT / "_in_progress"
        with lock.open("x") as f:
            f.write(str(time.time()))
        try:
            while not (OUT / "_pause").exists():
                rows = base.ledger(dev, OUT)
                job = next_job(jobs, rows)
                if not job or len(rows) >= limit:
                    break
                mode, cid = job
                if base.call(client, "GET", "openai/connection") != conn:
                    raise ValueError("Connection changed")
                print(len(rows) + 1, mode, cid, flush=True)
                rows[job] = base.run_one(
                    client,
                    plan["revision"],
                    mode,
                    dev[cid],
                    OUT,
                    data=DATA,
                    local_receipts=ROOT / "local/page/_status",
                )
                r = rows[job]
                print(r["state"], "USD", r["cost_usd"], "cumulative", base.total(rows), flush=True)
                if r["state"] != "complete":
                    raise ValueError("Partial reading. Review before continuing.")
        finally:
            lock.unlink()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--approve-paid-through", type=int, choices=range(1, 52))
    run(cli.parse_args().approve_paid_through)
