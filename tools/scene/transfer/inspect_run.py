"""Recompute pose summaries and inspect rendered evidence without launching Blender."""

import motion
import numpy as np
import transfer_io as io
import validation
from motion import PRODUCTS
from motion import VARIANT_FRAMES as FRAMES
from PIL import Image


def check_metadata(output):
    data = io.read(output / "AB_checks.json")
    for name, expected in validation.reports(data).items():
        if io.read(output / name) != expected:
            raise ValueError(f"Recorded measurements disagree with {name}")
    ui = io.read(output / "ui.json")
    if (
        tuple(ui["size"]) != motion.SIZE
        or ui["camera_m"] != data["camera"]
        or ui["lens_mm"] != data["lens"]
    ):
        raise ValueError("Camera metadata changed")
    if [anchor["index"] for anchor in ui["anchors"]] != sorted(motion.ANCHORS):
        raise ValueError("Wrong anchor frames")
    for anchor in ui["anchors"]:
        i = anchor["index"]
        row = data["rows"][i]
        if (
            anchor["can_xyxy_px"] != row["projection"]["body_box_px"]
            or anchor["hand_xyxy_px"] != row["hand_box_px"]
            or anchor["t_s"] != i / motion.FPS
        ):
            raise ValueError(f"Anchor changed at frame {i}")
    print(f"Checked {len(data['rows'])} poses, four routes, contacts and camera coordinates.")
    return data


def load_image(path, record):
    if io.digest(path) != record["sha256"] or path.stat().st_size != record["bytes"]:
        raise ValueError(f"Modified image {path}")
    with Image.open(path) as png:
        if png.size != motion.SIZE or png.mode != "RGB" or png.format != "PNG":
            raise ValueError(f"Invalid format {path}")
        png.verify()
    with Image.open(path) as png:
        return np.asarray(png)


def inspect_berry(path, record, row):
    pixels = load_image(path, record)
    # Test both the light lettering and dark card backgrounds at the
    # projected label centres. The actual lettering needs a visual check.
    markers = {}
    for label, marker in row["slot_markers"].items():
        x, y = np.rint(np.array(marker["centre_px"])).astype(int)
        half = 8
        sample = pixels[y - 2 * half : y + 2 * half, x - half : x + half].mean(-1)
        bright, dark = int((sample > 166).sum()), int((sample < 110).sum())
        if bright < sample.size * 0.05 or dark < sample.size * 0.05:
            raise ValueError(f"Check card {label} in {path.name}")
        markers[label] = dict(centre_xy_px=[int(x), int(y)], bright=bright, dark=dark)

    box = np.rint(np.asarray(row["projection"]["body_box_px"])).astype(int)
    x0, y0, x1, y1 = box
    red, green, blue = pixels[y0:y1, x0:x1].astype(float).transpose(2, 0, 1)
    red_count = int(((red > 90) & (red > 1.6 * green) & (red > 1.3 * blue)).sum())
    if red_count < red.size * 0.05:
        raise ValueError(f"Check exposed red can in {path.name}")
    return dict(
        file=path.name,
        frame=row["frame"],
        t_s=row["frame"] / motion.FPS,
        sha256=record["sha256"],
        body_box_xyxy_px=box.tolist(),
        red_pixels_in_box=red_count,
        markers=markers,
    )


