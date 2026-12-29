"""Optional Intel GPU inference. Graph conversion only runs in the setup CLI."""

from __future__ import annotations

import importlib.util
import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from sightline.contracts import AnalysisError, Box

from .weights import BACKBONE, DECODER, model_dir, sha256_file, weights_ready

GRAPH = "gazelle-v1"
SETUP = "Run uv run --extra intel scripts/setup_gaze.py --intel-gpu."
NO_GPU = "No Intel GPU detected by OpenVINO. Check the driver or set SIGHTLINE_DEVICE=cpu."


def _runtime():
    # Set before importing OpenVINO, including its offline conversion code.
    os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"
    import openvino

    return openvino


@lru_cache(maxsize=1)
def _check_driver() -> str | None:
    try:
        if "GPU" not in _runtime().Core().available_devices:
            return NO_GPU
    except (ImportError, OSError, RuntimeError):
        return NO_GPU
    return None


def _fingerprint(directory: Path) -> dict:
    return {
        "encoder": BACKBONE.sha256,
        "decoder": DECODER.sha256,
        "xml": sha256_file(directory / f"{GRAPH}.xml"),
        "bin": sha256_file(directory / f"{GRAPH}.bin"),
    }


def _verified(directory: Path) -> bool:
    try:
        manifest = (directory / f"{GRAPH}.json").read_text(encoding="utf-8")
        return json.loads(manifest) == _fingerprint(directory)
    except (OSError, ValueError):
        return False


def setup_error() -> str | None:
    if importlib.util.find_spec("openvino") is None or not weights_ready():
        return SETUP
    return _check_driver() or (None if _verified(model_dir()) else SETUP)


def install(directory: Path) -> None:
    """Export the local, trusted tensors to a static, two-input inference graph."""
    if importlib.util.find_spec("openvino") is None:
        raise AnalysisError("The optional Intel runtime is missing. " + SETUP)
    if error := _check_driver():
        raise AnalysisError(error)
    if _verified(directory):
        return

    import torch

    from .model import GRID, IMAGE_SIZE, GazeModel

    ov = _runtime()
    torch.set_num_threads(min(4, torch.get_num_threads()))
    model = GazeModel(directory)

    class Graph(torch.nn.Module):
        def forward(self, image, mask):
            return model._decode(model._encode(image), mask)

    samples = (torch.zeros(1, 3, IMAGE_SIZE, IMAGE_SIZE), torch.zeros(1, 1, GRID, GRID))
    exported = torch.export.export(Graph().eval(), samples, strict=False)
    graph = ov.convert_model(exported)
    # The manifest is written last, so interrupted updates cannot appear ready.
    with tempfile.TemporaryDirectory(dir=directory) as folder:
        temporary = Path(folder)
        ov.save_model(graph, temporary / f"{GRAPH}.xml", compress_to_fp16=False)
        (temporary / f"{GRAPH}.json").write_text(json.dumps(_fingerprint(temporary)), encoding="utf-8")
        for suffix in ("bin", "xml", "json"):
            name = f"{GRAPH}.{suffix}"
            (temporary / name).replace(directory / name)


class _IntelModel:
    device = "Intel GPU"
    backend = "OpenVINO FP16"

    def __init__(self, directory: Path):
        import torch

        torch.set_num_threads(min(2, torch.get_num_threads()))
        try:
            self.runner = (
                _runtime()
                .Core()
                .compile_model(
                    str(directory / f"{GRAPH}.xml"),
                    "GPU",
                    {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_PRECISION_HINT": "f16"},
                )
            )
        except (RuntimeError, OSError) as exc:
            raise AnalysisError("The Intel GPU could not load the model. " + SETUP) from exc

    def predict(self, rgb: np.ndarray, head: Box) -> tuple[np.ndarray, float]:
        from .model import _head_mask, _preprocess

        image = _preprocess(rgb)
        mask = _head_mask(head)
        outputs = self.runner([image.numpy(), mask.numpy()])
        return outputs[0], outputs[1].item()


@lru_cache(maxsize=1)
def _compiled(directory: Path) -> _IntelModel:
    return _IntelModel(directory)


def get_gpu_model() -> _IntelModel:
    if error := setup_error():
        raise AnalysisError(error)
    return _compiled(model_dir())
