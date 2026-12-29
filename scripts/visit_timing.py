"""Score whether each five-picture selection contains the scripted phase."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = "959cad95cc6c9842ba8fc9310dd7caf1d3fe617ee73a170e8f722f30acdd9a2a"
POSE_LOCK = "d397e90cb1524b866a8e1ac3b7040cb124975e54ca43fc6ce70409497e9359ad"
PHASES = {"reach": (88, 115), "grip": (67, 136), "approach": (55, 148)}
PADS = ((0, 0), (36, 0), (0, 36), (36, 36))


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def opportunity(frames, kind):
    need(len(frames) == 5 and frames == sorted(frames), "Unordered pictures")
    first = frames[0] <= 23
    final = frames[-1] >= 149
    focus = None
    if kind != "idle":
        low, high = PHASES[kind]
        focus = any(low <= v <= high for v in frames[1:])
    return dict(first=first, focus=focus, last=final, complete=first and final and focus is not False)


def evaluate(log, root=ROOT):
    need(sha(root / "docs/visit-timing-protocol.md") == log["protocol"], "Different sampling rules")
    need(sha(root / "ui/visitMoments.ts") == log["picker"], "Picker changed")
    modes = ("motion", "even")
    if "selection" in log:
        need(sha(root / "ui/visitSelection.ts") == log["selection"], "Pose picker changed")
        baseline = read(root / "docs/visit-timing.json")["report"]
        for entry, old in zip(log["trials"], baseline["trials"], strict=True):
            need(entry["id"] == old["id"] and entry["sha256"] == old["sha256"], "Examples changed")
            need(entry["frames"] == [*range(0, 166, 2), 167], "Unexpected 12 Hz clock")
        modes += ("poses",)
    manifest = read(root / "demo/customer/films.json")
    ids = [r["id"] for r in log["trials"]]
    need(set(manifest) == set(ids) and len(ids) == 14, "Missing clips")
    rows = []
    for r in log["trials"]:
        name = r["id"]
        need(manifest[name]["sha256"] == r["sha256"], "Wrong clip")
        frames = r["frames"]
        need(frames[0] == 0 and frames[-1] == 167 and frames == sorted(set(frames)), "Unexpected clock")
        part = name.split("-")[1]
        kind = part if part == "idle" else part[:-1]
        conditions = PADS if kind == "reach" else PADS[:1]
        for v, (before, after) in zip(r["variants"], conditions, strict=True):
            need((v["before"], v["after"]) == (before, after), "Wrong padding")
            sequence = [0] * before + frames + [167] * after
            last = len(sequence) - 1
            need(v["even"] == [(last * i + 2) // 4 for i in range(5)], "Spacing changed")
            need(v["warning"] in (None, "unstable", "low-motion", "too-short"), "Unexpected warning")
            outcomes = {}
            for approach in modes:
                chosen = v[approach]
                need(
                    len(chosen) == 5
                    and chosen == sorted(set(chosen))
                    and min(chosen) >= 0
                    and max(chosen) <= last,
                    "Repeated sample",
                )
                picked = [sequence[i] for i in chosen]
                outcomes[approach] = dict(frames=picked, **opportunity(picked, kind))
            rows.append(
                dict(id=name, before=before, after=after, kind=kind, warning=v["warning"], **outcomes)
            )
    cohorts = {}
    for name in ("all", "reach", "grip", "approach", "idle", "padded"):
        focus = [
            r
            for r in rows
            if (r["before"] + r["after"] > 0) == (name == "padded")
            and (name in ("all", "padded") or name == r["kind"])
        ]
        counts = {
            method: {
                key: sum(r[method][key] is True for r in focus)
                for key in ("first", "focus", "last", "complete")
            }
            for method in modes
        }
        cohorts[name] = dict(
            n=len(focus), warnings=sum(r["warning"] is not None for r in focus), **counts
        )
    return dict(report=log, rows=rows, summary=cohorts)


def verify(root=ROOT):
    path = root / "docs/visit-timing.json"
    need(sha(path) == LOCK, "Timing evidence changed")
    data = read(path)
    need(evaluate(data["report"], root) == data, "Different timing counts")
    updated = root / "docs/visit-poses.json"
    need(sha(updated) == POSE_LOCK, "Revised timing evidence changed")
    poses = read(updated)
    need(evaluate(poses["report"], root) == poses, "Different pose counts")
    return poses["summary"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-browser", type=Path)
    args = parser.parse_args()
    if args.from_browser:
        result = evaluate(read(args.from_browser))
        path = ROOT / (
            "docs/visit-poses.json" if "selection" in result["report"] else "docs/visit-timing.json"
        )
        if path.exists():
            need(read(path) == result, "Browser run differs")
        else:
            with path.open("xb") as out:
                out.write((json.dumps(result, indent=2) + "\n").encode())
        print(sha(path), result["summary"])
    else:
        print(verify())
