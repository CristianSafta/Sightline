"""Rebuild the optional browser solver from a locked Rust dependency graph.

Requires cargo, rustc, the wasm32-unknown-unknown target and a native linker.
The checked-in result lets users run the application without any of them.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "spatial"
TARGET = "wasm32-unknown-unknown"


class NoticeText(HTMLParser):
    """Extract Rust's distributed library notices for the text-only credits."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def text(self):
        return re.sub(r"\n{3,}", "\n\n", "".join(self.parts)).strip()


def credits(packages, sysroot):
    sections = ["Sightline spatial viewer · Rust dependencies"]
    for item in sorted(packages, key=lambda p: p["name"]):
        if item["name"] in {"sightline-pose", "sightline-marks"}:
            continue
        location = Path(item["manifest_path"]).parent
        if item["name"] == "qr-lab" or item["name"] == "pnp-core":
            location = location.parents[1]
        elif item["name"].startswith("qr-lab-"):
            # Internal crates use the same repository-wide copyright.
            continue
        files = sorted(
            p
            for p in location.iterdir()
            if p.name.upper().startswith(("LICENSE", "NOTICE")) and p.is_file()
        )
        if not files:
            raise ValueError(f"Check attribution for {item['name']}")
        title = f"{item['name']} {item['version']} · {item['license']}"
        authors = ", ".join(a.split(" <")[0] for a in item.get("authors", []))
        sections.append("\n".join([title, authors, item.get("repository") or ""]))
        sections.extend(f.read_text(encoding="utf-8") for f in files)
    distributed = sysroot / "share/doc/rust"
    terms = NoticeText()
    terms.feed((distributed / "COPYRIGHT-library.html").read_text(encoding="utf-8"))
    sections.append(terms.text())
    for name in ("MIT", "Apache-2.0"):
        sections.append((distributed / "licenses" / (name + ".txt")).read_text(encoding="utf-8"))
    return "\n\n".join(s.strip() for s in sections) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--marks", action="store_true", help="Build the independent QR Lab adapter.")
    marks = parser.parse_args().marks
    folder = SOURCE / "markers" if marks else SOURCE
    crate, dependency = ("sightline_marks", "qr-lab") if marks else ("sightline_pose", "pnp-core")

    def command(*args):
        return subprocess.check_output(args, cwd=folder).decode().strip()

    metadata = json.loads(command("cargo", "metadata", "--format-version=1", "--locked"))
    sysroot = Path(command("rustc", "--print", "sysroot"))
    cache = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")).resolve()
    env = os.environ.copy()
    # Remap panic messages even when building under a private user profile.
    env["CARGO_ENCODED_RUSTFLAGS"] = "\x1f".join(
        f"--remap-path-prefix={path}={label}"
        for path, label in (
            (Path.home(), "/home"),
            (ROOT, "/src"),
            (sysroot, "/rust"),
            (cache, "/cargo"),
        )
    )
    subprocess.run(["cargo", "test", "--locked"], cwd=folder, check=True)
    subprocess.run(
        ["cargo", "build", "--target", TARGET, "--release", "--locked"], cwd=folder, env=env, check=True
    )
    binary = Path(metadata["target_directory"]) / TARGET / "release" / (crate + ".wasm")
    if marks:
        if command("wasm-bindgen", "--version") != "wasm-bindgen 0.2.131":
            raise ValueError("Use wasm-bindgen-cli 0.2.131 for these locked dependencies.")
        subprocess.run(
            [
                "wasm-bindgen",
                "--target",
                "web",
                "--omit-default-module-path",
                "--remove-name-section",
                "--out-dir",
                folder,
                binary,
            ],
            check=True,
        )
        binary = folder / (crate + "_bg.wasm")
    data = binary.read_bytes()
    if not data.startswith(b"\0asm") or any(str(p).encode() in data for p in (cache, ROOT, Path.home())):
        raise RuntimeError("Invalid WebAssembly module or local path in release.")
    text = credits(metadata["packages"], sysroot)
    rev = next(p["source"].split("#")[-1] for p in metadata["packages"] if p["name"] == dependency)
    version = {
        dependency.replace("-", "_") + "_revision": rev,
        "compiler": command("rustc", "--version"),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    (folder / binary.name).write_bytes(data)
    (folder / "NOTICE.txt").write_text(text, encoding="utf-8", newline="\n")
    (folder / "version.json").write_text(
        json.dumps(version, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"{dependency} {rev[:8]} · {len(data)} bytes · {version['sha256']}")


if __name__ == "__main__":
    main()
