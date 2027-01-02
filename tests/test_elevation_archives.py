"""Offline Gaze4HRI staging with tiny ZIPs of synthetic bytes only."""

import hashlib
import json
import stat
import sys
import zipfile
import zlib

import pytest

from tools.elevation import archives

DAY = "2025-01-01"
OLD, NEW = "1700000000001", "1700000000002"
PREFIX = f"{DAY}/subj_0001/head_pose_left/h2"
TRIAL = f"{PREFIX}/{NEW}"
MEMBER = TRIAL + "/rgb_video.mp4"
LABEL = "blink_annotations_by_eray.npy"
FILES = {
    LABEL,
    "rgb_video.mp4",
    "head_poses.npy",
    "head_bboxes.npy",
    "rgb_timestamps.npy",
    "target_positions.npy",
    "camera_poses.npy",
    "eye_positions.npy",
    "table_pose.npy",
    "eye_position_in_head_frame.npy",
}


def _entry(path, participant):
    return {
        "file": path.name,
        "first": participant,
        "last": participant,
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


@pytest.fixture
def bundle(tmp_path_factory, monkeypatch):
    # The source hierarchy adds over 100 characters. Keep the fixture prefix
    # short even when the Windows temporary directory is deeply nested.
    tmp_path = tmp_path_factory.mktemp("h2")
    index = tmp_path / "archives.json"
    monkeypatch.setattr(archives, "_INDEX", index)
    path = tmp_path / f"{DAY}.zip"
    wanted = {}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        # Archive order and insertion order must not choose the version or affect the digest.
        for pose in ("middle", "right", "left"):
            for target in ("h5", "h2"):
                prefix = f"{DAY}/subj_0001/head_pose_{pose}/{target}/{NEW}"
                names = FILES.copy()
                if prefix == TRIAL:
                    names.add("blink_annotations_by_berk.npy")
                for name in sorted(names, reverse=True):
                    key = f"{prefix}/{name}"
                    header = b"\0\0\0\x14ftyp" if key.endswith(".mp4") else b"\x93NUMPY"
                    wanted[key] = header + key.encode()
                    archive.writestr(key, wanted[key])
        archive.writestr(f"{PREFIX}/{OLD}/rgb_video.mp4", b"do not use this version")
        archive.writestr(f"{TRIAL}/intrinsics.npy", b"ignore this array")
        archive.writestr(PREFIX.replace("h2", "h1") + "/extra", b"unused")
    index.write_text(json.dumps([_entry(path, 1)]), "ascii")
    return path, tmp_path / "out", wanted


def test_panel_has_50_complete_participants_in_eight_archives():
    entries = archives._index()
    assert len(entries) == 8 and sum(e["bytes"] for e in entries) == 47_783_407_448
    keys = [key for entry in entries for key in archives._expected(entry)]
    assert len(keys) == 300 and keys == sorted(set(keys))
    assert {s for s, _, _ in keys} == set(range(1, 56)) - {10, 17, 20, 21, 28}


def test_cli_selects_latest_only_and_hashes_relative_paths(bundle, capsys, monkeypatch):
    path, root, wanted = bundle
    monkeypatch.setattr(sys, "argv", ["archives", str(path.parent), str(root)])
    archives.main()
    lines = [f"{hashlib.sha256(data).hexdigest()}  {key}\n" for key, data in sorted(wanted.items())]
    expected = hashlib.sha256("".join(lines).encode()).hexdigest()
    assert capsys.readouterr().out == expected + "\n"
    assert archives.source_digest(root) == expected
    trials = list(archives.iter_trials(root))
    assert trials == [
        (1, pose, target, root / DAY / "subj_0001" / f"head_pose_{pose}" / target / NEW)
        for pose in ("left", "middle", "right")
        for target in ("h2", "h5")
    ]
    actual = {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and p.name != "files.json"
    }
    assert actual == wanted
    manifest = json.loads((root / TRIAL / "files.json").read_bytes())
    assert manifest["source"]["versions"] == [OLD, NEW]
    assert manifest["source"]["files"]["rgb_video.mp4"] == [
        MEMBER,
        len(wanted[MEMBER]),
        zlib.crc32(wanted[MEMBER]),
    ]
    assert manifest["hashes"]["rgb_video.mp4"] == hashlib.sha256(wanted[MEMBER]).hexdigest()
    with pytest.raises(FileExistsError):
        archives.stage(path.parent, root)
    assert (root / MEMBER).read_bytes() == wanted[MEMBER]


@pytest.mark.parametrize("field", ["bytes", "sha256"])
def test_all_archives_verified_before_any_zip_open(bundle, monkeypatch, field):
    path, root, _ = bundle
    later = path.with_name("2025-01-02.zip")
    later.write_bytes(b"uncertain data")
    bad = _entry(later, 2)
    bad[field] = 1 if field == "bytes" else "0" * 64
    archives._INDEX.write_text(json.dumps([_entry(path, 1), bad]), "ascii")
    monkeypatch.setattr(zipfile, "ZipFile", lambda *_: pytest.fail("Unverified ZIP opened"))
    with pytest.raises(ValueError, match="mismatch"):
        archives.stage(path.parent, root)
    assert not root.exists()


@pytest.mark.parametrize(
    "extra", ["../escape", "C:/escape", "/escape", "folder\\escape", "sub/../../escape"]
)
def test_unsafe_member_never_extracted(bundle, extra):
    path, root, _ = bundle
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr(extra, b"unsafe")
    # ZipInfo normalizes backslashes on Windows. Exercise a literal backslash in both headers.
    if "\\" in extra:
        path.write_bytes(path.read_bytes().replace(b"folder/escape", extra.encode("ascii")))
    archives._INDEX.write_text(json.dumps([_entry(path, 1)]), "ascii")
    with pytest.raises(ValueError, match="Unsafe archive path"):
        archives.stage(path.parent, root)
    assert not root.exists() and not (root.parent / "escape").exists()


def test_multiple_dates_and_reformatted_manifest_keep_the_same_digest(bundle):
    path, root, wanted = bundle
    later = path.with_name("2025-01-02.zip")
    with zipfile.ZipFile(later, "w") as archive:
        for key, data in wanted.items():
            archive.writestr(key.replace(DAY, later.stem).replace("subj_0001", "subj_0002"), data)
    archives._INDEX.write_text(json.dumps([_entry(path, 1), _entry(later, 2)]), "ascii")
    digest = archives.stage(path.parent, root)
    marker = root / TRIAL / "files.json"
    marker.write_text(json.dumps(json.loads(marker.read_bytes()), indent=4), "ascii")
    assert archives.source_digest(root) == digest
    assert [item[0] for item in archives.iter_trials(root)] == [1] * 6 + [2] * 6
    marker.write_bytes(b'{"hashes": {}, ' + marker.read_bytes()[1:])
    with pytest.raises(ValueError, match="Duplicate manifest key"):
        archives.source_digest(root)


def test_bad_crc_during_extraction_does_not_publish_partial_data(bundle):
    path, root, wanted = bundle
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        for key, data in wanted.items():
            archive.writestr(key, data)
    damaged = wanted[MEMBER][:-1] + b"!"
    path.write_bytes(path.read_bytes().replace(wanted[MEMBER], damaged))
    archives._INDEX.write_text(json.dumps([_entry(path, 1)]), "ascii")
    with pytest.raises(zipfile.BadZipFile, match="CRC"):
        archives.stage(path.parent, root)
    assert not root.exists()


@pytest.mark.parametrize("case", ["duplicate", "incomplete", "link", "too small", "missing"])
def test_invalid_archive_leaves_no_publication(bundle, case):
    path, root, wanted = bundle
    with zipfile.ZipFile(path, "w") as archive:
        for key, value in wanted.items():
            if key == MEMBER and case == "link":
                link = zipfile.ZipInfo(key)
                link.create_system = 3
                link.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(link, b"../../elsewhere")
            elif key == MEMBER and case == "too small":
                archive.writestr(key, b"x")
            elif not (case == "missing" and key.startswith(TRIAL)):
                archive.writestr(key, value)
        if case == "duplicate":
            with pytest.warns(UserWarning, match="Duplicate"):
                archive.writestr(MEMBER, wanted[MEMBER])
        if case == "incomplete":
            archive.writestr(f"{PREFIX}/1700000000003/rgb_video.mp4", wanted[MEMBER])
    archives._INDEX.write_text(json.dumps([_entry(path, 1)]), "ascii")
    with pytest.raises(ValueError):
        archives.stage(path.parent, root)
    assert not root.exists()


@pytest.mark.parametrize(
    "field", ["sha256", "crc", "size", "path", "versions", "content", "extra", "missing"]
)
def test_staged_bytes_and_manifest_must_agree(bundle, field):
    path, root, _ = bundle
    archives.stage(path.parent, root)
    folder = root / TRIAL
    marker = folder / "files.json"
    meta = json.loads(marker.read_bytes())
    row = meta["source"]["files"][LABEL]
    match field:
        case "sha256":
            meta["hashes"][LABEL] = "f" * 64
        case "crc":
            row[2] ^= 1
        case "size":
            row[1] += 1
        case "path":
            row[0] = "../../other.npy"
        case "versions":
            meta["source"]["versions"].append("9999999999999")
        case "content":
            data = (folder / LABEL).read_bytes()
            (folder / LABEL).write_bytes(data[:-1] + b"x")
        case "extra":
            (folder / "unexpected.npy").write_bytes(b"extra")
        case "missing":
            (folder / "head_poses.npy").unlink()
    marker.write_text(json.dumps(meta, sort_keys=True), "ascii")
    with pytest.raises(ValueError):
        next(archives.iter_trials(root))
    with pytest.raises(ValueError):
        archives.source_digest(root)
