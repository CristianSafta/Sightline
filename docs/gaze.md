# Local gaze estimation

Sightline pairs a short-lived head track with a specialist model that predicts a likely target in the image. This gives the video model a point of comparison on the same clip, layout and time windows. It does not reproduce Auki's implementation.

## Run it

```sh
uv sync --frozen --extra local --inexact
uv run --no-sync python -m scripts.setup_gaze --self-test --detector
```

Setup downloads about 359 MB of gaze weights and a 44.7 MB head detector to `.local/models`. Omit `--detector` to install the gaze model alone. Then only the optical flow tracker is available for videos. Photos use the marked box directly. Set `SIGHTLINE_MODEL_DIR` to use a different directory. The optional `--self-test` runs one inference on a generated numeric fixture without downloading photos. It checks output dimensions, peak location, peak and mean response, and the in-frame score against the upstream reference. Keep the `local` extra active when starting the server. Inference works offline after installation. The web server never installs dependencies or fetches checkpoints while processing a clip.

Use a fixed camera and one consenting person at a roughly constant distance. On the first frame, draw a close box around their head, including the crown and chin. Keep the shelf and face large enough to see direction changes. A textured background inside the box can hold the tracker in place as the person moves. Use a new clip if a shopper leaves the frame or another person crosses them.

## Optional Intel GPU path

