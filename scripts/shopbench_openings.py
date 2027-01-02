"""Gaze-LLE first-frame audit for the six ShopBench development shoppers."""

import argparse
import json
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import av
import numpy as np

from scripts.shopbench_run import ROOT, _read_video, _sha, select_cases
from sightline.media import normalize

DATA = ROOT / "demo/shopbench"
WORK = ROOT / ".local/shopbench/openings"


def rgb0(source):
    with av.open(source) as stream:
        first = next(stream.decode(video=0))
        if first.pts != 0:
            raise ValueError("Expected frame zero.")
        return first.to_ndarray(format="rgb24")


def inputs(root=DATA):
    raw = (root / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    if (manifest["version"], manifest["width"], manifest["height"], manifest["fps"]) != (
        1,
        960,
        540,
        12,
    ):
        raise ValueError("Requires ShopBench v1.")
    return select_cases(manifest["cases"], "dev"), _sha(raw)


def prepare(root=DATA, work=WORK):
    """Group on decoded source RGB. Recreate and verify the actual model input separately."""
    cases, digest = inputs(root)
    archive = json.loads((root / "baselines/gazelle.json").read_bytes())
    if archive["manifest_sha256"] != digest:
        raise ValueError("Baseline belongs to another release.")
    work.mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list)
    with TemporaryDirectory() as tmp:
        for c in cases:
            key = c["id"]
            raw = _read_video(root, c)
            image_hash = _sha(rgb0(BytesIO(raw)).tobytes())
            groups[image_hash].append(key)
            if len(groups[image_hash]) > 1:
                continue
            original = archive["cases"][key]
            if original["sha256"] != c["sha256"]:
                raise ValueError("Movie hash mismatch.")
            decoded = work / (key + ".npy")
            stamp = decoded.with_suffix(".json")
            if stamp.exists() and decoded.exists():
                info = json.loads(stamp.read_bytes())
                if info["normalized_sha256"] == original["normalized_sha256"] and info["pixels"] == _sha(
                    np.load(decoded).tobytes()
                ):
                    continue
            destination = Path(tmp) / (key + ".mp4")
            movie = normalize(BytesIO(raw), destination)
            if movie.digest != original["normalized_sha256"]:
                raise ValueError("Importer did not reproduce the model input.")
            rgb = rgb0(str(destination))
            np.save(decoded, rgb)
            stamp.write_text(
                json.dumps({"normalized_sha256": movie.digest, "pixels": _sha(rgb.tobytes())})
            )
            print(len(groups), key, flush=True)
    summary = dict(manifest_sha256=digest, groups=list(groups.values()))
    (work / "groups.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


CONTROL = WORK.parent / "arm-check"


def detect(work=WORK):
    """Save all candidate boxes, including those withheld by the one-head check."""
    from sightline.gaze import page, page_intel
    from sightline.gaze.detector import get_detector
    from sightline.gaze.intel import get_gpu_model

    detector = get_detector("intel-gpu")
    groups = json.loads((work / "groups.json").read_bytes())
    cases, digest = inputs()
    if groups["manifest_sha256"] != digest or sorted(i for g in groups["groups"] for i in g) != sorted(
        c["id"] for c in cases
    ):
        raise ValueError("Expected the complete development set.")
    detections = {}
    for key, *_ in groups["groups"]:
        image = np.load(work / (key + ".npy"))
        if _sha(image.tobytes()) != json.loads((work / (key + ".json")).read_bytes())["pixels"]:
            raise ValueError("Changed image.")
        boxes = detector.predict(image)
        record = dict(boxes=boxes)
        if len(boxes) > 1:
            record["first"] = prediction(get_gpu_model(), image, boxes[0])
            record["page_first"] = prediction(page_intel.compiled(page.directory()), image, boxes[0])
        detections[key] = record
    (work / "detections.json").write_text(json.dumps(detections) + "\n")


def prediction(model, rgb, head):
    from sightline.encounters.local import _decision
    from sightline.gaze.estimate import peak_from

    heat, inside = model.predict(rgb, tuple(head))
    if (
        heat.shape != (64, 64)
        or not np.isfinite(heat).all()
        or np.ptp(heat) < 1e-6
        or not 0 <= inside <= 1
    ):
        raise ValueError("Invalid model output.")
    peak = peak_from(heat, inside)
    return dict(
        x=peak.point[0],
        y=peak.point[1],
        in_frame=float(inside),
        strength=float(peak.strength),
        state=_decision(0, tuple(head), peak, False).state,
    )


def probe(device, root=DATA, work=WORK, control=CONTROL):
    cases, digest = inputs(root)
    groups = json.loads((work / "groups.json").read_bytes())
    geo = json.loads((control / "geometry.json").read_bytes())
    if groups["manifest_sha256"] != digest or sorted(i for g in groups["groups"] for i in g) != sorted(
        c["id"] for c in cases
    ):
        raise ValueError("Expected the complete development set.")
    if {g[0] for g in groups["groups"]} != set(geo):
        raise ValueError("Rendering and decoded image groups disagree.")
    archive = json.loads((root / "baselines/gazelle.json").read_bytes())
    if archive["manifest_sha256"] != digest:
        raise ValueError("Wrong archive.")
    if device == "gpu":
        from sightline.gaze.intel import get_gpu_model

        model = get_gpu_model()
    elif device == "page":
        from sightline.gaze import page, page_intel

        model = page_intel.compiled(page.directory())
    else:
        from sightline.gaze.model import get_model

        model = get_model()
    out = work / device
    out.mkdir(exist_ok=True)
    for n, (key, *_) in enumerate(groups["groups"], 1):
        sample = archive["cases"][key]
        head = sample["reading"]["gaze"][0]["head"]
        dest = out / (key + ".json")
        stamp = json.loads((work / (key + ".json")).read_bytes())
        rgb = np.load(work / (key + ".npy"))
        if stamp["normalized_sha256"] != sample["normalized_sha256"] or stamp["pixels"] != _sha(
            rgb.tobytes()
        ):
            raise ValueError("Inconsistent frame.")
        readings = {}
        if head:
            readings[device] = prediction(model, rgb, head)
        if device in {"gpu", "page"}:
            if device == "gpu":
                readings["mesh"] = prediction(model, rgb, geo[key]["head"])
            if head:
                with np.load(control / (key + ".npz")) as renders:
                    for name in renders.files:
                        readings[("page_" if device == "page" else "") + name] = prediction(
                            model, renders[name], head
                        )
        dest.write_text(json.dumps(readings) + "\n", encoding="utf-8")
        print(n, key, flush=True)


REPORT = ROOT / "docs/shopbench-openings.json"
RECORDS = ROOT / "docs/shopbench-opening-readings.json"
RADIUS = float(np.hypot(960, 540) * 0.05)


def source_readings(cases, digest, root, runs):
    from scripts.shopbench_score import predictions

    result = {}
    for name in ("gazelle", "page", "center"):
        archive = root / "baselines" / (name + ".json")
        saved = json.loads(archive.read_bytes())["cases"]
        readings = {}
        for c, (status, r) in zip(cases, predictions(archive, cases, digest), strict=True):
            if status != "recorded" or len(r.gaze) != 12:
                raise ValueError("Expected a complete 12-sample archive.")
            readings[c["id"]] = r
        if runs:
            folder = runs / name
            identity = json.loads((folder / "_run.json").read_bytes())
            if identity["variant"] != name:
                raise ValueError("Method mismatch.")
            for case, (status, r) in zip(cases, predictions(folder, cases, digest), strict=True):
                key = case["id"]
                receipt = json.loads((folder / "_status" / (key + ".json")).read_bytes())
                if (
                    status != "complete"
                    or readings[key] != r
                    or receipt["normalized_sha256"] != saved[key]["normalized_sha256"]
                ):
                    raise ValueError(f"{key}: {name} differs from the archived reading.")
        result[name] = {k: r.gaze[0] for k, r in readings.items()}
    return result


def record(root=DATA, work=WORK, control=CONTROL, runs=None):
    cases, digest = inputs(root)
    groups = json.loads((work / "groups.json").read_bytes())
    geo = json.loads((control / "geometry.json").read_bytes())
    first = source_readings(cases, digest, root, runs)
    detections = json.loads((work / "detections.json").read_bytes())
    if groups["manifest_sha256"] != digest or sorted(i for g in groups["groups"] for i in g) != sorted(
        c["id"] for c in cases
    ):
        raise ValueError("Missing or unexpected development case.")
    refs = {}
    for c in cases:
        blob = (root / c["truth"]).read_bytes()
        if _sha(blob) != c["truth_sha256"]:
            raise ValueError("Changed answer key.")
        t = json.loads(blob)
        refs[c["id"]] = (t["gaze"][0], t["tracks"][0], t["camera"]["matrix"], c["shopper"])
    records = []
    for group in groups["groups"]:
        key = group[0]
        if any(refs[j] != refs[key] or any(r[j] != r[key] for r in first.values()) for j in group[1:]):
            raise ValueError("A repeated opening has different answers or predictions.")
        target, track, matrix, shopper = refs[key]
        if target["state"] != "target" or target["ms"] != 0:
            raise ValueError("Expected an in-frame opening aim.")
        meta = geo[key]
        if meta["rest_pixels"] != {k: v["pixels"] for k, v in track["units"].items()}:
            raise ValueError(f"{key}: different starting product visibility.")
        head = first["gazelle"][key].head
        if head != first["page"][key].head:
            raise ValueError("Local detectors disagree.")
        raw = dict(detections[key])
        boxes = raw.pop("boxes")
        for device in ("cpu", "gpu", "page"):
            raw.update(json.loads((work / device / (key + ".json")).read_bytes()))
        for method, mode in (("gazelle", "gpu"), ("page", "page")):
            s = first[method][key]
            if s.ms != 0:
                raise ValueError("Opening sample missing.")
            if head:
                p = raw[mode]
                if s.state != p["state"] or (s.state == "target" and (s.x, s.y) != (p["x"], p["y"])):
                    raise ValueError(f"{key}: probe failed to reproduce {method}.")
            elif (s.state, s.reason) != ("unclear", "Multiple possible heads in the picture."):
                raise ValueError("Unexpected detector failure.")

        def project(point, matrix=matrix):
            h = np.array(matrix) @ np.array([*point, 1.0])
            return (0.5 + 0.5 * h[:2] / h[3] * [1, -1]).round(6).tolist()

        aim = [target["x"], target["y"]]
        if distance(aim, project(track["aim"])) > 0.1:
            raise ValueError("3D aim disagrees with the scored target.")
        other = next((u["xy"] for k, u in track["units"].items() if k != target["product"]), None)
        records.append(
            dict(
                ids=group,
                shopper=shopper,
                target=aim,
                product=target["product"],
                other=other,
                alternate=meta.get("alternate"),
                eyes_changed_pixels=meta.get("eyes_head_diff"),
                eye=project(track["eye"]),
                head=list(head) if head else None,
                boxes=boxes,
                mesh=meta["head"],
                same_head_diff=meta["same_head_diff"],
                other_head_diff=meta.get("other_head_diff"),
                normalized_rgb=json.loads((work / (key + ".json")).read_bytes())["pixels"],
                outputs=raw,
            )
        )
    return dict(version=1, manifest_sha256=digest, split="dev", openings=records)


def distance(a, b):
    return float(np.hypot((a[0] - b[0]) * 960, (a[1] - b[1]) * 540))


def xy(prediction):
    return [prediction["x"], prediction["y"]]


def tally(rows, method):
    hits = away = unclear = raw = other = raw_other = 0
    for row in rows:
        p = row["outputs"][method]
        good = distance(xy(p), row["target"]) <= RADIUS
        near_other = row["other"] is not None and distance(xy(p), row["other"]) <= RADIUS
        raw += good
        raw_other += near_other
        hits += good and p["state"] == "target"
        other += near_other and p["state"] == "target"
        away += p["state"] == "away"
        unclear += p["state"] == "unclear"
    return dict(
        n=len(rows),
        hits=hits,
        away=away,
        unclear=unclear,
        mapped=len(rows) - away - unclear,
        other=other,
        raw=raw,
        raw_other=raw_other,
    )


def check_predictions(row):
    from sightline.encounters.local import _decision
    from sightline.gaze.estimate import Peak

    required = {"mesh"}
    if row["head"]:
        if row["boxes"] != [row["head"]]:
            raise ValueError("Detector did not reproduce the original head.")
        required.update({"gpu", "cpu", "rest", "same", "page", "page_rest", "page_same"})
        if row["other"]:
            required.update({"other", "page_other", "eyes", "page_eyes", "turn", "page_turn"})
    else:
        if len(row["boxes"]) <= 1:
            raise ValueError("Expected multiple detected heads.")
        required.update({"first", "page_first"})
    if required != set(row["outputs"]):
        raise ValueError("Missing or unexpected probes.")
    for method, p in row["outputs"].items():
        if not all(0 <= v <= 1 for v in (*xy(p), p["strength"], p["in_frame"])):
            raise ValueError("Invalid peak.")
        head = row["mesh"] if method == "mesh" else row["boxes"][0]
        peak = Peak(tuple(xy(p)), p["strength"], p["in_frame"])
        if _decision(0, tuple(head), peak, False).state != p["state"]:
            raise ValueError("Changed operating point or inconsistent peak.")


POSES = ("rest", "same", "other", "page_rest", "page_same", "page_other")


def arm_results(rows):
    return {m: tally(rows, m) for m in POSES}


def opening_counts(rows):
    valid = [r for r in rows if r["head"]]
    g = tally(valid, "gpu")
    return dict(
        n=len(rows),
        multiple=len(rows) - len(valid),
        away=g["away"],
        mapped=g["mapped"],
        raw=g["raw"],
        hits=g["hits"],
        page_hits=tally(valid, "page")["hits"],
    )


def redirects(rows, method):
    """With the arm at rest, can the model follow the target to the opposite shelf?"""
    rest = "page_rest" if method.startswith("page_") else "rest"
    hits = both = away = unchanged_cell = raw = 0
    for row in rows:
        before, after = row["outputs"][rest], row["outputs"][method]
        unchanged_cell += xy(before) == xy(after)
        # The two radius disks can overlap. For a successful pair require
        # both plotted points to be strictly nearer their own aim as well.
        start = distance(row["target"], xy(before))
        end = distance(row["alternate"], xy(after))
        previous = (
            before["state"] == "target"
            and start <= RADIUS
            and start < distance(row["alternate"], xy(before))
        )
        good = end <= RADIUS
        raw += good
        hits += good and after["state"] == "target"
        both += (
            good and previous and after["state"] == "target" and end < distance(row["target"], xy(after))
        )
        away += after["state"] == "away"
    return dict(n=len(rows), hits=hits, both=both, away=away, raw=raw, unchanged_cell=unchanged_cell)


def summarize(data):
    from sightline.gaze.estimate import MIN_SCORE

    all_rows = data["openings"]
    visits = [key for r in all_rows for key in r["ids"]]
    shoppers = {r["shopper"] for r in all_rows}
    if (data["version"], data["split"], len(shoppers), len(all_rows), len(visits), len(set(visits))) != (
        1,
        "dev",
        6,
        120,
        144,
        144,
    ):
        raise ValueError("Expected 120 distinct openings from 144 development visits.")
    for row in all_rows:
        check_predictions(row)
    seen = [r for r in all_rows if r["head"]]
    multiple = [r for r in all_rows if not r["head"]]
    shelves = {"upper": [], "lower": [], "single": []}
    for r in all_rows:
        shelf = "single"
        if r["other"]:
            shelf = "upper" if r["target"][1] < r["other"][1] else "lower"
        shelves[shelf].append(r)
    pairs = [r for r in seen if r["other"]]
    unchanged = [r for r in pairs if r["same_head_diff"] == r["other_head_diff"] == 0]
    example = min(unchanged, key=lambda r: r["ids"][0])
    down = []
    errors = []
    eyes = 0
    peaks = []
    hidden = []
    for r in seen:
        x1, y1, x2, y2 = r["head"]
        x, y = r["eye"]
        eyes += x1 <= x <= x2 and y1 <= y <= y2
        p = r["outputs"]["gpu"]
        peaks.append(p)
        err = distance(xy(p), r["target"])
        if p["state"] == "target":
            down.append((p["y"] - r["target"][1]) * 540)
            errors.append(err)
        if err <= RADIUS and p["state"] == "away":
            hidden.append(p)
    methods = {m: tally(seen, m) for m in ("gpu", "cpu", "page", "rest", "same")}
    methods["mesh"] = tally(all_rows, "mesh")

    def median(seq):
        return round(float(np.median(seq)), 3)

    return dict(
        version=1,
        split="dev",
        manifest_sha256=data["manifest_sha256"],
        visits=len(visits),
        shoppers=len(shoppers),
        unique=len(all_rows),
        radius_px=round(RADIUS, 5),
        multiple=len(all_rows) - len(seen),
        eye_inside=eyes,
        methods=methods,
        by_shelf={k: opening_counts(rows) for k, rows in shelves.items()},
        by_shopper={
            k: opening_counts([r for r in all_rows if r["shopper"] == k]) for k in sorted(shoppers)
        },
        first_box={k: tally(multiple, k) for k in ("first", "page_first")},
        checks=dict(
            cpu_state_matches=sum(
                p["state"] == r["outputs"]["cpu"]["state"] for r, p in zip(seen, peaks, strict=True)
            ),
            cpu_cell_matches=sum(
                xy(p) == xy(r["outputs"]["cpu"]) for r, p in zip(seen, peaks, strict=True)
            ),
            raw_below=sum(p["y"] > r["target"][1] for r, p in zip(seen, peaks, strict=True)),
            median_in_frame=median([p["in_frame"] for p in peaks]),
            hidden_hits=len(hidden),
            hidden_max_in_frame=round(max(p["in_frame"] for p in hidden), 4),
            hidden_max_score=round(max(p["in_frame"] * p["strength"] for p in hidden), 4),
            score_threshold=MIN_SCORE,
            mapped_below=sum(v > 0 for v in down),
            min_drop_px=round(min(down), 2),
            median_drop_px=median(down),
            min_error_px=round(min(errors), 2),
            median_error_px=median(errors),
        ),
        pairs=arm_results(pairs),
        identical_head=arm_results(unchanged),
        redirect={m: redirects(pairs, m) for m in ("eyes", "turn", "page_eyes", "page_turn")},
        median_eye_pixels=median([r["eyes_changed_pixels"] for r in pairs]),
        example=dict(
            id=example["ids"][0],
            product=example["product"],
            target=example["target"],
            poses={
                k: dict(
                    point=xy(v),
                    state=v["state"],
                    inside=round(v["in_frame"], 4),
                    distance_px=round(distance(xy(v), example["target"]), 1),
                )
                for k, v in example["outputs"].items()
                if k in POSES
            },
        ),
    )


def illustrations(example, control=CONTROL):
    from PIL import Image

    with np.load(control / (example["id"] + ".npz")) as frames:
        for name in ("rest", "same", "other"):
            Image.fromarray(frames[name]).save(
                ROOT / f"demo/encounters/shopbench-{name}.webp", quality=83
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["prepare", "detect", "gpu", "cpu", "page", "score", "check"])
    parser.add_argument(
        "--runs-root",
        type=Path,
        help="For score, first verify fresh predictions against the v1 archive.",
    )
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare()
    elif args.mode == "detect":
        detect()
    elif args.mode == "score":
        data = record(runs=args.runs_root)
        summary = summarize(data)
        illustrations(summary["example"])
        RECORDS.write_text(
            json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n"
        )
        REPORT.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    elif args.mode == "check":
        data = json.loads(RECORDS.read_bytes())
        if summarize(data) != json.loads(REPORT.read_bytes()):
            raise ValueError("Saved totals disagree.")
        print("Opening audit reproduced.")
    else:
        probe(args.mode)


if __name__ == "__main__":
    main()
