"""Generate the four fixed shelf-corner marks. Never encode any study data."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CARDS = ("TL", "TR", "BR", "BL")


def pattern(mark: str):
    if mark not in CARDS:
        raise ValueError("Unknown shelf mark.")
    options = cv2.QRCodeEncoder_Params()
    options.version = 1
    options.correction_level = cv2.QRCodeEncoder_CORRECT_LEVEL_H
    bits = cv2.QRCodeEncoder_create(options).encode("SL1:" + mark)
    # OpenCV 4.14 adds a two-module border. Keep exactly four modules per side.
    first, last = min(np.where(bits == 0)[0]), max(np.where(bits == 0)[0])
    if last - first != 20 or bits.shape[0] != bits.shape[1]:
        raise ValueError("A version 1 QR symbol must be 21 modules wide.")
    return np.pad(bits[first : last + 1, first : last + 1], 4, constant_values=255)


def generate():
    folder = ROOT / ".local" / "marker-input"
    folder.mkdir(parents=True, exist_ok=True)
    detector = cv2.QRCodeDetector()
    for mark in CARDS:
        full = np.repeat(np.repeat(pattern(mark), 24, axis=0), 24, axis=1)
        answer, *_ = detector.detectAndDecode(full)
        if answer != "SL1:" + mark or not cv2.imwrite(str(folder / (mark + ".png")), full):
            raise RuntimeError("Failed to prepare " + mark)
    return folder


def trials():
    folder = ROOT / ".local" / "card-trials"
    folder.mkdir(parents=True, exist_ok=True)
    manifest = []

    def store(name, source, expected):
        frame = cv2.cvtColor(source, cv2.COLOR_BGR2GRAY)
        file = name + ".gray"
        (folder / file).write_bytes(frame.tobytes())
        manifest.append(
            dict(name=name, width=frame.shape[1], height=frame.shape[0], file=file, expectation=expected)
        )

    base = cv2.imread(str(ROOT / "demo" / "registration" / "setup.png"))
    if base is None or base.shape != (720, 1280, 3):
        raise ValueError("Need the original setup render.")
    for w in (1280, 960, 640, 480):
        rgb = cv2.resize(base, (w, w * 9 // 16), interpolation=cv2.INTER_AREA)
        store(f"{w}-lossless", rgb, "complete")
        for quality in (90, 60):
            ok, data = cv2.imencode(".jpg", rgb, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if not ok:
                raise ValueError("JPEG encode failed.")
            store(f"{w}-jpeg{quality}", cv2.imdecode(data, cv2.IMREAD_COLOR), "complete")
    clean = cv2.imread(str(ROOT / "demo" / "empty.webp"))
    if clean is None or clean.shape != base.shape:
        raise ValueError("Need the matching clean bay.")
    store("no-tags", clean, "missing")
    # Source coordinates are used here only to simulate loss or duplication.
    patches = [(368, 54, 470, 186), (1107, 62, 1267, 223), (1077, 548, 1238, 720), (371, 434, 485, 571)]
    for tag, (x, y, u, v) in zip(CARDS, patches, strict=True):
        erased = base.copy()
        erased[y:v, x:u] = clean[y:v, x:u]
        store("omit-" + tag, erased, "missing")
        cv2.imwrite(str(folder / ("omit-" + tag + ".png")), erased)
    x, y, u, v = patches[0]
    duplicate = base.copy()
    duplicate[225 : 225 + v - y, 115 : 115 + u - x] = base[y:v, x:u]
    store("repeat-TL", duplicate, "duplicate")
    cv2.imwrite(str(folder / "repeat-TL.png"), duplicate)
    (folder / "cases.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", action="store_true")
    if parser.parse_args().trials:
        trials()
    else:
        generate()