def check_frames(output, data):
    manifest = io.read(output / "manifest.json")
    spec = manifest["spec"]
    entries = {int(n): e for n, e in manifest["frames"].items()}
    full = set(range(motion.LAST + 1))
    if not manifest["complete"] or set(entries) != full or manifest["completed"] != len(full):
        raise ValueError("Missing source frames")
    if (
        spec["size"] != list(motion.SIZE)
        or spec["fps"] != motion.FPS
        or spec["samples"] != motion.SAMPLES
        or spec["seed"] != motion.SEED
        or spec["denoiser"] != "OPENIMAGEDENOISE"
        or spec["engine"] != "CYCLES"
    ):
        raise ValueError("Unexpected rendering settings")
    if "measurement_hashes" in spec:
        for field, expected in io.inputs(output).items():
            if spec[field] != expected:
                raise ValueError(f"Changed render inputs: {field}")
    else:
        # An earlier recording stored measurement digests alongside its scripts.
        # Its local scripts are never imported or used for a fresh render.
        for name in ("AB_checks.json", "frame_map.json"):
            if io.digest(output / name) != spec["source_hashes"][name]:
                raise ValueError(f"Changed recorded geometry: {name}")
        print("Archived run. Checking the original measurements and image digests.")
    _, sources = motion.poses()
    records, durations, holds = [], [], []
    for i in sorted(entries):
        info = entries[i]
        path = output / "frames" / f"{i:04d}.png"
        if info["frame"] != i or info["timestamp_s"] != i / motion.FPS or path != output / info["file"]:
            raise ValueError(f"Unexpected manifest entry for {i}")
        record = inspect_berry(path, info, data["rows"][i])
        src = info["identical_to"]
        if src != sources[i]:
            raise ValueError(f"Invalid hold mapping at {i}")
        if src == i:
            durations.append(info["elapsed_s"])
        else:
            if entries[src]["sha256"] != record["sha256"]:
                raise ValueError(f"Hold differs from source at {i}")
            holds.append(i)
        records.append(record)
    report = dict(
        complete=manifest["complete"],
        checked=len(records),
        rendered=len(durations),
        holds=holds,
        min_red_pixels_in_projected_box=min((r["red_pixels_in_box"] for r in records), default=None),
        seconds_per_pose_median=float(np.median(durations)) if durations else None,
        measured_seconds=sum(durations),
        total_bytes=sum(e["bytes"] for e in entries.values()),
    )
    if spec["unique_poses"] != len(durations):
        raise ValueError("Check repeated poses")
    expected_files = {f"{i:04d}.png" for i in full}
    if expected_files != {p.name for p in (output / "frames").glob("*.png")}:
        raise ValueError("Unexpected sequence files")
    report["images"] = records
    print(f"Checked {len(records)} Berry frames and {len(holds)} exact holds.")
    return report


def pixels(image, reference, row):
    x0, y0, x1, y1 = np.rint(row["projection"]["body_box_px"]).astype(int)
    w, h = x1 - x0, y1 - y0
    # The top portion of the printed surface stays above the moving hand.
    x, y = x0 + w // 5, y0 + round(0.14 * h)
    xend, yend = x1 - w // 5, y0 + round(0.32 * h)
    a = image[y:yend, x:xend].astype(int)
    b = reference[y:yend, x:xend].astype(int)
    changed = (np.abs(a - b).max(axis=2) >= 24).sum()
    if changed <= a.shape[0] * a.shape[1] * 0.15:
        raise ValueError(f"Inspect visible artwork for frame {row['frame']}")
    # This fixed stock patch samples only the upper row, away from the
    # moving package. Small indirect lighting differences are possible.
    static = np.abs(image[60:150, 680:1180].astype(int) - reference[60:150, 680:1180].astype(int))
    return dict(
        band_xyxy_px=[int(k) for k in (x, y, xend, yend)],
        band_median_rgb=np.median(a, axis=(0, 1)).tolist(),
        source_median_rgb=np.median(b, axis=(0, 1)).tolist(),
        changed_band_pixels=int(changed),
        upper_stock_pixels_delta_ge_24=int((static.max(axis=2) >= 24).sum()),
    )


def check_product(output, variant, label, metadata, parent, rows):
    folder = output / "variant"
    result = []
    entries = variant["frames"][label]
    if not entries:
        return result
    bindings = variant["changed_bindings"][label]
    if (
        bindings["object"] != "Transfer can"
        or bindings["slot"] != 1
        or bindings["before"] != ["DATA", "fruit2_1"]
        or bindings["after"] != ["OBJECT", metadata["artwork"][label]["material"]]
    ):
        raise ValueError(f"Unexpected material change {bindings}")
    for key, record in sorted(entries.items(), key=lambda q: int(q[0])):
        i = int(key)
        path = folder / label / f"{i:04d}.png"
        if i not in FRAMES or record["frame"] != i or path != folder / record["file"]:
            raise ValueError(f"Unexpected sample {path}")
        if record["geometry"] != metadata["source_pose_digests"][key]:
            raise ValueError(f"Changed geometry {path}")
        source = parent["frames"][key]
        if source["sha256"] != record["source_sha256"]:
            raise ValueError(f"Source mismatch at {i}")
        current = load_image(path, record)
        reference = load_image(output / source["file"], source)
        checks = record["checks"]
        if (
            checks["projection"] != rows[i]["projection"]
            or checks["seat_support"] != rows[i]["can_shelf"]
        ):
            raise ValueError(f"Changed projection or support at {i}")
        if max(checks["pupil_error_mm"].values()) > 0.15:
            raise ValueError(f"Changed gaze at {i}")
        if checks["max_length_error_mm"] > 0.003 or checks["hand_gap_delta_mm"] > 0.01:
            raise ValueError(f"Pose changed at {i}")
        identity = pixels(current, reference, rows[i])
        result.append(dict(frame=i, file=record["file"], sha256=record["sha256"], **identity))
    return result


