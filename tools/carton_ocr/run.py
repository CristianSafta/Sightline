"""Bind the offline reader before use and produce a blinded file for a separate scorer."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns

from .weights import DIGESTS, PRIVATE, REVISIONS, ROOT, checked

IMAGES = ROOT / ".local/grocery/trial/images"
FROZEN = PRIVATE / "freeze.json"
SOURCE = Path(__file__).parent
N = 96


def pack(value) -> bytes:
    return (json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def write(path: Path, data: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(data)


def manifest() -> bytes:
    requirements = SOURCE / "requirements.txt"
    packages = {}
    for item in requirements.read_text(encoding="utf-8").splitlines():
        if item.startswith("#") or not item:
            continue
        name, expected = item.split("==")
        if version(name) != expected:
            raise ValueError(f"Use the pinned {name} version")
        packages[name] = expected
    files = [*SOURCE.glob("*.py"), requirements, ROOT / "docs/carton-ocr-protocol.md"]
    hashes = {
        p.relative_to(ROOT).as_posix(): digest(p.read_bytes().replace(b"\r\n", b"\n")) for p in files
    }
    for name in DIGESTS:
        checked(name)
    return pack(dict(files=hashes, packages=packages, revisions=REVISIONS, weights=DIGESTS))


def bind() -> str:
    data = manifest()
    if not FROZEN.exists():
        write(FROZEN, data)
    if FROZEN.read_bytes() != data:
        raise ValueError("Prior freeze differs")
    return digest(data)


def inputs(folder: Path) -> tuple[bytes, bytes]:
    if not re.fullmatch(r"[a-f0-9]{12}", folder.name):
        raise ValueError("Invalid blind key")
    prompt = (folder / "read.txt").read_bytes()
    png = (folder / "1.png").read_bytes()
    if digest(prompt + sha256(png).digest())[:12] != folder.name:
        raise ValueError("Input digest mismatch")
    return prompt, png


def predict(reader, prompt: bytes, png: bytes):
    from .match import choose

    start = perf_counter_ns()
    w, h, lines = reader(png)
    inference = perf_counter_ns() - start
    choice = choose(prompt, w, h, lines)
    elapsed = perf_counter_ns() - start
    record = dict(
        **asdict(choice),
        prompt_sha256=digest(prompt),
        png_sha256=digest(png),
        inference_ns=inference,
        elapsed_ns=elapsed,
    )
    raw = dict(width=w, height=h, lines=[asdict(line) for line in lines])
    return record, raw


def run(token: str) -> None:
    if digest(manifest()) != token or digest(FROZEN.read_bytes()) != token:
        raise ValueError("Reader differs from the supplied freeze")
    output = PRIVATE / "results.json"
    raw = PRIVATE / "lines.json"
    audit = PRIVATE / "run.json"
    if any(path.exists() for path in (output, raw, audit)):
        raise FileExistsError("This private workspace already has output")

    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_MAX_THREADS"):
        os.environ[name] = "1"
    from .reader import Reader

    start = perf_counter_ns()
    reader = Reader()
    setup = perf_counter_ns() - start
    folders = sorted(IMAGES.iterdir())
    if len(folders) != N:
        raise ValueError("Incomplete blinded input")
    results, lines = {}, {}
    for folder in folders:
        results[folder.name], lines[folder.name] = predict(reader, *inputs(folder))
    total = perf_counter_ns() - start
    if len({r["png_sha256"] for r in results.values()}) != N:
        raise ValueError("Repeated photo")
    if digest(manifest()) != token:
        raise ValueError("Source files changed during inference")
    predictions, details = pack(results), pack(lines)
    run_info = dict(
        freeze_sha256=token,
        results_sha256=digest(predictions),
        lines_sha256=digest(details),
        python=sys.version,
        setup_ns=setup,
        total_ns=total,
        count=N,
    )
    write(raw, details)
    write(output, predictions)
    write(audit, pack(run_info))
    if (digest(output.read_bytes()), digest(raw.read_bytes())) != (digest(predictions), digest(details)):
        raise OSError("Written file differs")
    print(f"{N} blinded records, SHA-256 {digest(predictions)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("freeze")
    sub.add_parser("run").add_argument("token")
    command = parser.parse_args()
    if command.action == "freeze":
        print(bind())
    else:
        run(command.token)


if __name__ == "__main__":
    main()
