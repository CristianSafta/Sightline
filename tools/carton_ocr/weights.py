"""Pinned PaddlePaddle ONNX exports. Only the explicit fetch command needs a network."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / ".local/carton-ocr"
MODELS = PRIVATE / "models"

REVISIONS = {
    "det": "28fe5895c24fd108c19eb3e8479f4ab385fbfc62",
    "rec": "b8f84f0b80c529de40b4fbb3544b84fa7233a513",
}
DIGESTS = {
    "det.onnx": "d73e0058b7a8086bbd57f3d10b8bcd4ff95363f67e06e2762b5e814fe9c9410e",
    "det.yml": "193f435274bf9f0b5f71a929bbfbcf148282df7e633b34e7c373e8f44741b516",
    "rec.onnx": "5435fd747c9e0efe15a96d0b378d5bd157e9492ed8fd80edf08f30d02fa24634",
    "rec.yml": "ab078671bb49f06228eadccd34f1bb501e157f7a047095ffb943ba81512c77d1",
}


def verify(name: str, data: bytes) -> bytes:
    if sha256(data).hexdigest() != DIGESTS[name]:
        raise ValueError(f"Unexpected bytes for {name}")
    return data


def checked(name: str) -> bytes:
    return verify(name, (MODELS / name).read_bytes())


def fetch() -> None:
    from urllib.request import urlopen

    MODELS.mkdir(parents=True, exist_ok=True)
    for name in DIGESTS:
        dest = MODELS / name
        if dest.exists():
            checked(name)
            continue
        stage, ext = name.split(".")
        repo = f"https://huggingface.co/PaddlePaddle/PP-OCRv6_small_{stage}_onnx"
        with urlopen(f"{repo}/resolve/{REVISIONS[stage]}/inference.{ext}", timeout=90) as response:
            data = verify(name, response.read(24_000_000))
        with dest.open("xb") as stream:
            stream.write(data)


if __name__ == "__main__":
    fetch()