def check_variants(output, assets, data):
    folder = output / "variant"
    variant = io.read(folder / "manifest.json")
    meta = variant["spec"]
    parent = io.read(output / "manifest.json")
    rows = data["rows"]
    if io.digest(output / "manifest.json") != meta["source_sha256"] or meta["source"] != parent["spec"]:
        raise ValueError("Unexpected source sequence")
    if (
        "measurement_hashes" in parent["spec"]
        and io.digest(io.SOURCE / "variants.py") != meta["script_sha256"]
    ):
        raise ValueError("Variant input script changed")
    routes = {
        route: [indices[i] for i in FRAMES]
        for route, indices in io.read(output / "frame_map.json").items()
    }
    if any(set(x) - set(FRAMES) for x in routes.values()):
        raise ValueError("A route requires an unrendered source image")
    if meta["indices"] != list(FRAMES) or meta["unchanged_bindings"] <= 0:
        raise ValueError("Unexpected variant specification")
    for index, product in enumerate(PRODUCTS):
        wrap = meta["artwork"][product]
        original = assets / f"fruit{index}_1.png"
        if wrap["texture"] != original.name or wrap["sha256"] != io.digest(original):
            raise ValueError(f"Artwork mismatch for {product}")
    samples = {name: check_product(output, variant, name, meta, parent, rows) for name in PRODUCTS[:2]}
    for name, records in samples.items():
        if [r["frame"] for r in records] != list(FRAMES):
            raise ValueError(f"Incomplete samples for {name}")
        if {p.name for p in (folder / name).glob("*.png")} != {f"{i:04d}.png" for i in FRAMES}:
            raise ValueError(f"Unexpected sequence contents for {name}")
    if not variant["complete"] or variant["completed"] != 2 * len(FRAMES):
        raise ValueError("Incomplete variant jobs")
    for a, b in zip(samples["apple"], samples["orange"], strict=True):
        if a["sha256"] == b["sha256"]:
            raise ValueError("Two supposedly distinct wraps rendered identically")
    checks = [r["checks"] for records in variant["frames"].values() for r in records.values()]
    summary = dict(
        files=variant["completed"],
        poses_per_product=len(FRAMES),
        material_overrides_per_image=1,
        unchanged_material_bindings=meta["unchanged_bindings"],
        max_hand_gap_delta_mm=max(c["hand_gap_delta_mm"] for c in checks),
        max_pupil_error_mm=max(max(c["pupil_error_mm"].values()) for c in checks),
        max_length_error_mm=max(c["max_length_error_mm"] for c in checks),
        min_changed_band_pixels=min(r["changed_band_pixels"] for rs in samples.values() for r in rs),
        max_changed_upper_stock_pixels=max(
            r["upper_stock_pixels_delta_ge_24"] for rs in samples.values() for r in rs
        ),
    )
    print(f"Checked {variant['completed']} matched poses across two product variants.")
    return dict(
        summary=summary,
        artwork=meta["artwork"],
        display_frames=list(FRAMES),
        source_indices_by_route=routes,
        images=samples,
    )


def verify(output, assets):
    """Read-only. Follow the most complete stage present in an existing workspace."""
    inputs = output / "inputs.json"
    if inputs.exists() and io.read(inputs) != io.inputs(output):
        raise ValueError("Rebuild with matching inputs or use the original recording")
    data = check_metadata(output)
    if not (output / "manifest.json").exists():
        if (output / "frames").exists() or (output / "variant").exists():
            raise ValueError("Missing sequence manifest")
        return
    report = check_frames(output, data)
    if report != io.read(output / "render_checks.json"):
        raise ValueError("Source render verification changed")
    if (output / "variant").exists():
        result = check_variants(output, assets, data)
        if result != io.read(output / "variant" / "proof.json"):
            raise ValueError("Variant verification changed")
