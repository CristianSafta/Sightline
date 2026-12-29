"""Follow-up local comparison. The original frozen DINOv2 and Astra scores stay unchanged."""

from __future__ import annotations

import argparse
import json
from time import perf_counter_ns

import numpy as np
from PIL import Image

from sightline.gaze.weights import Resource
from tools.aisle import local, replay, score
from tools.aisle.cases import OUT, ROOT
from tools.packs.cases import dump, keep, need, normalized, sha
from tools.packs.score import unique

PLAN = "d6fd001f7ef93e854ca64edbc7dc87f5e12a17e7bb3140333f1c93cef422e560"
MODEL = Resource(
    "https://huggingface.co/onnx-community/siglip2-large-patch16-384-ONNX/"
    "resolve/257daa8df5100fdd0add12f4c2187aebf0beb409/onnx/vision_model_fp16.onnx",
    633088421,
    "de6d49c5d92a93c7a40c8497751f3c2a2efb1416cda642ef6d2a5aca54045959",
)
FOLDER = OUT / "siglip2"
METHOD = "siglip2"
ARCHIVE = "36ec469fb24ced20a82c4130e583e688e95edf64f28308761afdf8a0a5e2c080"


def base(root=ROOT):
    score.verify(root)
    need(sha(normalized(root / "docs/aisle-encoder-protocol.md")) == PLAN, "Changed protocol")
    return json.loads((root / "docs/aisle-results.json").read_bytes())


def pixels(image):
    rgb = image.convert("RGB").resize((384, 384), Image.Resampling.BILINEAR)
    x = (np.asarray(rgb, dtype=np.float32) / 255 - 0.5) / 0.5
    return np.ascontiguousarray(x.transpose(2, 0, 1)[None])


def session(path):
    import onnxruntime as ort

    need(ort.__version__ == "1.32.0", "Use ORT 1.32.0 for the recorded environment")
    need(MODEL.verified(path), "Check the pinned model file")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.inter_op_num_threads = 1
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    runner = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])

    def feature(image):
        (y,) = runner.run(["pooler_output"], {"pixel_values": pixels(image)})
        need(y.shape == (1, 1024) and np.isfinite(y).all(), "Invalid feature")
        v = np.asarray(y[0], dtype=np.float64)
        need(np.linalg.norm(v) > 0, "Empty feature")
        return v / np.linalg.norm(v)

    feature(Image.new("RGB", (71, 43), (100, 140, 45)))
    return feature


def extract(deck, folder):
    names = sorted({h for r in deck for h in r["pictures"]})
    need(len(names) == 120, "Unexpected tiles")
    start = perf_counter_ns()
    run = session(FOLDER / MODEL.name)
    ready = perf_counter_ns()
    print("Verified model, session ready", (ready - start) / 1e9, flush=True)
    vectors = {}
    for i, name in enumerate(names, 1):
        path = folder / "tiles" / (name + ".png")
        need(sha(path.read_bytes()) == name, "Incorrect input")
        with Image.open(path) as tile:
            vectors[name] = run(tile)
        if i % 15 == 0:
            print("Embedded", i, "of", len(names), (perf_counter_ns() - ready) / 1e9, flush=True)
    done = perf_counter_ns()
    sims = {r["key"]: local.similarity([vectors[h] for h in r["pictures"]]) for r in deck}
    stop = perf_counter_ns()
    times = dict(init=ready - start, encode=done - ready, match=stop - done)
    return sims, sha(np.stack(list(vectors.values())).tobytes()), times


def compile_report(trial, scores, digest):
    deck = trial["order"]["requests"]
    need(set(scores) == {r["key"] for r in deck}, "Missing or extra scores")
    rows = [dict(row, decisions={}) for row in trial["rows"]]
    for item in deck:
        i = item["index"]
        case = trial["order"]["plan"]["cases"][i]
        value = score.local_value(scores[item["key"]], case["options"])
        value["best"] = score.trial(case, value)
        value["grade"] = value["best"] if value["accept"] else "defer"
        rows[i]["decisions"][item["arm"]] = {METHOD: value}
    return dict(
        schema="sightline-aisle-encoder/1",
        protocol=PLAN,
        original=score.ARCHIVE,
        encoder=MODEL.sha256,
        features=digest,
        scores=scores,
        decisions=[{a: q[METHOD] for a, q in r["decisions"].items()} for r in rows],
        metrics=score.aggregates(rows, (METHOD,))[METHOD],
    )


def verify(root=ROOT):
    payload = normalized(root / "docs/aisle-encoder-results.json")
    need(sha(payload) == ARCHIVE, "Changed encoder results")
    record = json.loads(payload, object_pairs_hook=unique)
    result = compile_report(base(root), record["scores"], record["features"])
    need(payload == dump(result), "Changed encoder calculation")
    return result["metrics"]["totals"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="Compute features from local model")
    parser.add_argument("--download", action="store_true", help="Fetch and verify the 633 MB ONNX file")
    args = parser.parse_args()
    if args.download:
        MODEL.fetch(FOLDER / MODEL.name)
    if args.local:
        source = base()
        deck, _ = replay.restore(replay.OUT)
        scores, digest, timings = extract(deck, replay.OUT)
        data = compile_report(source, scores, digest)
        raw = dump(data)
        keep(FOLDER / "results.json", raw)
        print("Results", sha(raw), "Timing ns", timings)
        print(json.dumps(data["metrics"]["totals"]))
        need(sha(raw) == ARCHIVE, "Floating point results differ from recorded environment")
    elif not args.download:
        print(json.dumps(verify()))
