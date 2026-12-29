"""Measure a tracked surface change and hand timing without filling gaps."""

from __future__ import annotations

import json
import math
from itertools import groupby

from tools.workcell.source import COUNT, DATA, FIRST, FPS, PROTOCOL, require

MOVES = ((0, 144, 3, 2), (144, 245, 3, 2), (245, 333, 2, 3), (333, 420, 2, 3))
GATES = (292, 282, 302)
NAMES = {-1: "unavailable", 0: "table", 2: "plate", 3: "tray"}


def runs(series):
    result = []
    offset = 0
    for number, group in groupby(series):
        count = len(list(group))
        result.append([offset, offset + count, int(number)])
        offset += count
    return result


def arrival(series, source, dest):
    started = False
    for start, end, surface in runs(series):
        if end - start < 3:
            continue
        if surface == source:
            started = True
        if started and surface == dest:
            return start
    return None


def accepted(p):
    return p is not None and 175 <= p[0] <= 425 and 100 <= p[1] <= 300


def crossing(points, start, stop, direction, gate):
    """Inclusive observations, equality at the line counts on the source side."""
    prior = None
    departed = False
    bracket = None
    for i in range(start, stop):
        p = points[i]
        if not accepted(p):
            continue
        distance = direction * (p[0] - gate)
        if distance <= -15:
            departed = True
        if not departed:
            continue
        if distance <= 0:
            prior = i
            bracket = None
        elif bracket is None:
            bracket = [prior, i]
        if distance >= 15:
            return {"bracket": bracket, "status": "timed" if bracket[1] - bracket[0] <= 6 else "gap"}
    return {"bracket": None, "status": "no arrival" if departed else "no departure"}


def timing(points, start, stop, direction, gate, gaze):
    event = crossing(points, start, stop, direction, gate)
    if event["status"] == "timed" and gaze is not None:
        low, high = event["bracket"]
        event.update(difference=[low - gaze, high - gaze], sensitivity=[low - gaze - 3, high - gaze + 3])
    return event


def pose_delta(pose, reference):
    """Unsigned rotation magnitude for unit quaternions in the same basis."""
    import numpy as np

    norms = np.linalg.norm(pose[:, 3:], axis=1)
    available = np.isfinite(pose).all(axis=1) & (norms > 0)
    require(available[reference], "Invalid first head sample")
    q = pose[available, 3:] / norms[available, None]
    first = pose[reference, 3:] / norms[reference]
    angles = np.full(len(pose), np.nan)
    angles[available] = np.rad2deg(2 * np.arccos(np.minimum(1, np.abs(q @ first))))
    return angles


def summary(values):
    import numpy as np

    return {
        key: round(float(value), 3)
        for key, value in zip(("p50", "p90", "max"), np.percentile(values, [50, 90, 100]), strict=True)
    }


def sequence(rows, full, start, size, part):
    import numpy as np

    def col(name):
        return np.asarray(rows["observation.gaze." + name][start : start + size])

    require(
        rows["episode_index"][start : start + size] == [part] * size
        and rows["frame_index"][start : start + size] == list(range(size)),
        "Episode clock changed",
    )
    device = col("device_time")
    all_t = np.array(full["device_time"])
    require((np.diff(all_t) > 0).all(), "Unexpected sample order")
    index = np.searchsorted(all_t, device)
    require(np.array_equal(all_t[index], device), "Unknown gaze samples")
    target = (start + 205 + np.arange(size)) / FPS
    offset = np.abs(target - device)
    j = np.clip(np.searchsorted(all_t, target), 1, len(all_t) - 1)
    nearest = np.minimum(np.abs(target - all_t[j - 1]), np.abs(target - all_t[j]))
    require(np.all(offset <= nearest + 1e-6), "Non-nearest sample")
    spec = {
        "valid": ["left", "right"],
        "surface_id": None,
        "surface_point": ["horizontal", "vertical"],
        "workcell_camera_point": ["u", "v"],
        "head_pose": ["x", "y", "z", "qx", "qy", "qz", "qw"],
    }
    for key, suffix in spec.items():
        stream = (
            np.column_stack([full[key + "_" + s] for s in suffix]) if suffix else np.asarray(full[key])
        )
        require(
            np.array_equal(col(key), stream[index], equal_nan=True), "Full-rate disagreement on " + key
        )
    surfaces = col("surface_id").astype(int)
    points = col("surface_point")
    positions = col("workcell_camera_point") / 2
    clock = offset <= 0.5 / FPS
    eyes = (col("valid") == 1).all(axis=1)
    exists = (surfaces >= 0) & np.isfinite(points).all(axis=1) & np.isfinite(positions).all(axis=1)
    ok = clock & eyes & exists
    info = {
        "frames": size,
        "repeated": size - len(set(device)),
        "old": int((~clock).sum()),
        "invalid": int((~eyes).sum()),
        "missing": int((~exists).sum()),
        "usable": int(ok.sum()),
        "maxOffsetMs": round(float(offset.max()) * 1000, 3),
    }
    return info, np.where(ok, surfaces, -1), positions, points, col("head_pose"), clock


