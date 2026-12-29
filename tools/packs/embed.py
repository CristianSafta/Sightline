"""Private DINOv2 reference embeddings. No gaze decoder or downloaded code."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import time
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".local/grocery"
DATA = OUT / "repo/dataset"
GRID = 18
DIM = GRID * 14
BATCH = 8
PUBLISHER = "fc80ba90f803d79d0383df52c5a4ac5de99ff6fc"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(root, split):
    if split not in {"train", "val", "test"}:
        raise ValueError("Unknown split")
    with (root / f"{split}.txt").open(encoding="utf8") as source:
        rows = [
            (name, int(category), int(family))
            for name, category, family in csv.reader(source)
            if name.startswith(split + "/Packages/")
        ]
    if len(rows) != dict(train=864, val=100, test=781)[split]:
        raise ValueError("Wrong package count")
    seen = set()
    for f, k, _ in rows:
        if not 28 <= k <= 58 or f in seen or ".." in f or "\\" in f or not f.endswith(".jpg"):
            raise ValueError("Check dataset paths")
        seen.add(f)
    return rows


def dino():
    import torch
    import torch.nn.functional as F

    from sightline.gaze.model import MEAN, STD, _block, _norm, _weights
    from sightline.gaze.weights import BACKBONE, model_dir

    torch.set_num_threads(min(4, torch.get_num_threads()))
    torch.use_deterministic_algorithms(True)
    w = _weights(BACKBONE, model_dir())
    positions = w["pos_embed"]
    patch_pos = positions[:, 1:].reshape(1, 37, 37, 768).permute(0, 3, 1, 2)
    small = F.interpolate(patch_pos, scale_factor=(GRID + 0.1) / 37, mode="bicubic", align_corners=False)
    pos = torch.cat((positions[:, :1], small.flatten(2).transpose(1, 2)), dim=1)

    @torch.inference_mode()
    def encode(pictures):
        x = torch.from_numpy(np.stack(pictures)).permute(0, 3, 1, 2).contiguous().float() / 255
        patches = F.conv2d(
            (x - MEAN) / STD, w["patch_embed.proj.weight"], w["patch_embed.proj.bias"], stride=14
        )
        tokens = (
            torch.cat((w["cls_token"].expand(len(x), -1, -1), patches.flatten(2).transpose(1, 2)), dim=1)
            + pos
        )
        for b in range(12):
            tokens = _block(tokens, w, f"blocks.{b}.", heads=12, epsilon=1e-6)
        tokens = _norm(tokens, w, "norm", 1e-6)
        return torch.stack(
            (F.normalize(tokens[:, 0], dim=1), F.normalize(tokens[:, 1:].mean(1), dim=1)), dim=1
        ).numpy()

    return encode


def run(dataset, split, out, encode):
    rows = read(dataset, split)
    cache = out / (split + ".npz")
    if cache.exists():
        raise FileExistsError(cache)
    features = []
    hashes = []
    start = time.perf_counter()
    for i in range(0, len(rows), BATCH):
        images = []
        for f, _, _ in rows[i : i + BATCH]:
            raw = (dataset / f).read_bytes()
            hashes.append(sha(raw))
            with Image.open(io.BytesIO(raw)) as img:
                if img.format != "JPEG" or max(img.size) > 2048:
                    raise ValueError("Unexpected photo")
                images.append(
                    np.asarray(img.convert("RGB").resize((DIM, DIM), Image.Resampling.BICUBIC))
                )
        features.append(encode(images))
        if len(hashes) % 96 == 0:
            print(split, len(hashes), round(time.perf_counter() - start, 2), flush=True)
    out.mkdir(parents=True, exist_ok=True)
    values = np.concatenate(features)
    if values.shape != (len(rows), 2, 768) or not np.isfinite(values).all():
        raise ValueError("Invalid features")
    with cache.open("xb") as f:
        np.savez(f, photos=hashes, features=values, indices=[k for _, k, _ in rows])
    print(split, values.shape, sha(values.tobytes()), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=DATA)
    p.add_argument("--split", choices=("development", "test"), default="development")
    p.add_argument("--output", type=Path, default=OUT / "features")
    args = p.parse_args()
    forward = dino()
    for subset in ("train", "val") if args.split == "development" else ("test",):
        run(args.source, subset, args.output, forward)
