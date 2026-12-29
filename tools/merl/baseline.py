"""Offline MERL release reference. Only file integrity and protocol checks run as a script."""

from __future__ import annotations

import re
import struct
import zlib
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from itertools import permutations, product
from math import isfinite
from operator import index
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[1] / ".local" / "merl-baseline" / "Results_MERL_Shopping_Dataset.zip"
ZIP_SHA = "2d73d0b315145f6b22392ceaa0d2a1e0b9cb9d7290c53802108b7b7b9ef583a3"
PLAN_SHA = "600871fd75fcb13eef636dce89c50a69a38e6e2c4b00c35407c594e0644647bb"
ANCHOR_SHA = "30595f90787dc037d071cbebf0036164c3e28febc866433b76c8a6a6be093174"
ACTIONS = ("reach", "withdraw", "inside", "product", "shelf")
ATOL = 2e-5
NROWS = 9460


class ReferenceError(ValueError):
    """A release integrity or mapping check failed. Do not use a guessed reference."""


def _require(condition, message):
    if not condition:
        raise ReferenceError(message)


def _verified_archive(path):
    for name, digest in (("MAPPING", PLAN_SHA), ("ANCHORS", ANCHOR_SHA)):
        plan = (HERE / (name + ".md")).read_bytes()
        seal = (HERE / (name + ".sha256")).read_text(encoding="ascii").strip()
        _require(
            sha256(plan).hexdigest() == digest and seal == digest + "  " + name + ".md",
            "The mapping seal does not match",
        )
    payload = Path(path).read_bytes()
    _require(sha256(payload).hexdigest() == ZIP_SHA, "Unexpected MERL release checksum")
    return ZipFile(BytesIO(payload))


class _Mat:
    """Minimal little-endian MAT-v5 reader limited to the checksum-pinned MERL files.

    The detections are bundled with an unrelated annotation field in a single
    struct. Expand zlib only up to the requested elements, never the whole struct.
    """

    def __init__(self, raw):
        _require(raw[126:128] == b"IM", "Unexpected MAT byte order")
        kind, size = struct.unpack_from("<II", raw, 128)
        _require(kind == 15 and size == len(raw) - 136, "Expected one compressed element")
        self._data = raw[136:]
        self._z = zlib.decompressobj()
        self.pos = 0

    def take(self, n):
        if not n:
            return b""
        data = self._z.decompress(self._data, n)
        self._data = self._z.unconsumed_tail
        _require(len(data) == n, "Truncated MAT element")
        self.pos += n
        return data

    def element(self, allowed):
        header = self.take(8)
        kind, n = struct.unpack("<II", header)
        if kind >> 16:  # MAT small data element, inline with its tag.
            n, kind = kind >> 16, kind & 0xFFFF
            _require(n <= 4, "Invalid inline MAT element")
            body = header[4 : 4 + n]
        else:
            body = self.take((n + 7) & ~7)[:n]
        _require(kind in allowed, "Unexpected MAT element type")
        return kind, body

    def matrix(self, expected_name):
        kind, n = struct.unpack("<II", self.take(8))
        _require(kind == 14, "Expected matrix")
        end = self.pos + n
        self.element((6,))  # Array flags
        dims = struct.unpack("<ii", self.element((5,))[1])
        _require(self.element((1,))[1] == expected_name, "Unexpected MATLAB variable")
        return dims, end

    def numbers(self, expected_name=b""):
        dims, end = self.matrix(expected_name)
        if not expected_name and dims == (1, 1):  # Singleton cell wrapping a vector
            dims, inner_end = self.matrix(b"")
            _require(inner_end == end, "Unexpected cell wrapper")
        kind, data = self.element((4, 5, 9))
        fmt = {4: "H", 5: "i", 9: "d"}[kind]
        _require(self.pos == end, "Unexpected numeric matrix size")
        return dims, struct.unpack(f"<{dims[0] * dims[1]}{fmt}", data)


