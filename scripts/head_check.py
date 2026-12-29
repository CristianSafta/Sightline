"""Reconcile the public ET3Space aggregates without private readings or numerical packages."""

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "b475f0a6e322af9de9c7f45ab6232cd73f858a57b0c6f9cff94fcf0255445fa8"
PROTOCOL = "773f3a98059c4543d1fbe15e8336f7e3a99d620a023008f3889fe5f90c404b92"
REVISION = "f789cad755533aeaab236350e94fa9bcd5308b27"
METHODS = ("head", "world")
COUNTS = ("within5", "within10")
MOTION = ("under10", "at_least10")


def require(test, message):
    if not test:
        raise ValueError(message)


def number(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def count(x):
    return type(x) is int and x >= 0


def coverage(row, n):
    require(
        set(row) == {"frames", "duplicate", "time", "pose", "stale", "eyes", "direction", "used"}
        and all(count(v) for v in row.values())
        and row["frames"] == n
        and sum(v for k, v in row.items() if k != "frames") == n,
        "Sample accounting",
    )


def metric(row, n):
    require(
        set(row) == {"median", "p90", *COUNTS}
        and all(count(row[k]) for k in COUNTS)
        and row["within5"] <= row["within10"] <= n,
        "Angular counts",
    )
    if not n:
        require(row["median"] is row["p90"] is None, "Empty group")
        return
    require(
        number(row["median"]) and number(row["p90"]) and row["median"] <= row["p90"] <= 180,
        "Angular range",
    )
    for k, threshold in zip(COUNTS, (5, 10), strict=True):
        for key, frac in [("median", 0.5), ("p90", 0.9)]:
            rank = (n - 1) * frac
            if row[k] > math.ceil(rank):
                require(row[key] <= threshold, "Too many hits for quantile")
            elif row[k] <= math.floor(rank):
                require(row[key] >= threshold, "Too few hits for quantile")


def check(data):
    require(
        data["schema"] == "sightline-head-control/1"
        and data["protocol"] == PROTOCOL
        and data["revision"] == REVISION,
        "Different study",
    )
    for item in data["rms_mm"].values():
        require(
            set(item) == {"sensor", "world", "reversed"} and all(number(x) for x in item.values()),
            "Invalid residuals",
        )
    base = data["rms_mm"]["eye_baseline"]
    require(
        base["sensor"] <= 3 and 2 * base["sensor"] < min(base["reversed"], base["world"]),
        "Failed inter-eye check",
    )
    for name, frames in [("steady", 803), ("changing", 1011)]:
        ep = data[name]
        require(
            ep["available"] is True and ep["frames"] == frames and number(ep["max_gap_ms"]),
            "Missing episode",
        )
        coverage(ep["calibration"], 30)
        coverage(ep["test"], frames - 30)
        require(ep["calibration"]["used"] >= 10, "Insufficient calibration")
        n = ep["test"]["used"]
        for k in METHODS:
            metric(ep[k], n)
        seconds = ep["seconds"]
        require(
            len(seconds) == (frames - 1) // 30 and sum(s["n"] for s in seconds) == n, "Partial clock"
        )
        for i, s in enumerate(seconds, 1):
            require(
                s["second"] == i and count(s["n"]) and s["n"] <= s["frames"] == min(frames - 30 * i, 30),
                "Invalid time bin",
            )
            for k in METHODS:
                require(number(s[k]) and s[k] <= 180 if s["n"] else s[k] is None, "Invalid bin median")

    ep = data["steady"]
    n = ep["test"]["used"]
    for group in (*MOTION, "centre"):
        m = ep[group]["n"]
        require(count(m) and m <= n, "Invalid subgroup size")
        for k in METHODS:
            metric(ep[group][k], m)
            for c in COUNTS:
                require(0 <= ep[k][c] - ep[group][k][c] <= n - m, "Inconsistent complement")
    require(
        sum(ep[g]["n"] for g in MOTION) == n
        and all(sum(ep[g][k][c] for g in MOTION) == ep[k][c] for k in METHODS for c in COUNTS),
        "Rotation groups do not recompose",
    )


def verify(root=ROOT):
    def read(name, expected):
        raw = (root / "docs" / name).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(raw).hexdigest() == expected, "Changed " + name)
        return raw

    read("head-control-protocol.md", PROTOCOL)
    data = json.loads(read("head-control.json", DIGEST))
    check(data)
    return {
        k: dict(
            used=data[k]["test"]["used"],
            frames=data[k]["test"]["frames"],
            median_degrees=data[k]["head"]["median"],
        )
        for k in ("steady", "changing")
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
