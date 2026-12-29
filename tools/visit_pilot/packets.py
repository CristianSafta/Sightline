"""Create or check blind visit packets offline from a local pilot."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import stat
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from .packet_frames import ROLE_TIMES, TOLERANCE_MS, archive, decode
from .study import REFERENCE_ROLES, SPLITS, completed, forms, read, references, require, roster

SCHEMA = "sightline-visit-packets/1"
MASK_FIELDS = ("capture", "left", "top", "right", "bottom", "verified")


def _plain(path, *, directory=False):
    """Only ordinary entries under prechecked parents. Reject Windows reparse points too."""
    info = path.lstat()
    regular = (
        stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    )
    require(
        regular and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
        "Expected ordinary local folders and files, without links or reparse points.",
    )
    return info


def _root(path, split):
    require(split in SPLITS, "Choose practice or held-out.")
    root = Path(path).absolute()
    require(".." not in root.parts and not root.as_posix().startswith("//"), "Use a local pilot folder.")
    if os.name == "nt":
        import ctypes

        require(ctypes.windll.kernel32.GetDriveTypeW(root.anchor) != 4, "Choose a local drive.")
    for folder in (*reversed(root.parents), root, root / "private"):
        _plain(folder, directory=True)
    return root


def _contents(folder, names):
    _plain(folder, directory=True)
    require(
        {p.name for p in folder.iterdir()} == set(names),
        "Missing, extra or mixed files. Use only the exact codes for this role and split.",
    )


def _eligible(root, split, review):
    """Reference packets need completed availability. Predictions also need sealed references."""
    private = root / "private"
    lock = private / (split + ".lock")
    if not review:
        require(os.path.lexists(lock), "Seal this split before preparing predictions.")
        _plain(lock)
    _plain(root / split, directory=True)
    for name in ("plan.json", "routes.csv", split + "-status.csv"):
        _plain(private / name)
    meta, routes = roster(root, split)
    status = completed(
        private,
        split + "-status",
        {"status": "YMW"},
        (r["capture"] for r in routes),
        id_column="capture",
    )
    withdrawn = {r["slot"] for r in routes if status[r["capture"]]["status"] == "W"}
    rows = {}
    for r in routes:
        value = status[r["capture"]]["status"]
        require(r["slot"] not in withdrawn or value == "W", "Withdraw the entire volunteer slot.")
        if value == "Y":
            rows[r["capture"]] = r
    require(rows, "No recorded visits in this split.")
    for role, fields in forms(meta["late"]).items():
        reference = role in REFERENCE_ROLES
        if review and not reference:
            continue
        path = root / split / (role + ".csv")
        _plain(path)
        key = role + "_id"
        codes = [v[key] for v in read(path, [key, *fields])]
        expected = {r[role] for r in (routes if reference else rows.values())}
        require(
            len(codes) == len(expected) and set(codes) == expected,
            "A form has missing, duplicate or foreign codes.",
        )
    common = dict(
        schema=SCHEMA,
        split=split,
        synthetic=meta["synthetic"],
        routes=meta["routes"],
        status_sha256=hashlib.sha256(json.dumps(status, sort_keys=True).encode()).hexdigest(),
        tolerance_ms=TOLERANCE_MS,
    )
    seal = None
    if not review:
        _, active, _, seal = references(root, split)
        require(
            lock.read_text("ascii") == seal and [r for r, _ in active] == list(rows.values()),
            "References differ from the seal.",
        )
    return common, rows, seal, meta["late"]


def _masks(path, rows):
    _plain(path)
    boxes = {}
    for row in read(path, MASK_FIELDS):
        code = row["capture"]
        require(code in rows and code not in boxes, "Foreign or duplicate mask.")
        coords = [row[k] for k in MASK_FIELDS[1:-1]]
        require(
            row["verified"] == "Y" and all(re.fullmatch(r"[0-9]{1,4}", v) for v in coords),
            "Each mask needs four integer bounds and explicit verification.",
        )
        boxes[code] = tuple(map(int, coords))
    require(boxes.keys() == rows.keys(), "Missing a verified eye mask.")
    return boxes


def _check_or_create(folder, names, verify):
    if verify:
        _contents(folder, names)
    else:
        folder.mkdir(mode=0o700)


def _compare_or_write(path, data, verify):
    digest = hashlib.sha256(data).hexdigest()
    if verify:
        info = _plain(path)
        with path.open("rb") as f:
            require(
                info.st_size == len(data) and hashlib.file_digest(f, "sha256").hexdigest() == digest,
                "A packet, manifest or its source has changed.",
            )
    else:
        with path.open("xb") as f:
            f.write(data)
        # File times are separate from ZIP entry dates. Standardize modification time too.
        os.utime(path, (946684800, 946684800))
    return digest


def _exists(folder):
    # Separate receipts catch an accidentally removed or replaced preflight folder.
    exists = os.path.lexists(folder)
    require(
        exists == os.path.lexists(folder.with_suffix(".sha256")),
        "Incomplete packet folder or missing private receipt.",
    )
    return exists


def _manifest(folder):
    _plain(folder, directory=True)
    path = folder / "manifest.json"
    _plain(path)
    body = path.read_bytes()
    _compare_or_write(folder.with_suffix(".sha256"), hashlib.sha256(body).hexdigest().encode(), True)
    return json.loads(body)


def _fingerprints(private, split, routes):
    """Read the other split's existing receipts without opening the other recordings."""
    other = next(s for s in SPLITS if s != split)
    sources, pixels = set(), set()
    for suffix in ("-packets", "-preflight"):
        folder = private / (other + suffix)
        if not _exists(folder):
            continue
        data = _manifest(folder)
        require(
            data["schema"] == SCHEMA and data["split"] == other and data["routes"] == routes,
            "The other split's manifest does not match this plan.",
        )
        for record in data["visits"].values():
            sources.add(record["source_sha256"])
            pixels.add(record["pixels_sha256"])
        require(
            len(sources) == len(pixels) == len(data["visits"]), "Duplicate evidence in the other split."
        )
        break
    return sources, pixels


