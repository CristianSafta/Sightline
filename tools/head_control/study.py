"""Check fixed-in-head and fixed-in-world directions against one recorded eye tracker."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "773f3a98059c4543d1fbe15e8336f7e3a99d620a023008f3889fe5f90c404b92"
REVISION = "f789cad755533aeaab236350e94fa9bcd5308b27"
HASHES = {
    "source.md": "579d884317253f878e77cd5922b28afb5c94bbe2bde02dc0dad81d40e98a01ca",
    "argus_gaze.json": "b648b75498322028ebdc51b2c72af516f982b721f1e1ce93207d4b8c313a4dc0",
    "file-000.parquet": "35935cbf2f6cf8183433b7096335a2276d7451c2eb294f6a0bd0c9106fb670c4",
}
FIELDS = (
    "device_time",
    "head_pose",
    "left_eye_position",
    "right_eye_position",
    "valid",
    "direction",
    "surface_id",
    "surface_point",
)
FPS = 30
REASONS = ("duplicate", "time", "pose", "stale", "eyes", "direction", "used")


def require(test, message):
    if not test:
        raise ValueError(message)


def load(root=ROOT):
    import pyarrow.parquet as pq

    protocol = (root / "docs/head-control-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(protocol).hexdigest() == PROTOCOL, "Changed protocol")
    folder = root / ".local/et3"
    for path, expected in HASHES.items():
        require(
            hashlib.sha256((folder / path).read_bytes()).hexdigest() == expected, f"Unexpected {path}"
        )
    metadata = json.loads((folder / "argus_gaze.json").read_bytes())
    require(
        metadata["units"]["position"] == "m"
        and any(s["id"] == 0 and s["name"] == "table" for s in metadata["surfaces"]),
        "Different frame",
    )
    names = {k: "observation.gaze." + k for k in FIELDS}
    table = pq.ParquetFile(folder / "file-000.parquet").read(
        columns=["episode_index", "frame_index", "timestamp", *names.values()], use_threads=False
    )
    output = {}
    for ep, size in [(1, 803), (0, 1011)]:
        clip = table.filter(table["episode_index"].combine_chunks().to_numpy() == ep)
        frame = np.arange(size)
        require(np.array_equal(clip["frame_index"].to_numpy(), frame), "Unexpected slot order")
        require(
            np.allclose(clip["timestamp"].to_numpy(), frame / FPS, atol=1e-5, rtol=0),
            "Changed nominal clock",
        )
        output[ep] = {k: np.array(clip[v].to_pylist(), dtype=float) for k, v in names.items()}
    require(output[0]["device_time"][-1] < output[1]["device_time"][0], "Overlapping episodes")
    return output


def norm(v):
    return np.linalg.norm(v, axis=-1)


def unit(v):
    n = norm(v)
    require(np.all(np.isfinite(n) & (n > 1e-12)), "Missing direction")
    return v / n[..., None]


def rotations(q):
    """Active sensor-to-world rotations for an array of xyzw quaternions."""
    x, y, z, w = unit(q).T
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    ).transpose(2, 0, 1)


def apply(r, v):
    return (r @ v[..., None])[..., 0]


def statuses(data):
    """Classify every nominal row once. Do not let repeated samples win extra votes."""
    t = data["device_time"]
    require(len(t) > 0 and np.isfinite(t).all() and np.all(np.diff(t) >= 0), "Invalid device clock")
    residual = np.abs(t - t[0] - np.arange(len(t)) / FPS)
    starts = np.flatnonzero(np.r_[True, np.diff(t) != 0])
    # Resolve half-frame ties before floating-point roundoff can change the winning slot.
    winners = starts.copy()
    for j, (a, b) in enumerate(zip(starts, np.r_[starts[1:], len(t)], strict=True)):
        if b > a + 1:
            values = residual[a:b]
            winners[j] += np.flatnonzero(values <= values.min() + 1e-12)[0]
    unique = np.zeros(len(t), bool)
    unique[winners] = True

    h = data["head_pose"]
    pos = h[:, :3]
    stale = np.zeros(len(t), bool)
    stale[winners[1:]] = np.all(h[winners[1:]] == h[winners[:-1]], axis=1)
    left, right = data["left_eye_position"], data["right_eye_position"]
    separation = norm(right - left)
    direction = norm(data["direction"])
    valid_pose = np.isfinite(h).all(axis=1) & (norm(pos) > 0) & (np.abs(norm(h[:, 3:]) - 1) <= 0.001)
    eyes = (
        np.all(data["valid"] == 1, axis=1)
        & (separation >= 0.035)
        & (separation <= 0.09)
        & (norm(right - pos) <= 0.35)
        & (norm(left - pos) <= 0.35)
    )
    good = [
        unique,
        residual <= 0.5 / FPS + 1e-5,
        valid_pose,
        ~stale,
        eyes,
        np.abs(direction - 1) <= 0.001,
    ]
    return np.select([~ok for ok in good], REASONS[:-1], default="used")


def rigid_control(data, status):
    keep = status == "used"
    require(keep.any(), "No tracked observations")
    h = data["head_pose"][keep]
    r = rotations(h[:, 3:])
    left, right = data["left_eye_position"][keep], data["right_eye_position"][keep]

    def rms(v):
        return float(np.sqrt(np.mean(norm(v - v.mean(axis=0)) ** 2)) * 1000)

    def spreads(v):
        return dict(sensor=rms(apply(r.transpose(0, 2, 1), v)), reversed=rms(apply(r, v)), world=rms(v))

    baseline = spreads(right - left)
    mid = spreads((left + right) / 2 - h[:, :3])
    alternative = min(baseline["reversed"], baseline["world"])
    require(
        baseline["sensor"] <= 3 and 2 * baseline["sensor"] < alternative,
        f"Ambiguous rotation {baseline}",
    )
    return {
        key: {k: round(n, 5) for k, n in values.items()}
        for key, values in [("eye_baseline", baseline), ("sensor_to_midpoint", mid)]
    }


def degrees(a, b):
    return np.degrees(np.arctan2(norm(np.cross(a, b)), np.sum(a * b, axis=-1)))


def coverage(status):
    return {"frames": len(status), **{k: int(np.sum(status == k)) for k in REASONS}}


def median(values):
    return round(float(np.median(values)), 2) if len(values) else None


def metrics(values):
    return dict(
        median=median(values),
        p90=round(float(np.quantile(values, 0.90, method="linear")), 2) if len(values) else None,
        within5=int(np.sum(values <= 5)),
        within10=int(np.sum(values <= 10)),
    )


def episode(data, status, primary):
    count = len(status)
    test = np.flatnonzero(status[FPS:] == "used") + FPS
    cal = np.flatnonzero(status[:FPS] == "used")
    result = dict(
        frames=count,
        calibration=coverage(status[:FPS]),
        test=coverage(status[FPS:]),
        max_gap_ms=round(float(np.diff(data["device_time"]).max()) * 1000, 2),
        available=len(cal) >= 10,
    )
    if not result["available"]:
        return result

    # Fit both hypotheses once with the same measured calibration targets.
    qs = data["head_pose"][:, 3:]
    local = apply(rotations(qs[cal]).transpose(0, 2, 1), unit(data["direction"][cal]))
    fixed_local = unit(local.mean(axis=0))
    fixed_world = unit(unit(data["direction"][cal]).mean(axis=0))
    measured = unit(data["direction"][test])
    head = degrees(apply(rotations(qs[test]), fixed_local), measured)
    world = degrees(fixed_world, measured)

    def group(which):
        return dict(n=int(np.sum(which)), head=metrics(head[which]), world=metrics(world[which]))

    seconds = []
    for start in range(FPS, count, FPS):
        mask = (test >= start) & (test < start + FPS)
        seconds.append(
            dict(
                second=start // FPS,
                frames=min(count - start, FPS),
                n=int(np.sum(mask)),
                head=median(head[mask]),
                world=median(world[mask]),
            )
        )
    result.update(head=metrics(head), world=metrics(world), seconds=seconds)
    if primary:
        # A quaternion and its negative represent the same orientation.
        cos_half = np.abs(unit(qs[test]) @ unit(qs[cal[0]]))
        moved = np.degrees(2 * np.arccos(np.clip(cos_half, 0, 1))) >= 10
        near = (data["surface_id"][test] == 0) & (norm(data["surface_point"][test]) <= 0.05)
        result.update(under10=group(~moved), at_least10=group(moved), centre=group(near))
    return result


def build(root=ROOT):
    data = load(root)
    status = {ep: statuses(rows) for ep, rows in data.items()}
    consistency = rigid_control(data[1], status[1])
    return dict(
        schema="sightline-head-control/1",
        protocol=PROTOCOL,
        revision=REVISION,
        attribution="Argus Science (2026). ET3Space workcell: gaze during targets, head movement and pick and place. © 2026 Argus Science LLC.",
        source=f"https://huggingface.co/datasets/argus-science/et3space-workcell/tree/{REVISION}",
        license="https://creativecommons.org/licenses/by/4.0/",
        changes="Sightline computed timing exclusions, pose checks and aggregate direction errors from numeric records.",
        rms_mm=consistency,
        steady=episode(data[1], status[1], True),
        changing=episode(data[0], status[0], False),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="Create a missing anonymous aggregate report."
    )
    result = build()
    target = ROOT / "docs/head-control.json"
    if parser.parse_args().write and not target.exists():
        target.write_bytes(
            (json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
        )
    require(json.loads(target.read_bytes()) == result, "Published summary differs")
    for key in ("steady", "changing"):
        print(key, json.dumps({k: v for k, v in result[key].items() if k != "seconds"}))
