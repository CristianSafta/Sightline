"""Pinned model resources. No remote code is fetched or executed at inference time."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Resource:
    url: str
    length: int
    sha256: str

    @property
    def name(self) -> str:
        return self.url.rsplit("/", 1)[-1]

    def verified(self, path: Path) -> bool:
        try:
            stat = path.stat()
            return stat.st_size == self.length and sha256_file(path) == self.sha256
        except OSError:
            return False

    def fetch(self, path: Path) -> None:
        """Install atomically. Never overwrite a pre-existing file with partial data."""
        import httpx

        if self.verified(path):
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            try:
                with httpx.stream("GET", self.url, follow_redirects=True, timeout=180) as response:
                    response.raise_for_status()
                    for chunk in response.iter_bytes(1024 * 1024):
                        if output.tell() + len(chunk) > self.length:
                            raise ValueError(f"Unexpected size for {self.name}")
                        output.write(chunk)
                output.close()
                if not self.verified(temporary):
                    raise ValueError(f"Verification failed for {self.name}")
                temporary.replace(path)
            finally:
                output.close()
                temporary.unlink(missing_ok=True)


def sha256_file(path: Path) -> str:
    return _sha256(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=32)
def _sha256(path: Path, modified_ns: int) -> str:
    # The mtime in the cache key avoids hashing hundreds of MB on every status poll.
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


BACKBONE = Resource(
    "https://dl.fbaipublicfiles.com/dinov2/dinov2_vitb14/dinov2_vitb14_pretrain.pth",
    346_378_731,
    "0b8b82f85de91b424aded121c7e1dcc2b7bc6d0adeea651bf73a13307fad8c73",
)
DECODER = Resource(
    "https://github.com/fkryan/gazelle/releases/download/v1.0.0/gazelle_dinov2_vitb14_inout.pt",
    12_503_655,
    "451f76e5a1fa14429283d8612785d9aa94362f4754cb8a27d650482e3a2ac00e",
)


def model_dir() -> Path:
    default = Path(__file__).resolve().parents[2] / ".local" / "models"
    return Path(os.environ.get("SIGHTLINE_MODEL_DIR") or default).expanduser().resolve()


def weights_ready() -> bool:
    root = model_dir()
    return importlib.util.find_spec("torch") is not None and all(
        checkpoint.verified(root / checkpoint.name) for checkpoint in (BACKBONE, DECODER)
    )
