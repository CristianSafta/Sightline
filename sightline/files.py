"""Local server ownership and reversible moves of a clip and its thumbnail."""

import os
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def exclusive_home(home: Path):
    """Keep the lock file in place. The OS releases the lock even on a crash."""
    home.mkdir(parents=True, exist_ok=True)
    with (home / ".sightline.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError(
                "Could not lock the Sightline data directory. Close the other server "
                "or choose a separate SIGHTLINE_HOME."
            ) from None
        yield


def assets(path: Path):
    for original in (path, path.with_suffix(".webp")):
        yield original, original.with_name(f".sightline-{original.name}.removing")


def stage_removal(path: Path):
    """Rename on the same volume so a blocked second move can be rolled back."""
    for original, staged in assets(path):
        if staged.exists():
            raise PermissionError("Previous cleanup in progress.")
        if original.exists():
            original.rename(staged)


def restore(path: Path):
    for original, staged in assets(path):
        if staged.exists() and not original.exists():
            staged.rename(original)