def _detections(raw):
    stream = _Mat(raw)
    dims, _ = stream.matrix(b"result")
    _require(dims == (1, 1), "Expected a scalar MATLAB struct")
    (width,) = struct.unpack("<i", stream.element((5,))[1])
    names = stream.element((1,))[1]
    fields = tuple(names[i * width : (i + 1) * width].rstrip(b"\0") for i in range(4))
    _require(
        fields == (b"nClasses", b"startFrames", b"endFrames", b"scores"), "Unexpected release schema"
    )
    stream.element((14,))  # Skip nClasses.
    starts, ends, scores = (stream.numbers()[1] for _ in range(3))
    # Stop here. In particular, do not deserialize any following fields.
    _require(len(starts) == len(ends) == len(scores) > 0, "Incomplete detections")
    _require(all(isfinite(s) for s in scores), "Nonfinite detection score")
    return tuple(zip(starts, ends, scores, strict=True))


def _scores(raw):
    shape, values = _Mat(raw).numbers(b"predictions")
    _require(all(isfinite(x) for x in values), "Nonfinite matrix entry")
    if shape == (6, NROWS):
        return tuple(zip(*([iter(values)] * 6), strict=True))
    _require(shape == (NROWS, 6), "Unexpected score matrix shape")
    # MATLAB stores columns contiguously.
    return tuple(zip(*(values[c * NROWS : (c + 1) * NROWS] for c in range(6)), strict=True))


def _edges(rows, detections, base, exclusive):
    """Allowed action-column edges under one common interval convention."""
    edges = []
    for events in detections:
        if not events:
            return None
        candidates = set(range(6))
        for start, end, score in events:
            lo, hi = start - base, end - base - int(exclusive)
            if not (isinstance(lo, int) and isinstance(hi, int) and 0 <= lo <= hi < 6 * len(rows)):
                return None
            first, last = lo // 6, hi // 6
            candidates = {
                c
                for c in candidates
                if abs(max(rows[k][c] for k in range(first, last + 1)) - score) <= ATOL
            }
            if not candidates:
                return None
        edges.append(candidates)
    return edges


def _assignment(rows, detections):
    _require(len(detections) == 5, "Expected five action files")
    eligible = {}
    conventions = list(product((1, 0), (False, True)))
    if all(detections) and min(a for events in detections for a, _, _ in events) == -1:
        # The actual release uses chunk anchors -1, 5, 11, ... See ANCHORS.md.
        _require(
            all(a % 6 == 5 and b % 6 == 5 for events in detections for a, b, _ in events),
            "Bad anchor lattice",
        )
        conventions.append((-1, False))
    for base, exclusive in conventions:
        edges = _edges(rows, detections, base, exclusive)
        if edges is None:
            continue
        for assignment in permutations(range(6), 5):
            if all(c in allowed for c, allowed in zip(assignment, edges, strict=True)):
                eligible.setdefault(assignment, []).append((base, exclusive))
    _require(len(eligible) == 1, "No unique column assignment meets the frozen tolerance")
    mapping, conventions = next(iter(eligible.items()))
    names = ["other"] * 6
    for c, label in zip(mapping, ACTIONS, strict=True):
        names[c] = label
    return tuple(names), tuple(conventions)


@dataclass(frozen=True)
class Session:
    first_row: int
    last_thumbnail: int


