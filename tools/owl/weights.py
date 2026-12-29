"""Fetch or check the single pinned Google OWLv2 checkpoint and its non-executable configs."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import urllib.request
from pathlib import Path

from tools.soup.source import ROOT, need

LOCAL = ROOT / ".local/owl"
MODEL = LOCAL / "model"
REPOSITORY = "google/owlv2-base-patch16-ensemble"
REVISION = "cfd3195ba4ea9592eec887ded089f4c08eff231d"
FILES = {
    "added_tokens.json": (67, "e5dc0da35d20111e8ff3fdfc03682beca23d5f94ed74331bce81786b2636a24f"),
    "config.json": (414, "ba9df8c25a4b8461887dd0a93d9252c9cd84697fe8d49a9d8794ce409af9acb2"),
    "merges.txt": (524619, "9fd691f7c8039210e0fced15865466c65820d09b63988b0174bfe25de299051a"),
    "preprocessor_config.json": (
        425,
        "cf3e396635b797ee1a464e1b2836e98748f8edac19e89aaa2c93b55ac15b0064",
    ),
    "special_tokens_map.json": (121, "d6e2b9cf664efbad2d22998b8d3da986abcbeed3e0825ad33605c9401f9cf73e"),
    "tokenizer_config.json": (1100, "b55cda6198e152ded427c8a9b3faf1cccf27a7fa080697a62f6ff143f511f44f"),
    "vocab.json": (1059962, "e089ad92ba36837a0d31433e555c8f45fe601ab5c221d4f607ded32d9f7a4349"),
    "model.safetensors": (619918824, "e1e130b9e404cf91a75ad45644c1da9d7fa5284085eecc864266a6923efb99e7"),
}


def check(path: Path, name: str) -> None:
    size, digest = FILES[name]
    need(path.stat().st_size == size, f"Wrong byte count for {name}")
    with path.open("rb") as data:
        need(hashlib.file_digest(data, "sha256").hexdigest() == digest, f"Wrong digest for {name}")


def verify_weights(fetch: bool = False) -> None:
    if fetch:
        MODEL.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        path = MODEL / name
        if fetch and not path.exists():
            temp = path.with_suffix(".part")
            url = f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{name}"
            with urllib.request.urlopen(url, timeout=120) as response, temp.open("wb") as dest:
                shutil.copyfileobj(response, dest, 1024 * 1024)
            check(temp, name)
            temp.replace(path)
        else:
            check(path, name)
    need({p.name for p in MODEL.iterdir()} == set(FILES), "Unexpected files in model folder")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing files only")
    verify_weights(parser.parse_args().fetch)
    print("Verified", REPOSITORY, REVISION)
