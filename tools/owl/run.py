"""Optional CPU reader. Use the local pinned checkpoint and unlabeled RGB pairs only."""

from __future__ import annotations

import argparse
import io
import json
import os
import platform
from importlib.metadata import version
from time import perf_counter_ns

from tools.owl.method import (
    CROP,
    CROP_SHA,
    CUTOFF,
    HEIGHT,
    PATCHES,
    PHRASE,
    THREADS,
    WIDTH,
    crop,
    fingerprint,
    fingerprint_sha,
)
from tools.owl.weights import FILES, LOCAL, MODEL, REPOSITORY, REVISION, verify_weights
from tools.soup.cases import REF_SHA, keep, sha
from tools.soup.score import SUBSETS, dump, inputs
from tools.soup.source import CACHE, need


def environment():
    os.environ.update(
        HF_HOME=str(LOCAL / "hf"),
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
        OMP_NUM_THREADS=str(THREADS),
        MKL_NUM_THREADS=str(THREADS),
        OPENBLAS_NUM_THREADS="1",
        TOKENIZERS_PARALLELISM="false",
    )
    import torch

    torch.set_num_threads(THREADS)
    torch.set_num_interop_threads(1)
    return torch


def peak_bytes():
    if platform.system() == "Windows":
        import psutil

        return psutil.Process().memory_info().peak_wset
    import resource

    size = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return size if platform.system() == "Darwin" else 1024 * size


def winner(logits, boxes):
    need(tuple(logits.shape) == (1, PATCHES, 1), "Unexpected number of prompts or tokens")
    need(tuple(boxes.shape) == (1, PATCHES, 4), "Unexpected box map")
    need(logits.isfinite().all().item(), "Non-finite candidates")
    idx = int(logits[0, :, 0].argmax().item())
    return dict(patch=idx, logit=logits[0, idx, 0].item(), box=boxes[0, idx].tolist())


class Reader:
    def __init__(self, torch, reference):
        from PIL import Image
        from transformers import CLIPTokenizer, Owlv2ForObjectDetection, Owlv2Processor
        from transformers.models.owlv2.image_processing_pil_owlv2 import Owlv2ImageProcessorPil

        processor = Owlv2Processor(
            image_processor=Owlv2ImageProcessorPil.from_pretrained(MODEL, local_files_only=True),
            tokenizer=CLIPTokenizer.from_pretrained(MODEL, local_files_only=True),
        )
        self.process = processor.image_processor
        self.text = processor(text=[[PHRASE]], return_tensors="pt")
        self.model = (
            Owlv2ForObjectDetection.from_pretrained(
                MODEL,
                local_files_only=True,
                use_safetensors=True,
                attn_implementation="sdpa",
                dtype=torch.float32,
            )
            .to("cpu")
            .eval()
        )
        need(self.model.device.type == "cpu" and self.model.dtype == torch.float32, "CPU FP32 only")
        exemplar = self.pixels(crop(reference))
        grid, _ = self.model.image_embedder(pixel_values=exemplar)
        self.exemplar, index, _ = self.model.embed_image_query(grid.flatten(1, 2), grid)
        self.exemplar_patch = index.item()

        # Equivalence test uses only the first source RGB, never any scored trial.
        with Image.open(io.BytesIO(reference)) as image:
            pixels = self.pixels(image.convert("RGB"))
        scene, image_logits = self.shared(pixels)
        independent = self.model.image_guided_detection(pixel_values=pixels, query_pixel_values=exemplar)
        torch.testing.assert_close(image_logits, independent.logits, rtol=0, atol=0)
        torch.testing.assert_close(scene.pred_boxes, independent.target_pred_boxes, rtol=0, atol=0)

    def pixels(self, image):
        return self.process(images=image, return_tensors="pt").pixel_values

    def shared(self, pixels):
        scene = self.model(pixel_values=pixels, **self.text)
        # The visual grid and box head are independent of text in OWLv2's dual encoder.
        image_logits, _ = self.model.class_predictor(scene.image_embeds.flatten(1, 2), self.exemplar)
        return scene, image_logits

    def read(self, data):
        from PIL import Image

        start = perf_counter_ns()
        with Image.open(io.BytesIO(data)) as image:
            need(image.size == (WIDTH, HEIGHT), "Source size")
            pixels = self.pixels(image.convert("RGB"))
        scene, image_logits = self.shared(pixels)
        text = winner(scene.logits, scene.pred_boxes)
        image = winner(image_logits, scene.pred_boxes)
        return dict(text=text, image=image, ns=perf_counter_ns() - start)


def run(preflight=False):
    output = LOCAL / "raw.json"
    need(preflight or not output.exists(), "Existing raw observations, use a fresh workspace")
    verify_weights()
    torch = environment()
    path = CACHE / "solo/trial"
    key = json.loads((path / "order.json").read_bytes())[0]
    reference = (path / "images" / key / "1.png").read_bytes()
    with torch.inference_mode():
        start = perf_counter_ns()
        reader = Reader(torch, reference)
        startup = perf_counter_ns() - start
        print("Reference equality passed. Peak bytes", peak_bytes(), flush=True)
        if preflight:
            return
        manifest = fingerprint()
        print("Protocol and code", fingerprint_sha(), flush=True)
        observations = {
            "files": manifest,
            "repository": REPOSITORY,
            "revision": REVISION,
            "weights": FILES["model.safetensors"][1],
            "reference": REF_SHA,
            "crop": list(CROP),
            "crop_rgb": CROP_SHA,
            "exemplar_patch": reader.exemplar_patch,
            "phrase": PHRASE,
            "tokens": reader.text["input_ids"][0].tolist(),
            "cutoff": CUTOFF,
            "platform": platform.system(),
            "versions": {
                "python": platform.python_version(),
                **{
                    name: version(name)
                    for name in (
                        "transformers",
                        "torch",
                        "tokenizers",
                        "safetensors",
                        "numpy",
                        "scipy",
                        "pillow",
                    )
                },
            },
            "device": "cpu",
            "threads": torch.get_num_threads(),
            "setup_ns": startup,
        }
        for subset in SUBSETS:
            rows = observations[subset] = []
            for _, key, _, query in inputs(subset):
                rows.append({"key": key, "query": sha(query), **reader.read(query)})
                need(peak_bytes() <= 5_000_000_000, "Reader exceeded working-set budget")
                if len(rows) % 8 == 0:
                    print(subset, len(rows), "peak bytes", peak_bytes(), flush=True)
        observations["peak_bytes"] = peak_bytes()
        need(manifest == fingerprint(), "Changed implementation during reading")
        data = dump(observations)
        keep(output, data)
        print(output, sha(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preflight", action="store_true", help="Test equivalence on the reference only"
    )
    run(parser.parse_args().preflight)
