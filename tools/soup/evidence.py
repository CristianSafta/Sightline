"""Development diagnostic for the public single-can recording."""

from __future__ import annotations

import io
import json
import subprocess
import zipfile

import cv2
import numpy as np

from tools.soup.source import CACHE, CAN, ROOT, SERIES, Segments, need, prefix

SOURCE_PATCH = {"left": 316, "top": 306, "w": 32, "h": 22}


class Film:
    def __init__(self, tag):
        self.tag = tag
        self.n = SERIES[tag][1]
        self.segments = Segments()
        self.z = zipfile.ZipFile(self.segments)
        self.base = prefix(tag)
        self.out = CACHE / tag
        self.out.mkdir(exist_ok=True)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.z.close()
        self.segments.close()

    def content(self, key):
        return self.z.read(self.base + key)

    def image(self, frame, kind="rgb"):
        key = f"{kind}/{frame:06}.png"
        data = self.content(key)
        img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        need(img is not None and img.shape[:2] == (480, 640), "Incorrect frame dimensions")
        return img

    def pose(self, i):
        return np.loadtxt(io.BytesIO(self.content(f"annotated_poses/{CAN}/{i:06}.txt"))).reshape(4, 4)

    def intrinsics(self):
        return np.loadtxt(io.BytesIO(self.content("cam_K.txt"))).reshape(3, 3)

    def flags(self):
        def load(path):
            vec = np.load(io.BytesIO(self.content(path)), allow_pickle=False)
            need(vec.size == self.n and np.isin(vec, [0, 1]).all(), "Incorrect visibility flags")
            return vec.ravel().astype(bool)

        return load(f"is_obj_in_image_labels/{CAN}/is_obj_in_image.npy"), load(
            f"is_mask_visible/{CAN}/is_mask_visible.npy"
        )

    def motion(self, patch):
        a = self.intrinsics()
        poses = np.stack([self.pose(i) for i in range(self.n)])
        rel = poses @ np.linalg.inv(poses[0])
        x, y = patch["left"] + patch["w"] // 2, patch["top"] + patch["h"] // 2
        z = self.image(0, "depth")[y - 2 : y + 3, x - 2 : x + 3]
        ok = z[(z > 0) & (z < 10000)]
        need(ok.size >= 5, "Initial depth missing")
        point = np.r_[np.linalg.solve(a, [x, y, 1]) * np.median(ok) * 0.001, 1.0]
        moved = (rel @ point)[:, :3]
        projected = moved @ a.T
        need((projected[:, 2] > 0).all(), "Behind camera")
        projected = projected[:, :2] / projected[:, 2:]
        angle = np.rad2deg(
            np.arccos(np.clip((np.trace(rel[:, :3, :3], axis1=1, axis2=2) - 1) / 2, -1, 1))
        )
        return poses, angle, projected, moved[:, 2]

    def measure(self, patch):
        rgb = self.out / "small.rgb"
        with rgb.open("wb") as dest:
            for i in range(self.n):
                image = cv2.resize(self.image(i), (320, 240), interpolation=cv2.INTER_AREA)
                dest.write(cv2.cvtColor(image, cv2.COLOR_BGR2RGB).tobytes())
        cmd = ["node", str(ROOT / "tools/soup/track.mjs"), json.dumps(patch), str(rgb)]
        result = json.loads(subprocess.check_output(cmd, timeout=240))
        need(len(result["samples"]) == self.n, "Frame count")
        return result


def first_look():
    cv2.setNumThreads(1)
    with Film("solo") as f:
        poses, angle, projected, z = f.motion(SOURCE_PATCH)
        inpic, mask = f.flags()
        print(
            f.n,
            f.intrinsics(),
            poses[0],
            z[0],
            inpic.sum(),
            mask.sum(),
            (inpic & mask).sum(),
            flush=True,
        )
        output = f.measure(SOURCE_PATCH)
        (f.out / "tracker.json").write_text(json.dumps(output), encoding="utf8")
        samples = output["samples"]
        prediction = np.array(
            [[s["x"] * 640, s["y"] * 480] if s["status"] == "observed" else [-1, -1] for s in samples]
        )
        known = prediction[:, 0] >= 0
        hit = np.zeros(f.n, bool)
        valid = np.zeros(f.n, bool)
        for i, ((x, y), (u, v)) in enumerate(zip(prediction, projected, strict=True)):
            m = f.image(i, "masks/" + CAN)
            if known[i]:
                hit[i] = m[int(y), int(x)] > 0
            u, v = round(u), round(v)
            valid[i] = (
                inpic[i]
                and mask[i]
                and 2 <= u < 638
                and 2 <= v < 478
                and np.all(m[v - 2 : v + 3, u - 2 : u + 3] > 0)
            )
        print("point in mask before depth", valid.sum())
        for i in np.flatnonzero(valid):
            u, v = np.rint(projected[i]).astype(int)
            a = f.image(i, "depth")[v - 2 : v + 3, u - 2 : u + 3]
            ok = a[(a > 0) & (a < 10000)]
            valid[i] = ok.size >= 5 and abs(np.median(ok) * 0.001 - z[i]) < 0.012
        obj = inpic & mask
        err = np.linalg.norm(prediction - projected, axis=1)
        print(
            "observations",
            known.sum(),
            "reports under cover",
            (known & ~obj).sum(),
            "land on mask",
            (known & obj & hit).sum(),
            "wrong",
            (known & obj & ~hit).sum(),
        )
        print(
            "surface",
            valid.sum(),
            "reported",
            (valid & known).sum(),
            "within 8px",
            (valid & known & (err < 8)).sum(),
        )
        print("selection", output["selected"], "rotation", np.percentile(angle, [0, 10, 50, 90, 100]))
        print("visible intervals", np.flatnonzero(np.diff(np.r_[False, obj, False])))
        print("tracker", np.flatnonzero(np.diff(np.r_[False, known, False]))[:40])
        np.savez(
            f.out / "poses.npz",
            poses=poses,
            angle=angle,
            projection=projected,
            z=z,
            inpic=inpic,
            mask=mask,
            tracker=prediction,
            hit=hit,
            valid=valid,
            err=err,
        )
        print("finished")


if __name__ == "__main__":
    first_look()
