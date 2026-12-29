"""Reproduce fixed research inputs separately from the archived answers."""

import hashlib
import json
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
READERS = ROOT / ".local" / "readers"

# Freeze content, independent of indentation or platform newline translation.
CHOICES = {
    "rows-choices.json": "565f3d7c1ac9d4131e7287714d70ce65b9cae327bc44772222764aa0d49e293e",
    "survey-choices.json": "98d36ffcd4b428c86781f917572c4a47b47df928235f5238f587829993052e39",
    "blind-choices.json": "7cfea1315209e3d2cd1f4d973b5e6f2f2bb3bc8001099667507455bae9c97399",
    "extension-choices.json": "d93ccb7b777871ca4bbac4f76bd5e80ee618f546d38e4807f443e85889f67638",
    "sequence-choices.json": "aade0fea7b1889345ce663481655489dae67c2b367c91f71245f4fee222b3c7e",
}
# Verify that results computed on the private annotation cache still match the
# reviewed aggregates, including fields that cannot be recovered from choices alone.
SURVEY_RESULTS = "a56e16419bcd498edae932e06dc853c36034b43aae049d7563db5416b4f88c3d"
ROWS_RESULTS = "97bced950bae0baa271712098b9e1b37522e412291916bd1a4c1ed3e41e3bc9a"
MATCHED_GROUPS = "d5d5236757b8999a8325daa008d35f70b2b9b94c45288fb540ac9c057edbaae3"


def digest(data):
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def verify_record(path: Path, record):
    if digest(record) != CHOICES[path.name]:
        raise ValueError(
            f"Changed content or answer order in {path.name}. Use the archived choices for reproduction."
        )


def fresh_inputs(study: str, root: Path = READERS) -> Path:
    """A new reader should never get a directory with earlier answers."""
    base = root / study
    base.mkdir(exist_ok=True, parents=True)
    dest = Path(tempfile.mkdtemp(prefix="inputs-", dir=base))
    (base / "latest.txt").write_text(dest.name, encoding="ascii")
    print("New reader input directory", dest)
    return dest


def latest_inputs(study: str, root: Path = READERS) -> Path:
    base = root / study
    name = (base / "latest.txt").read_text(encoding="ascii")
    path = (base / name).resolve()
    if not name.startswith("inputs-") or path.parent != base.resolve() or not path.is_dir():
        raise ValueError("Run prepare first to generate a new input set.")
    return path
