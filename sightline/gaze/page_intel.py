"""Optional, single-shopper OpenVINO graph for the exact PaGE Small+ checkpoint."""

import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from sightline.contracts import AnalysisError, Box

from . import intel, page
from .weights import sha256_file

GRAPH = "page-vitsplus-v1"


def _fingerprint(root: Path):
    return {
        "inputs": {name: asset.sha256 for name, asset in page.FILES.items()},
        "graph": {ext: sha256_file(root / f"{GRAPH}.{ext}") for ext in ("xml", "bin")},
    }


def enabled(root: Path) -> bool:
    if os.getenv("SIGHTLINE_PAGE_CPU") == "1":
        return False
    if os.getenv("SIGHTLINE_DEVICE", "").strip().lower() != "intel-gpu":
        return False
    try:
        return json.loads((root / f"{GRAPH}.json").read_text()) == _fingerprint(root)
    except (OSError, ValueError):
        return False


def _export(root: Path):
    import torch

    ov = intel._runtime()
    # A separate CPU instance keeps the normal multi-head implementation untouched.
    estimator = page.Estimator(root)
    net = estimator.network
    if net.use_head_prompt or net.scene_featmap_w != 32 or net.scene_featmap_h != 32:
        raise AnalysisError("Unexpected PaGE architecture.")
    # The reference uses Python lists of variable length and rounds coordinates
    # inside Python. For one head, pass the changing rectangle as a tensor input.
    estimator.reference.split_tensors = lambda values, counts: [values]
    net.get_input_head_maps = lambda boxes: ([torch.zeros(1)], boxes)

    class Graph(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.net = net

        def forward(self, scene, head, rect):
            result = self.net({"images": scene, "head_images": [head], "bboxes": [rect]})
            return result["heatmap"][0][0], result["inout"][0][0]

    inputs = (
        torch.zeros(1, 3, 512, 512),
        torch.zeros(1, 3, 256, 256),
        torch.tensor([[2.0, 3.0, 9.0, 11.0]]),
    )
    with torch.no_grad():
        exported = torch.export.export(Graph().eval(), inputs, strict=False)
        return ov.convert_model(exported)


def install(root: Path):
    if not page.available() or root != page.directory():
        raise AnalysisError("Install PaGE Small+ first.")
    if message := intel._check_driver():
        raise AnalysisError(message)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        target = Path(folder)
        intel._runtime().save_model(_export(root), target / f"{GRAPH}.xml", compress_to_fp16=False)
        (target / f"{GRAPH}.json").write_text(json.dumps(_fingerprint(target)))
        for suffix in ("bin", "xml", "json"):
            name = f"{GRAPH}.{suffix}"
            (target / name).replace(root / name)


def _pixels(image: Image.Image, size: int) -> np.ndarray:
    # Match the released image processor's PIL bilinear interpolation and normalization.
    pixels = np.asarray(image.resize((size, size), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    pixels -= np.array([0.485, 0.456, 0.406], dtype=np.float32)
    pixels /= np.array([0.229, 0.224, 0.225], dtype=np.float32)
    return np.ascontiguousarray(pixels.transpose(2, 0, 1)[None])


def _inputs(rgb: np.ndarray, head: Box):
    scene, crop, box = page.images(rgb, head)
    x1, y1, x2, y2 = (round(v * 32) for v in box)
    return [_pixels(scene, 512), _pixels(crop, 256), np.array([[y1, x1, y2, x2]], dtype=np.float32)]


class IntelEstimator:
    device = "Intel GPU"
    backend = "OpenVINO FP16"

    def __init__(self, root: Path):
        self.runner = (
            intel._runtime()
            .Core()
            .compile_model(
                str(root / f"{GRAPH}.xml"),
                "GPU",
                {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_PRECISION_HINT": "f16"},
            )
        )

    def predict(self, rgb: np.ndarray, head: Box) -> tuple[np.ndarray, float]:
        outputs = self.runner(_inputs(rgb, head))
        return outputs[0], outputs[1].item()


@lru_cache(maxsize=1)
def compiled(root: Path):
    return IntelEstimator(root)
