"""Fetch just the pinned adult FBX rigs and diffuse maps used to rebuild Shopbench."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
from pathlib import Path
from time import sleep
from urllib.request import urlopen

REVISION = "0943055db6ec570bcef9f2c8b41c9e5467c808f9"
BASE = (
    f"https://raw.githubusercontent.com/microsoft/Microsoft-Rocketbox/{REVISION}/Assets/Avatars/Adults"
)
CACHE = Path(__file__).resolve().parents[3] / ".local/shopbench"
INDEX = Path(__file__).with_name("assets.txt")


def fetch(line):
    digest, name = line.split()
    dest = CACHE / "raw" / name
    source = CACHE.parent / "art-subtle" / dest.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(4):
        try:
            if dest.exists():
                data = dest.read_bytes()
            elif source.exists():
                data = source.read_bytes()
            else:
                with urlopen(f"{BASE}/{name}", timeout=75) as response:
                    data = response.read()
            if sha1(f"blob {len(data)}\0".encode() + data).hexdigest() != digest:
                raise ValueError(f"Wrong asset bytes for {name}")
            if not dest.exists():
                dest.write_bytes(data)
            print("Verified", dest.name, flush=True)
            return
        except OSError:
            if attempt == 3:
                raise
            sleep(2**attempt)


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(fetch, INDEX.read_text().splitlines()))
