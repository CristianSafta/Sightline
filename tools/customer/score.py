"""Reconstruct the blinded model packets. Score shared observations exactly once."""

from __future__ import annotations

import argparse
import json
import re

from PIL import Image

from tools.customer.trial import (
    LOCK,
    MOMENTS,
    ROOT,
    SLOTS,
    TAILS,
    WORK,
    canonical,
    check,
    dump,
    load,
    picture_index,
    plan,
    prompts,
    schedule,
    sha,
)

MODEL = "gpt-6.3-astra"
AUDIT = {"single", "model", "prompt", "final", "paths", "tools"}
FORMS = {1: r"[ABXU]", 4: r"[ABNU][RHSU]", 5: r"[ABXU][ABNU][RHSU]"}
# A review can be independently re-scored using the first answers. The source
# log audit was private. Ship no context handles or local paths.
RECORDS = "d16c5f7253658536afdd1a05ac7bed771397c1f4cf5c7b1a3d58044c7ef40408"


def interpret(n, reply, audited=True):
    size = {1: 1, 4: 2, 5: 3}[n]
    if audited and isinstance(reply, str) and re.fullmatch(FORMS[n], reply.strip()):
        return reply.strip()
    return "U" * size


def given(tail):
    if tail == "idle":
        return "NS"
    return tail[-1] + ("R" if tail.startswith("reach") else "S")


def compare(rows, name):
    def exact(start, end, selected):
        return sum(r[name][start:end] == r["reference"][start:end] for r in selected)

    pulls = [r for r in rows if r["reference"][2] == "R"]
    aligned = [r for r in pulls if r["reference"][0] == r["reference"][1]]
    crossed = [r for r in pulls if r["reference"][0] != r["reference"][1]]
    controls = [r for r in rows if r["reference"][2] == "S"]
    return dict(
        alignedLinks=exact(0, 2, aligned),
        crossedLinks=exact(0, 2, crossed),
        aligned=exact(0, 3, aligned),
        crossed=exact(0, 3, crossed),
        links=exact(0, 2, pulls),
        pulls=exact(0, 3, pulls),
        look=exact(0, 1, rows),
        reach=exact(1, 2, rows),
        item=exact(2, 3, rows),
        linksAll=exact(0, 2, rows),
        all=exact(0, 3, rows),
        unresolved=sum("U" in r[name] for r in rows),
        falsePulls=sum(r[name][2] in "RH" for r in controls),
        falseReturns=sum(r[name][2] == "R" for r in controls),
    )


def score(answers):
    rows = []
    for opening in SLOTS:
        for t in TAILS:
            episode = opening + "-" + t
            rows.append(
                dict(
                    id=episode,
                    start=opening,
                    ending=t,
                    reference=opening + given(t),
                    split=answers[opening] + answers[t],
                    joint=answers[episode],
                )
            )
    pulls = [t for t in TAILS if given(t)[1] == "R"]
    controls = [t for t in TAILS if t not in pulls]
    summary = dict(
        split=compare(rows, "split"),
        joint=compare(rows, "joint"),
        different=sum(r["split"] != r["joint"] for r in rows),
        lookDifferent=sum(r["split"][0] != r["joint"][0] for r in rows),
        variedOpenings=sum(
            len({r["joint"][0] for r in rows if r["start"] == opening}) > 1 for opening in SLOTS
        ),
        unique=dict(
            look=sum(answers[opening] == opening for opening in SLOTS),
            action=sum(answers[t] == given(t) for t in TAILS),
            hand=sum(answers[t][0] == given(t)[0] for t in TAILS),
            returns=sum(answers[t][1] == "R" for t in pulls),
            noPull=sum(answers[t][1] == "S" for t in controls),
            falsePulls=sum(answers[t][1] in "RH" for t in controls),
            falseReturns=sum(answers[t][1] == "R" for t in controls),
        ),
    )
    return rows, summary


