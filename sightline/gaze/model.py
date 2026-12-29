"""Inference-only DINOv2 ViT-B/14 + Gaze-LLE for one indicated head.

Runs the published tensors directly with PyTorch operations. The model graph is
fixed locally, without dynamic hub imports or a second copy of the backbone.
See docs/gaze.md for upstream credits, training data and limitations.
"""

from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import Tensor

from sightline.contracts import AnalysisError, Box

from .weights import BACKBONE, DECODER, Resource, model_dir

State = dict[str, Tensor]
GRID = 32
IMAGE_SIZE = GRID * 14
MEAN = torch.tensor([0.485, 0.456, 0.406])[:, None, None]
STD = torch.tensor([0.229, 0.224, 0.225])[:, None, None]


def _weights(resource: Resource, directory: Path) -> State:
    file = directory / resource.name
    if not resource.verified(file):
        raise AnalysisError("Local model files are missing or damaged. Run scripts/setup_gaze.py.")
    return torch.load(file, map_location="cpu", weights_only=True)


def _linear(x: Tensor, state: State, name: str) -> Tensor:
    return F.linear(x, state[name + ".weight"], state.get(name + ".bias"))


def _norm(x: Tensor, state: State, name: str, epsilon: float) -> Tensor:
    return F.layer_norm(x, (x.shape[-1],), state[name + ".weight"], state[name + ".bias"], epsilon)


def _block(x: Tensor, w: State, prefix: str, heads: int, epsilon: float) -> Tensor:
    """Pre-norm transformer block. Only DINOv2 uses learnable residual scales."""
    batch, tokens, dim = x.shape
    y = _norm(x, w, prefix + "norm1", epsilon)
    qkv = _linear(y, w, prefix + "attn.qkv").view(batch, tokens, 3, heads, dim // heads)
    q, k, v = qkv.permute(2, 0, 3, 1, 4).unbind()
    y = F.scaled_dot_product_attention(q, k, v).transpose(1, 2).reshape_as(x)
    x = x + _linear(y, w, prefix + "attn.proj") * w.get(prefix + "ls1.gamma", 1.0)
    y = _norm(x, w, prefix + "norm2", epsilon)
    y = F.gelu(_linear(y, w, prefix + "mlp.fc1"))
    return x + _linear(y, w, prefix + "mlp.fc2") * w.get(prefix + "ls2.gamma", 1.0)


def _positions(positions: Tensor) -> Tensor:
    # DINOv2's original non-register checkpoint uses a 37x37 patch grid and a
    # 0.1 offset in the scale factor. Using size=(32,32) shifts the activations.
    patches = positions[:, 1:].reshape(1, 37, 37, 768).permute(0, 3, 1, 2)
    grid = F.interpolate(patches, scale_factor=(GRID + 0.1) / 37, mode="bicubic", align_corners=False)
    return torch.cat((positions[:, :1], grid.flatten(2).transpose(1, 2)), dim=1)


def _preprocess(rgb: np.ndarray) -> Tensor:
    """Match the reference transform (normalize, then antialiased resize)."""
    x = torch.from_numpy(np.ascontiguousarray(rgb)).permute(2, 0, 1).float() / 255.0
    x = ((x - MEAN) / STD).unsqueeze(0)
    return F.interpolate(x, size=IMAGE_SIZE, mode="bilinear", align_corners=False, antialias=True)


def _head_mask(box: Box) -> Tensor:
    x1, y1, x2, y2 = (round(coord * GRID) for coord in box)
    mask = torch.zeros(1, 1, GRID, GRID)
    # Very small valid boxes can collapse on rounding. Keep at least one token.
    mask[:, :, y1 : max(y1 + 1, y2), x1 : max(x1 + 1, x2)] = 1
    return mask


class GazeModel:
    device = "CPU"
    backend = "PyTorch FP32"

    def __init__(self, directory: Path):
        self.encoder = _weights(BACKBONE, directory)
        self.decoder = _weights(DECODER, directory)
        self.positions = _positions(self.encoder["pos_embed"])

    def _encode(self, image: Tensor) -> Tensor:
        w = self.encoder
        patches = F.conv2d(image, w["patch_embed.proj.weight"], w["patch_embed.proj.bias"], stride=14)
        x = torch.cat((w["cls_token"], patches.flatten(2).transpose(1, 2)), dim=1)
        x = x + self.positions
        for i in range(12):
            x = _block(x, w, f"blocks.{i}.", heads=12, epsilon=1e-6)
        x = _norm(x, w, "norm", 1e-6)
        return x[:, 1:].transpose(1, 2).reshape(1, 768, GRID, GRID)

    def _decode(self, encoded: Tensor, head_mask: Tensor) -> tuple[Tensor, Tensor]:
        w = self.decoder
        grid = F.conv2d(encoded, w["linear.weight"], w["linear.bias"]) + w["pos_embed"]
        grid = grid + head_mask * w["head_token.weight"][:, :, None, None]
        x = torch.cat((w["inout_token.weight"][None], grid.flatten(2).transpose(1, 2)), dim=1)
        for i in range(3):
            x = _block(x, w, f"transformer.{i}.", heads=8, epsilon=1e-5)
        hidden = F.relu(_linear(x[:, 0], w, "inout_head.0"))
        inside = _linear(hidden, w, "inout_head.3").sigmoid()
        image = x[:, 1:].transpose(1, 2).reshape_as(grid)
        image = F.conv_transpose2d(image, w["heatmap_head.0.weight"], w["heatmap_head.0.bias"], stride=2)
        heat = F.conv2d(image, w["heatmap_head.1.weight"]).sigmoid()
        return heat[0, 0], inside

    @torch.inference_mode()
    def predict(self, rgb: np.ndarray, head: Box) -> tuple[np.ndarray, float]:
        heat, inside = self._decode(self._encode(_preprocess(rgb)), _head_mask(head))
        return heat.numpy(), inside.item()


@lru_cache(maxsize=1)
def _model(directory: Path) -> GazeModel:
    # A single inference worker shares the machine with video decoding and the UI.
    torch.set_num_threads(min(4, torch.get_num_threads()))
    return GazeModel(directory)


def get_model() -> GazeModel:
    return _model(model_dir())
