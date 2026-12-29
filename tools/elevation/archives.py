"""Rebuild the private Gaze4HRI H2/H5 subset from the eight original ZIPs.

Run python -m tools.elevation.archives ZIP_DIRECTORY NEW_SOURCE_DIRECTORY.
Checksums refer to the archives linked from https://gazeforhri.github.io/.
No downloads, general ZIP extraction, pickle loading or video decoding.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import zipfile
import zlib
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

_INDEX = Path(__file__).with_name("archives.json")
_OMIT = {10, 17, 20, 21, 28}  # Keep only the complete three-pose panel.
_REQUIRED = {
    "head_poses.npy",
    "head_bboxes.npy",
    "rgb_timestamps.npy",
    "target_positions.npy",
    "camera_poses.npy",
    "eye_positions.npy",
    "table_pose.npy",
    "eye_position_in_head_frame.npy",
    "rgb_video.mp4",
}
_BLINK = {f"blink_annotations_by_{name}.npy" for name in ("berk", "deniz", "eray", "gorkem")}
_TRIAL = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2})/subj_([0-9]{4})/head_pose_(left|middle|right)"
    r"/(h2|h5)/([0-9]{13})/([a-z0-9_]+\.(?:npy|mp4))"
)
_LIMIT = 56 * 1024**2
type Key = tuple[int, str, str]


def _index() -> list[dict]:
    entries = json.loads(_INDEX.read_bytes())
    first = 1
    for entry in entries:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.zip", entry["file"]):
            raise ValueError("Unsafe archive name")
        if entry["first"] != first or entry["last"] < first:
            raise ValueError("Invalid participant ranges")
        first = entry["last"] + 1
    if not entries:
        raise ValueError("Empty archive index")
    return entries


def _expected(entry: dict) -> Iterator[Key]:
    for subject in range(entry["first"], entry["last"] + 1):
        if subject not in _OMIT:
            for pose in ("left", "middle", "right"):
                for target in ("h2", "h5"):
                    yield subject, pose, target


def _check_names(names: set[str]) -> None:
    if not _REQUIRED <= names or names - _REQUIRED - _BLINK or len(names & _BLINK) not in (1, 2):
        raise ValueError("Expected the RGB clip, eight arrays and one or two blink annotations")


def _select(archive: zipfile.ZipFile, entry: dict):
    trials = {key: {} for key in _expected(entry)}
    for info in archive.infolist():
        path = info.orig_filename
        if (
            path != info.filename
            or path.startswith("/")
            or "\\" in path
            or ":" in path
            or ".." in path.split("/")
        ):
            raise ValueError("Unsafe archive path")
        match = _TRIAL.fullmatch(path)
        if not match:
            continue
        date, subject, pose, target, stamp, name = match.groups()
        key = (int(subject), pose, target)
        if date != entry["file"][:-4] or not entry["first"] <= key[0] <= entry["last"]:
            raise ValueError("Unexpected trial in date archive")
        if key not in trials or name not in _REQUIRED | _BLINK:
            continue
        members = trials[key].setdefault(stamp, {})
        if name in members:
            raise ValueError("Duplicate trial member")
        members[name] = info

    for versions in trials.values():
        if not versions:
            raise ValueError("Missing trial")
        # Fixed-width capture stamps sort numerically. Never fall back to an older recording.
        selected = versions[max(versions)]
        _check_names(set(selected))
        for info in selected.values():
            if not 8 < info.file_size < _LIMIT or info.compress_type not in (
                zipfile.ZIP_STORED,
                zipfile.ZIP_DEFLATED,
            ):
                raise ValueError("Unexpected member size or compression")
            if info.flag_bits & 1 or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
                raise ValueError("Expected an unencrypted regular file")
        yield sorted(versions), selected


def _measure(stream: BinaryIO, output: BinaryIO | None = None) -> tuple[int, int, str]:
    size = crc = 0
    digest = hashlib.sha256()
    while chunk := stream.read(1024**2):
        size += len(chunk)
        if size >= _LIMIT:
            raise ValueError("Trial member exceeds limit")
        crc = zlib.crc32(chunk, crc)
        digest.update(chunk)
        if output is not None:
            output.write(chunk)
    return size, crc, digest.hexdigest()


def _write_trials(archive: zipfile.ZipFile, entry: dict, root: Path) -> None:
    for versions, selected in _select(archive, entry):
        folder = (root / selected["rgb_video.mp4"].filename).parent
        folder.mkdir(parents=True)
        files, hashes = {}, {}
        for name, info in selected.items():
            with archive.open(info) as stream, (folder / name).open("xb") as output:
                size, crc, hashes[name] = _measure(stream, output)
            if (size, crc) != (info.file_size, info.CRC):
                raise ValueError("Corrupt trial member")
            files[name] = [info.filename, size, crc]
        metadata = {"source": {"files": files, "versions": versions}, "hashes": hashes}
        (folder / "files.json").write_bytes(json.dumps(metadata, sort_keys=True).encode("ascii"))


def _regular_size(path: Path) -> int:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected a regular file")
    return info.st_size


def _directory(path: Path) -> Path:
    if not stat.S_ISDIR(path.lstat().st_mode) or path.is_junction():
        raise ValueError("Expected a directory without links")
    return path


def _unique(pairs: list[tuple]) -> dict:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate manifest key")
    return fields


def _manifest(folder: Path) -> dict:
    marker = folder / "files.json"
    if _regular_size(marker) > 16384:
        raise ValueError("Oversized trial manifest")
    data = json.loads(marker.read_bytes(), object_pairs_hook=_unique)
    try:
        versions = data["source"]["versions"]
    except (KeyError, TypeError) as exc:
        raise ValueError("Invalid trial manifest") from exc
    if not (
        isinstance(versions, list)
        and versions
        and all(isinstance(v, str) and re.fullmatch(r"[0-9]{13}", v) for v in versions)
        and versions == sorted(set(versions))
        and versions[-1] == folder.name
    ):
        raise ValueError("Expected the latest capture stamp")
    return data


def _verified(root: Path) -> Iterator[tuple[Key, Path, dict[str, str]]]:
    _directory(root)
    for entry in _index():
        date = _directory(root / entry["file"][:-4])
        for key in _expected(entry):
            subject, pose, target = key
            participant = _directory(date / f"subj_{subject:04d}")
            angle = _directory(participant / f"head_pose_{pose}")
            trial = _directory(angle / target)
            folders = list(trial.iterdir())
            if len(folders) != 1 or not re.fullmatch(r"[0-9]{13}", folders[0].name):
                raise ValueError("Expected exactly one selected trial version")
            folder = _directory(folders[0])
            metadata = _manifest(folder)
            # Only follow allowlisted on-disk names. Rebuild the manifest to check every field.
            names = {p.name for p in folder.iterdir()} - {"files.json"}
            _check_names(names)
            files, hashes = {}, {}
            for name in sorted(names):
                path = folder / name
                if not 8 < _regular_size(path) < _LIMIT:
                    raise ValueError("Unexpected member size")
                with path.open("rb") as stream:
                    size, crc, hashes[name] = _measure(stream)
                files[name] = [path.relative_to(root).as_posix(), size, crc]
            expected = {
                "source": {"files": files, "versions": metadata["source"]["versions"]},
                "hashes": hashes,
            }
            if json.dumps(metadata, sort_keys=True) != json.dumps(expected, sort_keys=True):
                raise ValueError("Trial manifest disagrees with staged files")
            yield key, folder, {files[name][0]: digest for name, digest in hashes.items()}


def iter_trials(root: Path) -> Iterator[tuple[int, str, str, Path]]:
    """Validate each trial before yielding its participant, pose, target and folder in sorted order."""
    for (subject, pose, target), folder, _ in _verified(root):
        yield subject, pose, target, folder


def source_digest(root: Path) -> str:
    """Hash sorted POSIX member paths with their verified file digests in sha256sum format."""
    records = [(path, digest) for _, _, hashes in _verified(root) for path, digest in hashes.items()]
    combined = hashlib.sha256()
    for path, digest in sorted(records):
        combined.update(f"{digest}  {path}\n".encode("ascii"))
    return combined.hexdigest()


def stage(archives: Path, root: Path) -> str:
    """Verify the full ZIPs before extraction, then verify the staged subset and return its digest."""
    if os.path.lexists(root):
        raise FileExistsError(f"Choose a new destination: {root}")
    with ExitStack() as stack:
        sources = []
        for entry in _index():
            path = archives / entry["file"]
            if _regular_size(path) != entry["bytes"]:
                raise ValueError(f"Size mismatch for {path.name}")
            stream = stack.enter_context(path.open("rb"))
            if hashlib.file_digest(stream, "sha256").hexdigest() != entry["sha256"]:
                raise ValueError(f"SHA-256 mismatch for {path.name}")
            stream.seek(0)
            sources.append((entry, stream))
        root.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=root.parent) as temp:
            staged = Path(temp) / "source"
            staged.mkdir(mode=0o700)
            for entry, stream in sources:
                with zipfile.ZipFile(stream) as archive:
                    _write_trials(archive, entry, staged)
            digest = source_digest(staged)
            staged.rename(root)
            return digest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify local Gaze4HRI ZIPs and stage the H2/H5 subset."
    )
    parser.add_argument("archives", type=Path, help="Directory holding the eight original dated ZIPs")
    parser.add_argument("root", type=Path, help="New private destination for the selected files")
    args = parser.parse_args()
    try:
        print(stage(args.archives, args.root))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