def _sessions(lines):
    paths = re.compile(rb"(\d+)_(\d+)_crop/thumb-(\d+)_2\.jpg")
    result = {}
    n = 0
    for line in lines:
        # The token after the path is deliberately never interpreted.
        match = paths.fullmatch(line.split(maxsplit=1)[0] if line.strip() else b"")
        _require(match is not None, "Unexpected filename")
        person, session, h = map(int, match.groups())
        key = person, session
        if h == 4:
            _require(n % 6 == 0 and key not in result, "Incorrect session boundary")
            result[key] = Session(n // 6 + 1, 3)
            current = key
        _require(
            key in result and current == key and h == result[key].last_thumbnail + 1,
            "Gap in thumbnail sequence",
        )
        result[key] = Session(result[key].first_row, h)
        n += 1
    expected = {
        (p, s) for p in range(27, 42) for s in range(1, 1 + (3 if p <= 32 else 2 if p == 41 else 1))
    }
    _require(n == 6 * NROWS and set(result) == expected, "Unexpected release coverage")
    return result


# Nominal first, then all other origin, source parity and bracketing choices.
PHASES = tuple(product((1, 0), (1, 2), ("floor", "ceil")))


@dataclass(frozen=True)
class Variant:
    origin: int
    first_source: int
    rounding: str
    thumbnail: int
    row: int | None
    label: str | None
    tied: bool
    length_compatible: bool | None

    @property
    def phase(self):
        return f"a{self.origin}_b{self.first_source}_{self.rounding}"

    @property
    def covered(self):
        return self.row is not None


@dataclass(frozen=True)
class Prediction:
    label: str | None  # Nominal phase. None is never interpreted as other.
    row: int | None  # One-based global chunk
    covered: bool  # Nominal phase only
    ambiguous: bool  # Multiple rows/coverage choices, length concern or tie
    length_compatible: bool | None
    length_warning: str | None
    variants: tuple[Variant, ...]

    @property
    def all_covered(self):
        return all(v.covered for v in self.variants)

    @property
    def possible_rows(self):
        return tuple(sorted({v.row for v in self.variants if v.covered}))

    @property
    def robust_label(self):
        return self.label if self.all_covered and not self.ambiguous else None


def _positive(value, field):
    if isinstance(value, bool):
        raise TypeError(f"{field} must be an integer")
    value = index(value)
    if value < 1:
        raise ValueError(f"{field} is one-based")
    return value


class Reference:
    def __init__(self, sessions, rows, columns, conventions):
        self.sessions = sessions
        self.columns = columns
        self.conventions = conventions
        # Keep only class decisions and ties. No scores in the resulting object.
        self._decisions = tuple((columns[r.index(max(r))], r.count(max(r)) > 1) for r in rows)

    def predict(self, subject, session, frame, frame_count=None) -> Prediction:
        """Map a 1-based 30 fps source frame. The optional length is in source frames."""
        key = _positive(subject, "subject"), _positive(session, "session")
        if key not in self.sessions:
            raise ValueError("Session absent from the publisher release")
        info = self.sessions[key]
        f = _positive(frame, "frame")
        n = None if frame_count is None else _positive(frame_count, "frame_count")
        variants = []
        for a, b, rounding in PHASES:
            h = a + (f - b + int(rounding == "ceil")) // 2
            compatible = None if n is None else n >= 2 * (info.last_thumbnail - a) + b
            row = label = None
            tied = False
            if compatible is not False and (n is None or f <= n) and 4 <= h <= info.last_thumbnail:
                row = info.first_row + (h - 4) // 6
                label, tied = self._decisions[row - 1]
            variants.append(Variant(a, b, rounding, h, row, label, tied, compatible))

        length_ok = None if n is None else any(v.length_compatible for v in variants)
        warning = None
        if n is not None:
            if not length_ok:
                warning = "too_short"
            elif not all(v.length_compatible for v in variants):
                warning = "partial_phase_support"
            elif n >= 2 * info.last_thumbnail + 2 + 120:
                warning = "long_unlisted_tail"
        ambiguous = (
            len({v.row for v in variants}) > 1 or warning is not None or any(v.tied for v in variants)
        )
        nominal = variants[0]
        return Prediction(
            nominal.label, nominal.row, nominal.covered, ambiguous, length_ok, warning, tuple(variants)
        )


def load_reference(archive=ARCHIVE) -> Reference:
    """Verify the pinned release and compute the label-free internal consistency gate."""
    with _verified_archive(archive) as z:
        with z.open("Results/frame_names.txt") as lines:
            sessions = _sessions(lines)
        events = [_detections(z.read(f"Results/DetectedActions/{i}.mat")) for i in range(1, 6)]
        rows = _scores(z.read("Results/framepreds.mat"))
    columns, conventions = _assignment(rows, events)
    return Reference(sessions, rows, columns, conventions)


if __name__ == "__main__":
    reference = load_reference()
    print("Release and class mapping verified.")
    print("Sessions:", len(reference.sessions), "Chunks:", NROWS)
    print("Column order:", ", ".join(reference.columns))
    print("Detection endpoint conventions (base, exclusive):", reference.conventions)