class _Bundle:
    """The same writer creates a private stage and replays every byte for verification."""

    def __init__(self, folder, roles, rows, common, *, verify):
        self.folder, self.roles, self.verify = folder, roles, verify
        self.manifest = dict(**common, targets_ms={r: ROLE_TIMES[r] for r in roles}, visits={})
        files = ["manifest.json", "roles"]
        if "view" in roles:
            files.extend(["eye-times.csv", "mask-template.csv"])
        _check_or_create(folder, files, verify)
        if verify:
            saved = _manifest(folder)
            require(common.items() <= saved.items(), "The pilot or selected visits changed.")
            self.saved = saved["visits"]
            require(self.saved.keys() == rows.keys(), "The recorded visits changed.")
        _check_or_create(folder / "roles", roles, verify)
        for role in roles:
            _check_or_create(folder / "roles" / role, (r[role] + ".zip" for r in rows.values()), verify)

    def add(self, row, record, images, box, hand_pngs):
        if self.verify:
            original = self.saved[row["capture"]]
            require(
                all(original.get(k) == v for k, v in record.items()),
                "The source or selected presentation times changed.",
            )
        packets = {}
        for role in self.roles:
            code = row[role]
            target = self.folder / "roles" / role / (code + ".zip")
            packet = archive(role, code, images, box, hand_pngs=hand_pngs)
            digest = _compare_or_write(target, packet, self.verify)
            packets[role] = dict(code=code, sha256=digest)
        self.manifest["visits"][row["capture"]] = dict(**record, packets=packets)

    def sheets(self, rows, late):
        data = StringIO()
        writer = csv.writer(data, lineterminator="\n")
        writer.writerow(["eye_id", "opening_us"] + (["later_us"] if late else []))
        for row in sorted(rows.values(), key=lambda r: r["eye"]):
            samples = self.manifest["visits"][row["capture"]]["samples"]
            writer.writerow([row["eye"], *(s["actual_us"] for s in samples[: 2 if late else 1])])
        self.manifest["eye_times_sha256"] = _compare_or_write(
            self.folder / "eye-times.csv", data.getvalue().encode("ascii"), self.verify
        )
        template = StringIO()
        writer = csv.writer(template, lineterminator="\n")
        writer.writerow(MASK_FIELDS)
        writer.writerows([capture, "", "", "", "", ""] for capture in rows)
        self.manifest["template_sha256"] = _compare_or_write(
            self.folder / "mask-template.csv", template.getvalue().encode("ascii"), self.verify
        )

    def finish(self):
        body = (json.dumps(self.manifest, sort_keys=True, indent=2) + "\n").encode("ascii")
        digest = _compare_or_write(self.folder / "manifest.json", body, self.verify)
        if self.verify:
            _compare_or_write(self.folder.with_suffix(".sha256"), digest.encode(), True)
        return digest