def layout(views, root=ROOT, verify_png=True):
    paths = picture_index()
    check(set(views) == set(paths), "Missing viewpoint")
    for p, label in paths.items():
        row = views[p]
        check(row["file"] == label + ".webp", "Unregistered image name")
        path = root / "demo/customer" / row["file"]
        check(sha(path.read_bytes()) == row["sha256"], "WebP file changed")
        with Image.open(path) as web:
            check(web.mode == "RGB" and web.size == (1280, 720), "Image dimensions")
            pixels = web.tobytes()
        check(sha(pixels) == row["rgb"], "RGB mismatch")
        if verify_png:
            check(sha(canonical(pixels, "PNG")) == row["png"], "Presentation PNG changed")
    inputs = {p: [views[path]["png"] for path in paths] for p, paths in plan().items()}
    return schedule(inputs, prompts(root))


def audit_receipts(work, views):
    receipts, logs = load(work / "receipts-23.json"), load(work / "full-log-checks.json")
    order, codes = layout(views)
    check(order == load(work / "order.json"), "Wrong presentation order")
    check(
        len(receipts) == len(logs) == len({p["threadId"] for p in receipts.values()}) == 23,
        "Repeated context",
    )
    presentations = []
    lookup = {code: k for k, code in codes.items()}
    for i, (code, n) in enumerate(order, 1):
        p = receipts[str(i)]
        case = lookup[code]
        folder = work / "images" / code
        check(p["key"] == code and set(logs[code]) == AUDIT, "Incomplete audit")
        check((folder / "read.txt").read_bytes() == prompts()[n].encode("ascii"), "Prompt changed")
        for j, path in enumerate(plan()[case], 1):
            check(sha((folder / f"{j}.png").read_bytes()) == views[path]["png"], "Picture changed")
        audited = (
            p["model"] == MODEL
            and p["ok"] is True
            and all(v is True for v in logs[code].values())
            and p["paths"] == [f"{code}/{k + 1}.png" for k in range(n)]
            and len(p["final"]) == 1
        )
        names = {f"{code}/{k}.png": k for k in range(1, n + 1)}
        presentations.append(
            dict(
                id=case,
                code=code,
                n=n,
                audited=audited,
                viewed=[names.get(path, 0) for path in p["paths"]],
                raw=p["final"][0] if p["final"] else "",
            )
        )
    return presentations


def reconstruct(data, root=ROOT, verify_png=True):
    views = data["views"]
    order, codes = layout(views, root, verify_png)
    records = data["readings"]
    check(
        len(records) == len(order) and data["protocol"] == LOCK and data["model"] == MODEL,
        "Trial structure",
    )
    answers = {}
    for record, (code, n) in zip(records, order, strict=True):
        k = record["id"]
        check(codes[k] == code == record["code"] and record["n"] == n, "Pairing changed")
        check(not record["audited"] or record["viewed"] == list(range(1, n + 1)), "View order")
        answers[k] = interpret(n, record["raw"], record["audited"] is True)
    episodes, summary = score(answers)
    return dict(
        protocol=LOCK,
        model=MODEL,
        frames=MOMENTS,
        openings=data["openings"],
        views=views,
        readings=records,
        answers=answers,
        episodes=episodes,
        summary=summary,
        inputs=plan(),
        prompts=prompts(root),
    )


def verify(root=ROOT, verify_png=True):
    path = root / "docs/customer.json"
    data = load(path)
    check(sha(path.read_bytes().replace(b"\r\n", b"\n")) == RECORDS, "Customer study lock")
    check(
        json.loads(json.dumps(reconstruct(data, root, verify_png))) == data,
        "Inconsistent customer report",
    )
    return data["summary"]


def publish():
    data = load(WORK / "views.json")
    data.update(protocol=LOCK, model=MODEL, readings=audit_receipts(WORK, data["views"]))
    result = reconstruct(data)
    target = ROOT / "docs/customer.json"
    dump(target, result)
    print(
        sha(target.read_bytes()),
        "unverified:",
        [p["code"] for p in data["readings"] if not p["audited"]],
    )
    return result["summary"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    print(json.dumps(publish() if parser.parse_args().publish else verify(), indent=2))
