"""Build a local, server-free reference viewer beside the ShopBench videos."""

import argparse
import hashlib
import json
import re
from bisect import bisect_left
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "demo" / "shopbench"
TEMPLATE = ROOT / "tools" / "scene" / "shopbench" / "gallery.html"
TOKEN = "__SHOPBENCH_DATA__"


def _local_file(root: Path, name: str, folder: str, extension: str) -> Path:
    if not re.fullmatch(rf"{folder}/[\w.-]+\.{extension}", name):
        raise ValueError(f"Expected a local {folder} file, got {name!r}")
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"Missing or nonlocal asset {name!r}")
    return path


def _case(root: Path, row: dict, fps: int) -> dict:
    clip = row["id"]
    video = _local_file(root, row["video"], "videos", "mp4")
    with video.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != row["sha256"]:
            raise ValueError(f"Video digest changed for {clip}")
    path = _local_file(root, row["truth"], "truth", "json")
    raw = path.read_bytes()
    if "truth_sha256" in row and hashlib.sha256(raw).hexdigest() != row["truth_sha256"]:
        raise ValueError(f"Reference digest changed for {clip}")
    truth = json.loads(raw)
    if truth["id"] != clip:
        raise ValueError(f"Reference mismatch for {clip}")

    # Use the dataset's rounded timestamps for half-open interval membership.
    # Seeking by a rounded millisecond could otherwise land on the previous frame.
    clock = [round(i * 1000 / fps) for i in range(row["frames"])]
    if not clock or [s["ms"] for s in truth["gaze"]] != clock:
        raise ValueError(f"Gaze clock mismatch for {clip}")
    gaze = []
    for sample in truth["gaze"]:
        if sample["state"] == "target":
            x, y = sample["x"], sample["y"]
            if not (0 <= x <= 1 and 0 <= y <= 1):
                raise ValueError(f"Target outside the image for {clip}")
            gaze.append([round(x, 6), round(y, 6), sample.get("product")])
        elif sample["state"] in {"away", "ignore"}:
            gaze.append(sample["state"])
        else:
            raise ValueError(f"Unknown gaze state for {clip}")

    events = []
    for event in sorted(truth["events"], key=lambda e: e["start_ms"]):
        start, end = event["start_ms"], event["end_ms"]
        first, stop = bisect_left(clock, start), bisect_left(clock, end)
        if first == stop or not 0 <= start < end <= row["duration_ms"]:
            raise ValueError(f"Invalid action window for {clip}")
        events.append(
            dict(
                kind=event["kind"],
                product=event["product"],
                start=start,
                end=end,
                first=first,
                stop=stop,
                **({"basis": event["basis"]} if "basis" in event else {}),
            )
        )
    fields = ("id", "split", "scenario", "shopper", "tags", "video", "truth", "duration_ms")
    products = [{k: p[k] for k in ("id", "name", "initial", "final")} for p in truth["products"]]
    return {
        **{key: row[key] for key in fields},
        "products": products,
        "first_look": truth["first_look"],
        "first_reach": truth["first_reach"],
        "gaze": gaze,
        "events": events,
        "pair": row.get("pair"),
        "shared": row.get("shared_frames"),
        "ticks": [round(i * (len(clock) - 1) / 11) for i in range(12)],
        "predictions": [],
    }


def build(root: Path = DEFAULT, runs: dict[str, Path] | None = None) -> Path:
    raw = (root / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    data = {key: manifest[key] for key in ("fps", "width", "height")}
    rows = manifest["cases"]
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Expected at least one case and unique clip IDs")
    data["cases"] = [_case(root, row, data["fps"]) for row in rows]
    if runs is None:
        runs = {
            label: root / "baselines" / name
            for label, name in (("Gaze-LLE", "gazelle.json"), ("PaGE", "page.json"))
            if (root / "baselines" / name).is_file()
        }
    if len(runs) > 2:
        raise ValueError("Choose at most two gaze overlays.")
    if runs:
        from scripts.shopbench_score import predictions

        for label, path in runs.items():
            records = predictions(path, rows, hashlib.sha256(raw).hexdigest())
            for case, (_, reading) in zip(data["cases"], records, strict=True):
                if reading and reading.gaze:
                    points = {
                        round(g.ms * data["fps"] / 1000): [g.x, g.y] if g.state == "target" else g.state
                        for g in reading.gaze
                    }
                    case["predictions"].append(dict(label=label, points=points))
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count(TOKEN) != 1:
        raise ValueError("Expected one gallery data placeholder")
    output = root / "index.html"
    (root / "gallery.js").write_bytes(TEMPLATE.with_suffix(".js").read_bytes())
    output.write_text(template.replace(TOKEN, payload), encoding="utf-8", newline="\n")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT, help="Folder containing manifest.json")
    parser.add_argument("--run", action="append", help="Overlay up to two NAME=DIR gaze runs")
    args = parser.parse_args()
    runs = {}
    for spec in args.run or []:
        label, _, path = spec.partition("=")
        if not label or not path or label in runs:
            parser.error("Use unique NAME=DIR arguments.")
        runs[label] = Path(path)
    print(build(args.root, runs or None))
