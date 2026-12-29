"""Recount the public replay from the displayed hand dots and surface-change intervals."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "40d56ea84d75689a2da90200e4e44bbe1d303f3776c831a08a5d6ed0c3348530"
LOCK = "2efac6eb89ec61eaff9959ead6ba40b16ec2d4d2d75245e4e59c4b0aba7d0023"


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def recount(s, points, heading, gate):
    # Search the accepted observations as two lists of source and destination times.
    signed = {i: (p[0] - gate) * heading for i, p in enumerate(points, s) if p}
    leaves = [i for i, value in signed.items() if value <= -15]
    if not leaves:
        return {"status": "no departure", "bracket": None}
    arrivals = [i for i, value in signed.items() if i > leaves[0] and value >= 15]
    if not arrivals:
        return {"status": "no arrival", "bracket": None}
    before = max(i for i, value in signed.items() if i < arrivals[0] and value <= 0)
    after = min(i for i, value in signed.items() if i > before and value > 0)
    return {"status": "timed" if after - before <= 6 else "gap", "bracket": [before, after]}


def audit(report):
    study = report["transfer"]
    size = study["checks"]["frames"]
    check(size == 517 and len(report["overlay"]) == size, "Missing frames")
    check(study["gates"] == [292, 282, 302], "Gate positions")
    labels = []
    for a, b, code in study["runs"]:
        check(
            len(labels) == a and a < b and code in (-1, 0, 2, 3) and (not labels or labels[-1] != code),
            "Surface intervals",
        )
        labels.extend([code] * (b - a))
    check(
        len(labels) == size and size - labels.count(-1) == study["checks"]["usable"] == 501,
        "Valid samples",
    )
    marker = report["marker"]
    flags = marker["over12"] + marker["absent"]
    check(
        len(flags) == len(set(flags)) and all(0 <= i < size and labels[i] != -1 for i in flags),
        "Cursor warning",
    )
    check(marker["found"] + len(marker["absent"]) == 501, "Missing marker")
    check(all(len(x) == 2 for x in report["overlay"]), "Hand pass")
    img, vid = zip(*report["overlay"], strict=True)
    for name, points in [("image", img), ("video", vid)]:
        check(
            all(not p or len(p) == 2 and 175 <= p[0] <= 425 and 100 <= p[1] <= 300 for p in points),
            "Hand range",
        )
        check(
            study["hands"][name]
            == {
                "detected": sum(x is not None for x in points),
                "accepted": sum(bool(x) for x in points),
            },
            "Hand counts",
        )
    spans = [0, 144, 245, 333, 420]
    check(len(study["moves"]) == 4, "Move count")
    for index, move in enumerate(study["moves"]):
        s, e = spans[index : index + 2]
        src, dst = (3, 2) if index < 2 else (2, 3)
        check(
            [move[k] for k in ["start", "stop", "source", "dest"]] == [s, e, src, dst],
            "Changed transfer",
        )

        def changes(target, s=s, e=e):
            return [i for i in range(s, e - 2) if labels[i : i + 3] == [target] * 3]

        source = changes(src)
        target = [i for i in changes(dst) if source and i >= source[0] + 3]
        check(target and move["gaze"] == target[0], "Gaze time")
        for name, points in [("image", img), ("video", vid)]:
            gates = []
            for gate in study["gates"]:
                result = recount(s, points[s:e], 1 if dst == 2 else -1, gate)
                if result["status"] == "timed":
                    a, b = [i - target[0] for i in result["bracket"]]
                    result.update(difference=[a, b], sensitivity=[a - 3, b + 3])
                gates.append(result)
            check(gates == move["hands"][name], "Hand times")
    head = report["head"]
    check(
        head["checks"]["frames"] == 803 and head["measured"] <= head["checks"]["usable"], "Pose frames"
    )
    for row in head["turns"]:
        check(
            0 <= row["within25"] <= row["within50"] <= row["frames"] <= head["measured"]
            and 0 <= row["freshWithin50"] <= min(row["fresh"], row["within50"])
            and row["fresh"] <= row["frames"],
            "Pose threshold",
        )
    return {
        "moves": len(study["moves"]),
        "gaze": study["checks"]["usable"],
        "timed": {
            name: sum(m["hands"][name][0]["status"] == "timed" for m in study["moves"])
            for name in ("image", "video")
        },
    }


def verify(root=ROOT):
    payload = (root / "docs/workcell.json").read_bytes()
    check(sha256(payload).hexdigest() == DIGEST, "Workcell measurements changed")
    report = json.loads(payload)
    check(
        sha256((root / "docs/workcell-protocol.md").read_bytes()).hexdigest()
        == report["protocol"]
        == LOCK,
        "Workcell protocol changed",
    )
    clip = report["clip"]
    check(
        clip["fps"] == 30
        and clip["crop"] == [186, 140, 256, 168]
        and sha256((root / "demo/workcell/table.mp4").read_bytes()).hexdigest() == clip["sha256"],
        "Workcell film changed",
    )
    return audit(report)


if __name__ == "__main__":
    print(json.dumps(verify()))
