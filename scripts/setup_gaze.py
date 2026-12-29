"""Install and verify the local gaze estimator in the configured cache directory."""

import argparse
import importlib.util
import sys
from pathlib import Path

import httpx

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sightline.contracts import AnalysisError
from sightline.gaze.weights import BACKBONE, DECODER, model_dir, weights_ready


def self_test(model) -> None:
    """Exercise image/box handling with a public, reproducible numeric fixture."""
    import numpy as np

    y, x = np.mgrid[:96, :160]
    checker = (x // 20 + y // 12) % 2 * 200 + 27
    rgb = np.stack([(3 * x + 2 * y) % 256, (2 * x + 17 * (y // 12)) % 256, checker], axis=-1)
    heat, inside = model.predict(rgb.astype(np.uint8), (0.14, 0.27, 0.38, 0.69))
    if heat.shape != (64, 64) or not np.isfinite(heat).all() or not 0 <= inside <= 1:
        raise AnalysisError("The local inference self-test returned an invalid output.")
    # Frozen values from the upstream Gaze-LLE and DINOv2 modules, CPU FP32.
    # Allow small differences between kernels, especially on the FP16 GPU path.
    observed = [float(heat.max()), float(heat.mean()), inside]
    expected = [0.155871, 0.020351, 0.535658]
    peak_y, peak_x = np.unravel_index(heat.argmax(), heat.shape)
    if (
        not np.allclose(observed, expected, rtol=0.03, atol=0.0003)
        or max(abs(peak_x - 25), abs(peak_y - 29)) > 1
    ):
        raise AnalysisError(
            "Local inference differs from the reference. Check dependencies and weights."
        )
    print(f"Inference self-test passed on {model.device} ({model.backend}).")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--self-test", action="store_true", help="Run one local inference on a numeric fixture"
    )
    parser.add_argument(
        "--intel-gpu", action="store_true", help="Also export and verify the Intel GPU graph"
    )
    parser.add_argument(
        "--detector", action="store_true", help="Also install the optional local head detector"
    )
    args = parser.parse_args()
    if importlib.util.find_spec("torch") is None:
        parser.error("The local estimator needs PyTorch. Install it with uv sync --extra local.")
    destination = model_dir()
    for item in (BACKBONE, DECODER):
        print(f"Checking {item.name} ({item.length / 1e6:.1f} MB)", flush=True)
        try:
            item.fetch(destination / item.name)
        except (httpx.HTTPError, OSError, ValueError) as exc:
            raise SystemExit(
                f"Could not install {item.name} ({type(exc).__name__}). "
                "Check network access, available space and the model directory."
            ) from exc
        print(f"  verified {item.sha256[:12]}")
    if not weights_ready():
        raise SystemExit("Weights ready. Install the local extra with uv sync --extra local.")
    print(f"CPU weights ready in {destination}")
    if args.detector:
        from sightline.gaze import detector

        if importlib.util.find_spec("onnxruntime") is None:
            parser.error("Install the local or intel extra to use the detector.")
        try:
            detector.MODEL.fetch(destination / detector.FILENAME)
            if args.self_test:
                import numpy as np

                proposals = detector.get_detector("intel-gpu" if args.intel_gpu else "cpu").predict(
                    np.zeros((360, 640, 3), np.uint8)
                )
                if proposals:
                    raise AnalysisError("Unexpected detection on an empty frame.")
            print("Local head detector verified.")
        except (httpx.HTTPError, OSError, ValueError, AnalysisError) as exc:
            raise SystemExit(
                "Could not prepare the optional head detector. Check the connection and setup."
            ) from exc
    if args.intel_gpu:
        from sightline.gaze import intel

        print("Preparing the Intel GPU graph. The first conversion can take a minute.", flush=True)
        try:
            intel.install(destination)
            model = intel.get_gpu_model()
            if args.self_test:
                self_test(model)
        except AnalysisError as exc:
            raise SystemExit(str(exc)) from exc
        print("Intel GPU ready. Set SIGHTLINE_DEVICE=intel-gpu before starting the server.")
    elif args.self_test:
        from sightline.gaze.model import get_model

        try:
            self_test(get_model())
        except AnalysisError as exc:
            raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