def head_motion(data):
    import numpy as np

    checks, surfaces, _, points, pose, clock = data
    rotation = pose_delta(pose, 0)
    valid = clock & np.isfinite(rotation) & (np.linalg.norm(pose[:, :3], axis=1) > 0)
    require(valid[0], "First measurement unavailable")
    keep = valid & (surfaces == 0)
    require(keep[:30].any(), "No start points")
    center = np.median(points[:30][keep[:30]], axis=0)
    distances = np.linalg.norm(points[keep] - center, axis=1) * 1000
    angles = rotation[keep]
    order = np.flatnonzero(valid)
    frozen = np.zeros(len(pose), dtype=bool)
    frozen[order[1:]] = np.all(pose[order[1:]] == pose[order[:-1]], axis=1)
    fresh = ~frozen[keep]
    banks = []
    for threshold in (15, 30):
        rows = angles >= threshold
        banks.append(
            {
                "degrees": threshold,
                "frames": int(rows.sum()),
                "fresh": int((rows & fresh).sum()),
                "freshWithin50": int((rows & fresh & (distances <= 50)).sum()),
                "within50": int((rows & (distances <= 50)).sum()),
                "within25": int((rows & (distances <= 25)).sum()),
            }
        )
    return {
        "checks": checks,
        "noPose": int((~valid).sum()),
        "repeatedPose": int((~fresh).sum()),
        "first": int(keep[:30].sum()),
        "measured": int(keep.sum()),
        "degrees": summary(angles),
        "mm": summary(distances),
        "turns": banks,
    }


def movement(data, pairs):
    checks, surfaces, *_ = data
    require(len(pairs) == COUNT and all(len(ps) == 2 for ps in pairs), "Incomplete hand run")
    require(
        all(p is None or len(p) == 2 and all(math.isfinite(v) for v in p) for ps in pairs for p in ps),
        "Invalid positions",
    )
    require(set(surfaces) <= NAMES.keys(), "Other surface in transfer")
    arms = {"image": [p[0] for p in pairs], "video": [p[1] for p in pairs]}
    moves = []
    for start, stop, source, dest in MOVES:
        time = arrival(surfaces[start:stop], source, dest)
        gaze = None if time is None else start + time
        direction = 1 if dest == 2 else -1
        moves.append(
            {
                "start": start,
                "stop": stop,
                "source": source,
                "dest": dest,
                "gaze": gaze,
                "hands": {
                    mode: [timing(points, start, stop, direction, g, gaze) for g in GATES]
                    for mode, points in arms.items()
                },
            }
        )
    coverage = {
        mode: {
            "detected": sum(p is not None for p in points),
            "accepted": sum(accepted(p) for p in points),
        }
        for mode, points in arms.items()
    }
    return {
        "checks": checks,
        "gates": list(GATES),
        "hands": coverage,
        "moves": moves,
        "runs": runs(surfaces),
    }


def measure():
    import pyarrow.parquet as pq

    rows = pq.read_table(DATA / "records.parquet").to_pydict()
    full = pq.read_table(DATA / "gaze.parquet").to_pydict()
    head = sequence(rows, full, 1011, 803, 1)
    transfer = sequence(rows, full, FIRST, COUNT, 2)
    predictions = json.loads((DATA / "hands.json").read_bytes())
    require(predictions["protocol"] == PROTOCOL, "Wrong hand protocol")
    study = {
        "protocol": PROTOCOL,
        "head": head_motion(head),
        "transfer": movement(transfer, predictions["points"]),
    }
    return study, transfer, predictions["points"]


if __name__ == "__main__":
    from tools.workcell.source import verify

    verify()
    print(json.dumps(measure()[0]))
