"""Check a staged or published corrected pair, optionally against the pre-calibration films."""

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
import verify
from design import FPS
from revision import DEST, ORIGINAL, PLATES, WORK, fingerprints, original_pair, revision

PUBLISHED = {
    "scene.mp4": "60f3b8553808f54b883f3cdd1ac4a59f711e0e2a6fcd6579b3cd32b6e12335cd",
    "rotation/scene.mp4": "559cf89fa728d8e15569d180970b100abab9526b550a3d8320ce819fedd6a1af",
}


def geometry(clip):
    audit = json.loads((WORK / "audit.json").read_text(encoding="utf-8"))
    summary = audit["summary"]
    assert summary["max_head_box_change_px"] <= 0.05
    assert summary["shelf"]["rays"] == 672 and summary["phone"]["rays"] == 72
    schedule = json.loads((clip.path.parent / "scene.json").read_text(encoding="utf-8"))["labels"]
    expected = set()
    for ms in clip.times_ms():
        zone = next(s["zone"] for s in schedule if s["start_ms"] <= ms < s["end_ms"])
        if zone != "unknown":
            expected.update((ms * FPS // 1000, zone, eye) for eye in ("REye", "LEye"))
    for record in audit["samples"]:
        zone = record["zone"]
        expected.remove((record["frame"], zone, record["eye"]))
        assert record["margin_mm"] > 0 and record["target_error_mm"] <= 0.25
        if zone != "off":
            origin, ray = np.asarray(record["origin"]), np.asarray(record["ray"])
            contact = origin + ray * ((0.015 - origin[1]) / ray[1])
            assert verify.zone_at(clip.layout, *verify.project(*contact)) == zone
    assert not expected and len(audit["samples"]) == 62
    return summary


def compare(original, revised, boxes):
    """Test for unexpected changes to the registered action and camera after separate encodes."""
    assert original.layout == revised.layout and original.times_ms() == revised.times_ms()
    maxima = Counter()
    pairs = zip(verify.video_frames(original), verify.video_frames(revised), boxes, strict=True)
    for i, (before, after, box) in enumerate(pairs):
        assert original.times_ms()[i] == box["t_ms"]
        diff = cv2.absdiff(before, after)
        a, b, c, d = np.rint(np.asarray(box["head"]) * [1280, 720, 1280, 720]).astype(int)
        for key, crop in (
            ("head", diff[b:d, a:c]),
            ("torso", diff[455:695, 80:390]),
            ("shelf", diff[155:580, 720:1100]),
        ):
            maxima[key] = max(maxima[key], float(crop.mean()))
    assert len(boxes) == 40
    assert maxima["head"] < 5 and maxima["torso"] < 5 and maxima["shelf"] < 3, maxima
    return dict(maxima)


def compare_layers(old_frames, boxes, plate_name):
    """Isolate the render change by blending the two foregrounds onto the same shelf."""
    plate = cv2.imread(str(WORK / plate_name)).astype(np.uint16)
    new_frames = WORK / "frames" / revision()

    def composite(path):
        image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if image is None or image.shape != (720, 704, 4):
            raise ValueError(f"Expected a 704 × 720 transparent foreground at {path}")
        rgba = image.astype(np.uint16)
        alpha = rgba[:, :, 3, None]
        mixed = rgba[:, :, :3] * alpha + plate[:, :704] * (255 - alpha)
        return ((mixed + 127) // 255).astype(np.uint8)

    counts, outside = [], []
    for box in boxes:
        name = f"{box['frame']:04d}.png"
        delta = cv2.absdiff(composite(old_frames / name), composite(new_frames / name))
        a, b, c, d = np.rint(np.asarray(box["head"]) * [1280, 720, 1280, 720]).astype(int)
        counts.append(int(np.count_nonzero(delta[b:d, a:c].max(axis=2) > 20)))
        delta[b:d, a:c] = 0
        outside.append(int(delta.max()))
    return {
        "midpoints": len(counts),
        "midpoints_with_head_channel_delta_above_20": sum(value > 0 for value in counts),
        "max_head_pixels_above_20": max(counts),
        "max_channel_delta_outside_head": max(outside),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--published", action="store_true", help="Check the calibrated release in demo/ by video hash"
    )
    parser.add_argument(
        "--original-demo", type=Path, help="Optional archive of both films before pupil calibration"
    )
    parser.add_argument(
        "--original-frames", type=Path, help="Optional directory of matching uncompressed master poses"
    )
    args = parser.parse_args()
    if not (WORK / "audit.json").is_file() or not (WORK / "head_truth.json").is_file():
        parser.error("Run tools/scene/revision.py --check-rig first")
    archive = original_pair(args.original_demo)
    baseline = fingerprints(archive) if archive else None
    if args.published:
        actual = fingerprints(ORIGINAL)
        assert all(actual[key] == value for key, value in PUBLISHED.items()), "Unexpected film release"
        manifest = {"original": baseline, "revised": actual}
        output = WORK / "published_verification.json"
    else:
        if not (WORK / "hashes.json").is_file():
            parser.error("Run tools/scene/revision.py --resume first, or pass --published")
        manifest = json.loads((WORK / "hashes.json").read_text(encoding="utf-8"))
        assert revision() == manifest["foreground_revision"]
        assert fingerprints(DEST) == manifest["revised"]
        if baseline and manifest["original"]:
            assert baseline == manifest["original"]
        output = WORK / "verification.json"
    verify.DEMO = ORIGINAL if args.published else DEST
    revised = [verify.check_layout(rotated) for rotated in (False, True)]
    verify.check_pair(*revised)
    boxes = json.loads((WORK / "head_truth.json").read_text(encoding="utf-8"))
    report = {"geometry": geometry(revised[0]), "hashes": manifest}
    if archive:
        verify.DEMO = archive
        masters = [verify.check_layout(rotated) for rotated in (False, True)]
        for name, digest in manifest["revised"].items():
            if name.endswith(".mp4"):
                assert digest != baseline[name], f"{name} already calibrated in archive"
            elif name.endswith(".webp"):
                assert digest == baseline[name], f"Clean view changed: {name}"
        report["max_midpoint_mae"] = {
            name: compare(old, new, boxes)
            for name, old, new in zip(("original", "rotation"), masters, revised, strict=True)
        }
    else:
        print("No original archive supplied. Skipping the cross-revision comparison.")
    if args.original_frames:
        report["before_encoding"] = {
            plate: compare_layers(args.original_frames, boxes, plate) for plate in PLATES
        }
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
