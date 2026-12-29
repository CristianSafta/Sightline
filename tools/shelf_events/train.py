"""Fit one additional withdrawal forest to the eight development recordings."""

import argparse
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import cv2

from tools.merl.prepare import BASE, open_data, require, save, sha
from tools.merl.stream_train import DEVELOPMENT, MODEL_SHA256, extract, train
from tools.merl.windows import Action, chains

HOME = BASE / "shelf-events"
TRAIN = HOME / "fit"
EXPECTED = "4d7343e8cbb06cc3f0540c28b326ead04661badba7494530bb97d81396f62e18"
GAP = 43


def fit():
    examples = []
    gaps = []
    for p, labels in open_data(BASE, subjects=DEVELOPMENT):
        examples.append(extract(BASE / f"{p}_1_crop.mp4", labels[1]))
        events = sorted(Action(a, b, k) for k, group in enumerate(labels, 1) for a, b in group.tolist())
        for target in chains(events, Counter()):
            r, w = target.reach, target.withdraw
            gaps.append((w.start + w.end) // 2 - (r.start + r.end) // 2)
    require(len(examples) == 8 and len(gaps) == 38, "Unexpected development population")
    forest = train(examples)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "model.xml"
        forest.save(str(path))
        model = path.read_bytes()
    return model, dict(
        sessions=len(examples),
        gestures=len(gaps),
        gap=int(median(gaps) + 0.5),
        forward=MODEL_SHA256,
        withdrawal=sha(model),
    )


def validate():
    import json

    info = json.loads((TRAIN / "development.json").read_bytes())
    path = TRAIN / "model.xml"
    require(
        sha(path.read_bytes()) == EXPECTED == info["withdrawal"] and info["gap"] == GAP,
        "Different comparison fit",
    )
    return path, GAP


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    data, info = fit()
    print(info)
    if args.prepare:
        TRAIN.mkdir(parents=True, exist_ok=True)
        model = TRAIN / "model.xml"
        if not model.is_file():
            with model.open("xb") as out:
                out.write(data)
        require(model.read_bytes() == data, "Refuse to overwrite a different model")
        save(TRAIN / "development.json", info)
    require(info["withdrawal"] == EXPECTED and info["gap"] == GAP, "Unexpected training result")


if __name__ == "__main__":
    main()
