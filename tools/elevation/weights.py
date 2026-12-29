"""Check the eight research model files. Network access only with explicit --download."""

import argparse
import hashlib
from pathlib import Path

import httpx

from tools.elevation.ov_gaze import DEFAULT_WEIGHTS, FILES, SetupError, _verified

STORE = "https://storage.openvinotoolkit.org/repositories/open_model_zoo/2023.0/models_bin/1"


def _request(url: str, size: int):
    with httpx.stream("GET", url, follow_redirects=True, timeout=90) as response:
        response.raise_for_status()
        if response.url.scheme != "https":
            raise SetupError("Expected a secure model download")
        data = bytearray()
        for block in response.iter_bytes(chunk_size=65536):
            if len(data) + len(block) > size:
                raise SetupError("Oversized download")
            data.extend(block)
    return data


def verify(folder: Path = DEFAULT_WEIGHTS, *, download: bool = False) -> int:
    """Never overwrite a file. Existing bytes must match Intel's published length and SHA-384."""
    total = 0
    for filename, (size, digest) in FILES.items():
        output = folder / filename
        if download and not output.exists():
            content = _request(f"{STORE}/{output.stem}/FP32/{filename}", size)
            if len(content) != size or hashlib.sha384(content).hexdigest() != digest:
                raise SetupError(f"Unverified download for {filename}")
            folder.mkdir(parents=True, exist_ok=True)
            with output.open("xb") as f:
                f.write(content)
        total += len(_verified(folder, filename))
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument("--download", action="store_true", help="Install missing files from Intel.")
    args = parser.parse_args()
    try:
        total = verify(args.weights, download=args.download)
    except (SetupError, OSError, httpx.HTTPError) as e:
        parser.error(f"{e}. Run --download in an empty model directory to fetch verified weights.")
    print(f"{len(FILES)} verified files, {total:,} bytes.")


if __name__ == "__main__":
    main()
