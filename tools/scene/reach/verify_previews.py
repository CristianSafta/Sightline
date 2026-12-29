"""Inspect already rendered PNG data without changing any image or running models."""

import hashlib
import json
import os
from pathlib import Path

for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"

import cv2  # noqa: E402
import numpy as np  # noqa: E402

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)
LAB = Path(__file__).resolve().parents[3] / ".local" / "reach-render"
PLATE = LAB.parent / "art" / "plate.png"
PLATE_HASH = "bad6d905d188bed29fced692afbb085ac60923aa68e0bf2e46c49250f7c02dba"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def rgb(path):
    pixels = cv2.imread(str(path))
    check(pixels is not None and pixels.shape == (720, 1280, 3), str(path))
    return pixels


def delta_stats(diff):
    return dict(
        channel_mean=float(diff.mean()),
        channel_max=int(diff.max()),
        changed_pixels_over_20=int(np.count_nonzero(diff.max(axis=2) > 20)),
    )


def main():
    check(digest(PLATE) == PLATE_HASH, "Changed plate")
    observations = json.loads((LAB / "measurements.json").read_text(encoding="utf-8"))
    master = rgb(PLATE)
    baseline = {}
    hashes = {}
    rows = {}
    for pose in observations["poses"]:
        head, arm = pose["pose"], pose["arm"]
        name = f"{head}_{arm}.png"
        preview = rgb(LAB / name)
        alpha = cv2.imread(str(LAB / "scratch" / name), cv2.IMREAD_UNCHANGED)
        check(alpha is not None and alpha.shape == (720, 704, 4), name)
        a = alpha[:, :, 3]
        check(not np.any(a[:, -1]), name + " touches the foreground crop")
        check(np.array_equal(master[:, 704:], preview[:, 704:]), name + " changed the clean background")
        check(
            np.array_equal(master[:, :704][a == 0], preview[:, :704][a == 0]),
            name + " changed the transparent region",
        )
        x, y = np.rint(pose["index_tip_px"]).astype(int)
        check(
            a[y - 4 : y + 5, x - 4 : x + 5].max() > 128,
            name + " index is outside the rendered silhouette",
        )
        if arm == "rest":
            baseline[head] = preview
        diff = cv2.absdiff(preview, baseline[head])
        x0, y0, x1, y1 = np.rint(np.asarray(pose["head_box_uv"]) * [1280, 720, 1280, 720]).astype(int)
        u, v = np.rint(pose["rays"]["REye"]["pupil_px"]).astype(int)
        rows[name] = dict(
            head_vs_same_pose_rest=delta_stats(diff[y0:y1, x0:x1]),
            near_eye_32x24_vs_rest=delta_stats(diff[v - 12 : v + 12, u - 16 : u + 16]),
            full_image_changed_pixels=int(np.count_nonzero(diff.max(axis=2))),
        )
        hashes[name] = digest(LAB / name)
    check(len(set(hashes.values())) == 6, "Expected six distinct paired conditions")
    report = dict(
        plate_sha256=PLATE_HASH,
        preview_sha256=hashes,
        measurements_sha256=digest(LAB / "measurements.json"),
        background="Every fully transparent foreground pixel and all x >= 704 match the master shelf.",
        appearance="Absolute channel differences on 0–255 RGB. The head rectangle includes background. Differences can arise from occlusion, shading, sampling or denoising.",
        visibility=rows,
    )
    (LAB / "previews.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