The default is PyTorch FP32 on CPU. On Windows or Linux with a compatible Intel GPU and driver, the optional [OpenVINO](https://docs.openvino.ai/2026/openvino-workflow/model-preparation/convert-model-pytorch.html) path runs the same encoder and decoder in FP16. The offline conversion writes an additional 358 MB of generated model files and a checksum manifest in the weight directory. A cold conversion or first load can take substantially longer than one frame.

```sh
uv sync --frozen --extra intel
uv run --no-sync python -m scripts.setup_gaze --intel-gpu --self-test --detector
```

Set `SIGHTLINE_DEVICE=intel-gpu` before starting the server with the `intel` extra. Use `$env:SIGHTLINE_DEVICE = "intel-gpu"` in PowerShell or `export SIGHTLINE_DEVICE=intel-gpu` in a POSIX shell. OpenVINO telemetry is disabled for both conversion and inference. A missing graph, unsupported GPU or invalid option yields a setup message. Set `SIGHTLINE_DEVICE=cpu` and restart to return to the portable implementation.

Lower precision can shift the winning cell or move a score across a decision threshold. To compare the two paths on the 96 development images from the [benchmark](benchmark.md), run the following commands in order. This check measures agreement between backends. It uses no target labels.

```sh
uv run --extra intel --group bench scripts/benchmark_gaze.py --development
uv run --extra intel --group bench scripts/benchmark_gaze.py --compare-intel
```

On the development photos, the Intel Arc 140V and CPU runs agreed on all 96 decisions for the 2 × 3 grid, including off-bay and withheld answers. They selected the same peak cell in 95 cases. The mean absolute score difference was 0.00088. Median warm inference took 96.6 ms on the GPU and 1,907 ms on the CPU. We ran the two passes at different times with competing workloads, so these numbers cannot establish a speedup. The [held-out accuracy report](benchmark.md) uses CPU predictions only.

When installed, the detector runs on the same device selected for Gaze-LLE. It can take several seconds to compile the first time. The [detector comparison](detection.md) reports throughput and checks agreement on the same images. Each saved run records its execution profile.

## From pixels to a shelf cell

1. With **Head detector**, Tinylens proposes likely heads in each frame. The selected track follows nearby positions and plausible scale changes. A crossing can change the tracked person. Missing or ambiguous matches are withheld. With **Optical flow**, OpenCV finds corners near the center of the marked head. Forward and backward Lucas–Kanade optical flow estimates their displacement between every pair of frames. A robust similarity transform moves the center of a fixed-size box, accounting for small rotations. The tracker rejects large round-trip errors, low support, abrupt shifts and exits. It tries to recover a brief gap against the last good frame for up to 1.5 seconds. After that, the remaining samples stay unclassified.
2. At each analysis window's midpoint, the local model takes the RGB frame and current head box. It normalizes and resizes the frame to 448 × 448, extracts DINOv2 features and marks the corresponding patches on a 32 × 32 grid. The Gaze-LLE decoder yields a 64 × 64 target map and an in-frame score.
3. The candidate point is the center of the strongest cell. The operator score is the peak response multiplied by the in-frame score. Neither the score nor the heatmap is a calibrated probability. Two close peaks can mean a highly ambiguous result even when the largest response is strong.
4. A missing track, a peak on the subject's own head, an in-frame score below 0.5, or an operator score below 0.14 yields `unknown`. The 0.14 operating point is a heuristic. A visible candidate outside the shelf yields `off`. Inside the shelf, a homography maps the image point into the marked shelf plane and assigns a grid cell.
5. A sample describes its whole time window, including a shortened last window. The interface sums window durations. Short glances can fall between samples and transitions can be assigned to an adjacent interval.

The tracker follows texture and motion. It cannot verify identity or guarantee that a clear head box contains visible eyes. The gaze network can use head pose and scene context even when the eyes are occluded. A plausible-looking point may still be wrong. Keep coverage visible, compare against independent reference labels and inspect failures. See [the measured study](benchmark.md) before interpreting fine-grained results.

## Reproducibility and credits

The inference graph uses PyTorch operations in [model.py](../sightline/gaze/model.py). The implementation preserves the DINOv2 patch interpolation offset and layer normalization, uses evaluation-mode residual blocks, and omits training-only operations. It handles one indicated head per frame. Checkpoints are downloaded atomically, checked for size and SHA-256 against [weights.py](../sightline/gaze/weights.py), and loaded with `weights_only=True` on CPU. No remote Python modules or hub entry points run.

We compared all 4,096 heatmap cells and the in-frame score on the first four development images against the [authors' Gaze-LLE graph](https://github.com/fkryan/gazelle/blob/2d78f9f3bd2a5db360354954ec1a4c526ee8ab55/gazelle/model.py) with the [DINOv2 encoder](https://github.com/facebookresearch/dinov2/blob/7764ea0f912e53c92e82eb78a2a1631e92725fc8/dinov2/models/vision_transformer.py) and timm 1.0.12. The reference used the same verified local tensors, CPU FP32, the authors' preprocessing and identical head annotations. All four winning cells matched. The largest absolute difference was below 0.0000006 for the heatmaps and below 0.0000005 for the in-frame scores. This small numerical check guards against errors such as using the wrong interpolation or normalization. The separate benchmark measures errors against the intended targets.

| Component | Source | License |
| --- | --- | --- |
| Tinylens head detector, optional | [D-FINE base, ONNX](https://huggingface.co/tinylens/head-detector-base/tree/811125ada0248e2fd2951efa7814a37c62c42072) | Apache 2.0 per model card |
| Gaze-LLE ViT-B/14 with in-frame classifier | [Ryan et al., CVPR 2025](https://github.com/fkryan/gazelle) · [decoder checkpoint](https://github.com/fkryan/gazelle/releases/download/v1.0.0/gazelle_dinov2_vitb14_inout.pt) | [MIT, © 2024 Fiona Ryan](../sightline/gaze/LICENSE.gazelle) |
| DINOv2 ViT-B/14 | [Meta, DINOv2](https://github.com/facebookresearch/dinov2) · [backbone checkpoint](https://dl.fbaipublicfiles.com/dinov2/dinov2_vitb14/dinov2_vitb14_pretrain.pth) | [Apache 2.0](../sightline/gaze/LICENSE.dinov2) |

The Gaze-LLE authors report training the selected decoder on GazeFollow and fine-tuning on VideoAttentionTarget. Sightline does not retrain those weights. Check both upstream sources and data terms before adapting the experiment to a different setting.