def _run(root, split, bundle, *, review, verify, head=False):
    common, rows, seal, late = _eligible(root, split, review)
    private = root / "private"
    clips = private / (split + "-clips")
    _contents(clips, (c + ".mp4" for c in rows))
    sources, pixels = _fingerprints(private, split, common["routes"])

    # If a preflight exists, replay it from the same decode used for predictions.
    previous = private / (split + "-preflight")
    batches = []
    if review or _exists(previous):
        batches.append(
            _Bundle(bundle if review else previous, ["view"], rows, common, verify=verify or not review)
        )
    boxes = {}
    if not review:
        masks = private / (split + "-masks.csv")
        has_masks = os.path.lexists(masks)
        require(verify or head == has_masks, "Supply the matching mask CSV and --head together.")
        boxes = _masks(masks, rows) if has_masks else {}
        roles = ["opening", "hand"] + (["later"] if late else []) + (["head"] if boxes else [])
        batches.append(_Bundle(bundle, roles, rows, common, verify=verify))
        batches[-1].manifest.update(
            seal=seal, masks_sha256=hashlib.sha256(masks.read_bytes()).hexdigest() if boxes else None
        )

    size = None
    for number, (capture, row) in enumerate(rows.items(), 1):
        try:
            path = clips / (capture + ".mp4")
            _plain(path)
            record, images = decode(path)
            require(
                record["source_sha256"] not in sources and record["pixels_sha256"] not in pixels,
                "Duplicate recording or identical sampled pixels in this pilot.",
            )
            sources.add(record["source_sha256"])
            pixels.add(record["pixels_sha256"])
            size = size or images[500].size
            require(images[500].size == size, "Mixed frame dimensions within this split.")
            hand_pngs = {}
            for batch in batches:
                batch.add(row, record, images, boxes.get(capture), hand_pngs)
            del images, hand_pngs
        except ValueError as exc:
            raise ValueError(f"Recorded visit {number} in route order. {exc}") from None
    digest = None
    for batch in batches:
        if "view" in batch.roles:
            batch.sheets(rows, late)
        else:
            batch.manifest["preflight_sha256"] = digest
        digest = batch.finish()
    return len(rows), batches[-1].roles, digest


def _publish(root, split, *, review, head=False):
    root = _root(root, split)
    if review:
        require(
            not os.path.lexists(root / "private" / (split + ".lock")),
            "Run preflight before sealing this split.",
        )
    target = root / "private" / (split + ("-preflight" if review else "-packets"))
    require(not _exists(target), "Packet folder already exists. Verify the original release.")
    # Failures never publish a partially checked batch.
    with TemporaryDirectory(dir=target.parent, prefix=".packet-stage-") as tmp:
        draft = Path(tmp) / "bundle"
        n, roles, digest = _run(root, split, draft, review=review, verify=False, head=head)
        require(not _exists(target), "Packet folder already exists.")
        _compare_or_write(target.with_suffix(".sha256"), digest.encode(), False)
        draft.rename(target)
    return n, roles


def preflight(root, split):
    return _publish(root, split, review=True)


def prepare(root, split, *, head=False):
    return _publish(root, split, review=False, head=head)


def verify(root, split, *, preflight=False):
    root = _root(root, split)
    target = root / "private" / (split + ("-preflight" if preflight else "-packets"))
    require(_exists(target), "No complete packet folder for this stage.")
    n, roles, _ = _run(root, split, target, review=preflight, verify=True)
    return n, roles


def main(args=None):
    cli = argparse.ArgumentParser(prog="python -m tools.visit_pilot.packets", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name, title in (
        ("preflight", "Before sealing, create the visibility packets and measured sample times"),
        ("prepare", "After sealing, create the blind prediction packets"),
        ("verify", "Recreate the evidence in memory and check it without writing files"),
    ):
        cmd = commands.add_parser(name, help=title)
        cmd.add_argument("folder", type=Path, help="Pilot folder on local storage")
        cmd.add_argument("--split", required=True, choices=SPLITS)
        if name == "prepare":
            cmd.add_argument("--head", action="store_true", help="Include verified eye-masked openings")
        if name == "verify":
            cmd.add_argument("--preflight", action="store_true", help="Check reference packets only")
    opts = cli.parse_args(args)
    try:
        if opts.command == "preflight":
            n, _ = preflight(opts.folder, opts.split)
            print(f"Prepared {n} view packets and a separate eye timing sheet. No predictions released.")
        elif opts.command == "prepare":
            n, roles = prepare(opts.folder, opts.split, head=opts.head)
            print(f"Prepared {n} visits for {', '.join(roles)}. Inspect each packet before release.")
        else:
            n, roles = verify(opts.folder, opts.split, preflight=opts.preflight)
            print(f"Verified {n} visits against the plan, clips and manifest for {', '.join(roles)}.")
    except (OSError, KeyError, TypeError, AttributeError, csv.Error, UnicodeError, json.JSONDecodeError):
        cli.error("Missing or unreadable file. Check the local pilot, split and stage.")
    except ValueError as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
