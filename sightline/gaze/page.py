"""Offline PaGE Small+ inference. Only the explicit installer accesses Hugging Face."""

import argparse
import hashlib
import importlib.util
import json
from functools import lru_cache
from pathlib import Path
from types import ModuleType

import numpy as np
from PIL import Image

from sightline.contracts import AnalysisError, Box

from .weights import Resource, model_dir

MODEL = "PaGE"
VERSION = "ViT-S+ Distill 6f4a84a / DINOv3 / tinylens-dfine / visit-v1"
ROOT = "https://huggingface.co/Octopus1/page-vitsplus/resolve/6f4a84a99d7be270bb1c72282e3c87d79cb744b1/"
CODE = Resource(
    "https://huggingface.co/Octopus1/PaGE/resolve/7147c67c440a110f050eb1017de50c7a1925c496/modeling_page.py",
    63005,
    "5f21eb9a4f2ff10400b8819e21acd6b3503533dcb4d01e954acedc3566af43f2",
)
FILES = {
    "reference.py": CODE,
    "config.json": Resource(
        ROOT + "config.json", 1156, "4f986f29055bc79cc81d9808638d99c4dae75a0b292ef92fcfff15b3fe939a80"
    ),
    "preprocessor_config.json": Resource(
        ROOT + "preprocessor_config.json",
        352,
        "cc3b4ef996112db057a7762ee8a4df58f0e309d009cf9ab55ef14ca4ad421d51",
    ),
    "LICENSE": Resource(
        ROOT + "LICENSE", 1069, "6a2b16387544bf9daf6b231d7a946583e109cc0d4d2cf0e164c2a10cea8f3300"
    ),
    "DINOv3_LICENSE.md": Resource(
        ROOT + "DINOv3_LICENSE.md",
        7503,
        "1e22708c509c2253ebf44f54a080e8c60708f59037288635cd5d5220fe87c418",
    ),
    "model.safetensors": Resource(
        ROOT + "model.safetensors",
        292790932,
        "00e94e6e7f5cc7ee78b1d002318ee8658d33d5f24ecb249027e01b8d94d05d16",
    ),
}


def directory() -> Path:
    return model_dir() / "page-vitsplus"


def installed() -> bool:
    return all(
        importlib.util.find_spec(dep)
        for dep in ("torch", "torchvision", "timm", "transformers", "safetensors")
    )


def available() -> bool:
    root = directory()
    return installed() and all(r.verified(root / name) for name, r in FILES.items())


def _implementation(root: Path):
    # Execute only the exact pinned upstream implementation. Bypass import caches,
    # unverified bytecode, trust_remote_code, and the Hub's auto-update behavior.
    source = (root / "reference.py").read_bytes()
    if hashlib.sha256(source).hexdigest() != CODE.sha256:
        raise AnalysisError("The local PaGE implementation failed verification.")
    module = ModuleType("sightline_page_vitsplus")
    exec(compile(source, "modeling_page.py", "exec"), module.__dict__)
    return module


def images(rgb: np.ndarray, head: Box):
    scene = Image.fromarray(rgb)
    w, h = scene.size
    x1, y1, x2, y2 = map(float, head)
    if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
        raise AnalysisError("The PaGE head region is outside the image.")
    crop = scene.crop((x1 * w, y1 * h, x2 * w, y2 * h))
    if min(crop.size) < 1:
        raise AnalysisError("The PaGE head region is empty.")
    return scene, crop, (x1, y1, x2, y2)


class Estimator:
    device = "CPU"
    backend = "PyTorch FP32"

    def __init__(self, root: Path):
        import torch
        from safetensors.torch import load_file

        torch.set_num_threads(min(4, torch.get_num_threads()))
        self.reference = ref = _implementation(root)
        config = ref.PaGEConfig(**json.loads((root / "config.json").read_text()))
        self.processor = ref.PaGEImageProcessor(
            **json.loads((root / "preprocessor_config.json").read_text())
        )
        self.network = ref.PaGEModel(config)
        # Strict loading invokes the authors' DINOv3 key remapping and refuses
        # missing layers instead of silently leaving random parameters in use.
        self.network.load_state_dict(load_file(str(root / "model.safetensors")), strict=True)
        self.network.eval()

    def predict(self, rgb: np.ndarray, head: Box) -> tuple[np.ndarray, float]:
        import torch

        scene, crop, box = images(rgb, head)
        with torch.inference_mode():
            inputs = self.processor.preprocess(scene, head_crops=[crop], bboxes=[[box]])
            output = self.network(inputs)
            return output["heatmap"][0][0].cpu().numpy(), float(output["inout"][0][0])


@lru_cache(maxsize=1)
def _cached(root: Path) -> Estimator:
    return Estimator(root)


def load():
    from . import page_intel

    if not available():
        raise AnalysisError("Install the verified PaGE model and its optional dependencies.")
    try:
        if page_intel.enabled(directory()):
            return page_intel.compiled(directory())
        return _cached(directory())
    except (ImportError, RuntimeError, OSError, ValueError, TypeError) as exc:
        raise AnalysisError(
            "PaGE could not start. Check the PaGE dependencies and model files."
        ) from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--install", action="store_true", help="Download and verify PaGE Small+ and its licenses."
    )
    parser.add_argument(
        "--intel-gpu", action="store_true", help="Export a local OpenVINO graph for Intel GPU inference."
    )
    args = parser.parse_args()
    if args.install:
        from . import detector

        if not installed():
            parser.error("First run uv sync --inexact --extra page")
        for name, r in FILES.items():
            r.fetch(directory() / name)
        detector.MODEL.fetch(model_dir() / detector.FILENAME)
        if not args.intel_gpu:
            load()
    if args.intel_gpu:
        from . import page_intel

        page_intel.install(directory())
    print("PaGE Small+ verified" if available() else "PaGE Small+ unavailable")


if __name__ == "__main__":
    main()
