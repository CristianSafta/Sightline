"""End-to-end visits with generated color frames, no cameras or personal media."""

import csv
import hashlib
import json
from fractions import Fraction
from functools import cache
from io import BytesIO
from zipfile import ZipFile

import av
import pytest
from PIL import Image, ImageChops

from tools.visit_pilot.packet_frames import archive, decode
from tools.visit_pilot.packets import MASK_FIELDS, main, preflight, prepare, verify
from tools.visit_pilot.study import REFERENCE_ROLES, forms, plan, roster, seal

PRACTICE = "practice"
BOX = (6, 8, 30, 16)


@cache
def clip(
    color,
    *,
    rate=25,
    frames=None,
    skip=None,
    rotate=0,
    shift=0,
    size=(48, 32),
    title="Private title",
    sound=False,
):
    data = BytesIO()
    with av.open(data, "w", format="mp4") as output:
        output.metadata["title"] = title
        video = output.add_stream("libx264", rate=rate)
        codec = video.codec_context
        codec.width, codec.height = size
        codec.pix_fmt = "yuv420p"
        codec.thread_count = 1
        codec.options = {"preset": "ultrafast", "crf": "8"}
        if rotate:
            video.set_display_rotation(rotate)
        if sound:
            audio = output.add_stream("aac", rate=8000)
            audio.codec_context.layout = "mono"
            chunk = av.AudioFrame(format="s16", layout="mono", samples=1024)
            chunk.sample_rate = 8000
            chunk.pts = 0
            chunk.planes[0].update(bytes(chunk.planes[0].buffer_size))
            for packet in audio.encode(chunk):
                output.mux(packet)
            for packet in audio.encode(None):
                output.mux(packet)
        for i in range(frames if frames is not None else round(rate * 6)):
            if i == skip:
                continue
            image = Image.new("RGB", size, ((i * 5) % 256, color, 180))
            frame = av.VideoFrame.from_image(image)
            frame.pts, frame.time_base = i + shift, Fraction(1, rate)
            for packet in video.encode(frame):
                output.mux(packet)
        for packet in video.encode(None):
            output.mux(packet)
    return data.getvalue()


def csv_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows(rows)


def mask_file(root, rows):
    csv_rows(root / "private" / "practice-masks.csv", [MASK_FIELDS, *rows])


def seed(root, split, count=2, *, late=True, sealed=True):
    routes = roster(root, split)[1]
    private = root / "private"
    source = private / (split + "-clips")
    source.mkdir()
    csv_rows(
        private / (split + "-status.csv"),
        [
            ["capture", "status"],
            *([r["capture"], "Y" if i < count else "M"] for i, r in enumerate(routes)),
        ],
    )
    for role in REFERENCE_ROLES:
        fields = forms(late)[role]
        csv_rows(
            root / split / (role + ".csv"),
            [[role + "_id", *fields], *([r[role], *(["U"] * len(fields))] for r in routes)],
        )
    if sealed:
        seal(root, split)
    for i, r in enumerate(routes[:count]):
        (source / (r["capture"] + ".mp4")).write_bytes(clip(60 + 90 * i, sound=i == 0))
    return routes[:count]


@pytest.fixture
def packet_dir(tmp_path_factory):
    # Leave room for the nested role packets under a long Windows temp path.
    return tmp_path_factory.mktemp("vp")


@pytest.fixture
def pilot(packet_dir):
    root = packet_dir / "test household"
    plan(root, 1, 1, late=True, synthetic=True)
    return root, seed(root, PRACTICE)


def snapshot(root):
    return {
        p.relative_to(root): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest())
        for p in root.rglob("*")
        if p.is_file()
    }


def packet_images(path, n):
    with ZipFile(path) as z:
        names = [f"{path.stem}/{i}.png" for i in range(1, n + 1)]
        assert z.namelist() == names and not z.comment
        frames = []
        for entry in z.infolist():
            assert entry.date_time == (1980, 1, 1, 0, 0, 0) and not entry.extra and not entry.comment
            with Image.open(BytesIO(z.read(entry))) as image:
                assert image.format == "PNG" and image.mode == "RGB" and not image.info
                frames.append(image.copy())
        return frames


def test_blind_capture_contents_and_read_only_verification(pilot, capsys):
    root, rows = pilot
    mask_file(root, [[r["capture"], *BOX, "Y"] for r in rows])
    before = snapshot(root)
    main(["prepare", str(root), "--split", PRACTICE, "--head"])
    bundle = root / "private" / "practice-packets"
    private = json.loads((bundle / "manifest.json").read_bytes())
    assert private["synthetic"] and private["split"] == PRACTICE
    assert "test household" not in str(private) and "Private title" not in str(private)
    roles = bundle / "roles"
    assert {p.name for p in roles.iterdir()} == {"opening", "hand", "later", "head"}
    for row in rows:
        record = private["visits"][row["capture"]]
        assert [s["index"] for s in record["samples"]] == [12, 56, 69, 94, 137]
        assert [s["actual_us"] for s in record["samples"]] == [
            480000,
            2240000,
            2760000,
            3760000,
            5480000,
        ]
        raw = (root / "private" / "practice-clips" / (row["capture"] + ".mp4")).read_bytes()
        assert b"Private title" in raw and hashlib.sha256(raw).hexdigest() == record["source_sha256"]
        with av.open(BytesIO(raw)) as original:
            frames = {
                i: f.to_image()
                for i, f in enumerate(original.decode(video=0))
                if i in {12, 56, 69, 94, 137}
            }
        images = {}
        for role in ("opening", "hand", "later", "head"):
            path = roles / role / (row[role] + ".zip")
            body = path.read_bytes()
            assert b"Private title" not in body
            assert all(code.encode() not in body for k, code in row.items() if k not in (role, "split"))
            assert record["packets"][role] == dict(
                code=row[role], sha256=hashlib.sha256(body).hexdigest()
            )
            images[role] = packet_images(path, 4 if role == "hand" else 1)
        assert images["opening"][0] == frames[12]
        assert images["hand"] == [frames[i] for i in [56, 69, 94, 137]]
        assert images["later"] == [frames[56]]
        masked = images["head"][0]
        assert ImageChops.difference(images["opening"][0], masked).getbbox() == BOX
        assert masked.crop(BOX).getbbox() is None
    after = snapshot(root)
    assert before.items() <= after.items()
    main(["verify", str(root), "--split", PRACTICE])
    with pytest.raises(ValueError, match="already exists"):
        prepare(root, PRACTICE, head=True)
    assert after == snapshot(root)
    output = capsys.readouterr()
    assert "Verified 2" in output.out and not output.err
    assert all(r["capture"] not in output.out for r in rows)


def test_short_deck_without_optional_roles(packet_dir):
    root = packet_dir / "pilot"
    plan(root, 1, 1, synthetic=True)
    rows = seed(root, PRACTICE, 1, late=False)
    assert prepare(root, PRACTICE) == (1, ["opening", "hand"])
    assert {p.name for p in (root / "private" / "practice-packets" / "roles").iterdir()} == {
        "opening",
        "hand",
    }
    csv_rows(root / PRACTICE / "opening.csv", [["opening_id", "look"], [rows[0]["opening"], "U"]])
    assert verify(root, PRACTICE) == (1, ["opening", "hand"])


@pytest.mark.parametrize(
    "opts,reason",
    [
        (dict(rotate=90), "rotation"),
        (dict(shift=3), "time zero"),
        (dict(skip=60), "gap"),
        (dict(frames=137), "six seconds"),
        (dict(frames=138), "six seconds"),
        (dict(frames=151), "six seconds"),
        (dict(size=(64, 32)), "Mixed frame"),
    ],
)
def test_bad_second_clip_never_publishes_partial_output(pilot, opts, reason):
    root, rows = pilot
    path = root / "private" / "practice-clips" / (rows[1]["capture"] + ".mp4")
    path.write_bytes(clip(70, **opts))
    before = snapshot(root)
    with pytest.raises(ValueError, match=reason):
        prepare(root, PRACTICE)
    assert before == snapshot(root)
    assert not (root / "private" / "practice-packets").exists()
    assert not list((root / "private").glob(".packet-stage-*"))


def test_fractional_clock_and_stale_source(packet_dir):
    path = packet_dir / "test.mp4"
    path.write_bytes(clip(64, rate=Fraction(30000, 1001)))
    details, images = decode(path)
    assert details["end_us"] == 6006000
    assert [s["index"] for s in details["samples"]] == [15, 67, 82, 112, 165]
    with pytest.raises(ValueError, match="mask"):
        archive("head", "v" + "1" * 16, images)
    with pytest.raises(ValueError, match="blank"):
        archive("head", "v" + "1" * 16, images, (0, 0, 48, 32))
    with pytest.raises(ValueError, match="role code"):
        archive("opening", "../other", images)
    path.write_bytes(b"https://invalid.example/not-a-clip")
    with pytest.raises(ValueError, match="MP4"):
        decode(path)


@pytest.mark.parametrize(
    "fault", ["missing", "extra", "unsealed", "edited", "wrong-role", "hardlink", "traversal"]
)
def test_reject_mixing_and_path_escapes(pilot, fault):
    root, rows = pilot
    source = root / "private" / "practice-clips"
    source_file = source / (rows[0]["capture"] + ".mp4")
    if fault == "missing":
        source_file.unlink()
    elif fault == "extra":
        code = roster(root, "held-out")[1][0]["capture"]
        (source / (code + ".mp4")).write_bytes(source_file.read_bytes())
    elif fault == "unsealed":
        (root / "private" / "practice.lock").unlink()
    elif fault == "edited":
        path = root / PRACTICE / "eye.csv"
        path.write_text(path.read_text().replace(",U,U", ",A,U", 1))
    elif fault == "wrong-role":
        csv_rows(
            root / PRACTICE / "opening.csv", [["opening_id", "look"], *([r["hand"], ""] for r in rows)]
        )
    elif fault == "hardlink":
        (root / "second-link.mp4").hardlink_to(source_file)
    else:
        root = root / ".." / root.name
    with pytest.raises((ValueError, FileNotFoundError)):
        prepare(root, PRACTICE)


@pytest.mark.parametrize(
    "other_split,rewrap", [(False, False), (False, True), (True, False), (True, True)]
)
def test_duplicate_evidence_even_with_new_metadata(pilot, other_split, rewrap):
    root, rows = pilot
    split = "held-out" if other_split else PRACTICE
    if other_split:
        prepare(root, PRACTICE)
        rows = seed(root, split, 1)
    if rewrap:
        (root / "private" / (split + "-clips") / (rows[-1]["capture"] + ".mp4")).write_bytes(
            clip(60, title="New wrapper")
        )
    elif not other_split:
        clips = root / "private" / "practice-clips"
        (clips / (rows[1]["capture"] + ".mp4")).write_bytes(
            (clips / (rows[0]["capture"] + ".mp4")).read_bytes()
        )
    with pytest.raises(ValueError, match="Duplicate"):
        prepare(root, split)
    assert not (root / "private" / (split + "-packets")).exists()


@pytest.mark.parametrize(
    "fault", ["bad-box", "not-checked", "tiny", "missing", "extra", "duplicate", "no-flag"]
)
def test_eye_masks_fail_closed(pilot, fault):
    root, rows = pilot
    boxes = [[r["capture"], *BOX, "Y"] for r in rows]
    if fault == "bad-box":
        boxes[0][3] = 100
    if fault == "tiny":
        boxes[0][3] = boxes[0][1] + 1
    if fault == "not-checked":
        boxes[-1][-1] = "N"
    if fault == "missing":
        boxes.pop()
    if fault == "extra":
        boxes.append([rows[0]["head"], *BOX, "Y"])
    if fault == "duplicate":
        boxes.append(boxes[0])
    mask_file(root, boxes)
    with pytest.raises(ValueError):
        prepare(root, PRACTICE, head=fault != "no-flag")
    assert not (root / "private" / "practice-packets").exists()


@pytest.mark.parametrize("fault", ["packet", "manifest", "source", "mask", "foreign", "head-swap"])
def test_verify_rejects_tampering_without_repair(pilot, fault):
    root, rows = pilot
    mask_file(root, [[r["capture"], *BOX, "Y"] for r in rows])
    prepare(root, PRACTICE, head=True)
    bundle = root / "private" / "practice-packets"
    packet = bundle / "roles" / "opening" / (rows[0]["opening"] + ".zip")
    if fault == "packet":
        packet.write_bytes(b"corrupt")
    elif fault == "manifest":
        (bundle / "manifest.json").write_bytes(b"{}")
    elif fault == "source":
        (root / "private" / "practice-clips" / (rows[0]["capture"] + ".mp4")).write_bytes(
            clip(60, title="different")
        )
    elif fault == "mask":
        mask_file(root, [[r["capture"], 6, 8, 31, 16, "Y"] for r in rows])
    elif fault == "head-swap":
        (bundle / "roles" / "head" / (rows[0]["head"] + ".zip")).write_bytes(packet.read_bytes())
    else:
        (bundle / "roles" / "opening" / "labels.txt").write_text("wrong folder")
    before = snapshot(root)
    with pytest.raises(ValueError):
        verify(root, PRACTICE)
    assert snapshot(root) == before


@pytest.mark.parametrize("late", [False, True])
def test_preflight_supplies_exact_reference_stills_and_isolated_eye_times(packet_dir, late):
    root = packet_dir / "trial"
    plan(root, 1, 1, late=late, synthetic=True)
    rows = seed(root, PRACTICE, late=late, sealed=False)
    eye = root / PRACTICE / "eye.csv"
    refs = eye.read_bytes()
    eye.write_bytes(refs.replace(b",U", b","))
    private = root / "private"
    review = private / "practice-preflight"
    main(["preflight", str(root), "--split", PRACTICE])
    assert not (root / PRACTICE / "opening.csv").exists()
    assert not (private / "practice-packets").exists()
    assert {p.name for p in (review / "roles").iterdir()} == {"view"}
    expected = ["480000", "2240000"] if late else ["480000"]
    with (review / "eye-times.csv").open(newline="") as f:
        header, *lines = csv.reader(f)
    assert header == ["eye_id", "opening_us"] + (["later_us"] if late else [])
    assert lines == sorted([r["eye"], *expected] for r in rows)
    with (review / "mask-template.csv").open(newline="") as f:
        template = list(csv.reader(f))
    assert template == [list(MASK_FIELDS), *([r["capture"], "", "", "", "", ""] for r in rows)]
    manifest = (review / "manifest.json").read_text()
    assert all(
        row[role] not in manifest for row in rows for role in ("hand", "head", "opening", "eye", "slot")
    )
    before = snapshot(root)
    main(["verify", str(root), "--split", PRACTICE, "--preflight"])
    assert before == snapshot(root)
    with pytest.raises(ValueError, match="exists"):
        preflight(root, PRACTICE)
    eye.write_bytes(refs)
    seal(root, PRACTICE)
    prepare(root, PRACTICE)
    final = private / "practice-packets"
    assert (
        json.loads((final / "manifest.json").read_bytes())["preflight_sha256"]
        == hashlib.sha256((review / "manifest.json").read_bytes()).hexdigest()
    )
    for row in rows:
        seen = packet_images(review / "roles" / "view" / (row["view"] + ".zip"), 4)
        hand = packet_images(final / "roles" / "hand" / (row["hand"] + ".zip"), 4)
        assert seen == hand
    assert verify(root, PRACTICE)[0] == 2
    (review / "eye-times.csv").write_bytes(b"missing")
    with pytest.raises(ValueError, match="changed"):
        verify(root, PRACTICE)


@pytest.mark.parametrize("fault", ["retimed", "rewrapped", "eye-times", "view", "receipt"])
def test_changed_reference_evidence_blocks_sealed_release(packet_dir, fault):
    root = packet_dir / "trial"
    plan(root, 1, 1, late=True, synthetic=True)
    rows = seed(root, PRACTICE, sealed=False)
    preflight(root, PRACTICE)
    seal(root, PRACTICE)
    private = root / "private"
    review = private / "practice-preflight"
    path = private / "practice-clips" / (rows[0]["capture"] + ".mp4")
    if fault == "retimed":
        path.write_bytes(clip(60, rate=24))
    elif fault == "rewrapped":
        path.write_bytes(clip(60, title="New title"))
    elif fault == "eye-times":
        (review / "eye-times.csv").write_bytes(b"wrong time")
    elif fault == "view":
        (review / "roles" / "view" / (rows[0]["view"] + ".zip")).write_bytes(b"other answer")
    else:
        review.with_suffix(".sha256").unlink()
    before = snapshot(root)
    with pytest.raises(ValueError):
        prepare(root, PRACTICE)
    assert before == snapshot(root) and not (private / "practice-packets").exists()


def test_preflight_blocks_duplicate_footage_before_either_split_is_sealed(packet_dir):
    root = packet_dir / "trial"
    plan(root, 1, 1, late=True, synthetic=True)
    seed(root, PRACTICE, sealed=False)
    seed(root, "held-out", sealed=False)
    preflight(root, PRACTICE)
    with pytest.raises(ValueError, match="Duplicate"):
        preflight(root, "held-out")
    assert not (root / "private" / "held-out-preflight").exists()


def test_preflight_requires_complete_status_and_releases_no_predictor(packet_dir, capsys):
    root = packet_dir / "trial"
    plan(root, 1, 1, late=True, synthetic=True)
    with pytest.raises(ValueError, match="blank"):
        preflight(root, PRACTICE)
    rows = seed(root, PRACTICE, sealed=False)
    preflight(root, PRACTICE)
    with pytest.raises(SystemExit):
        main(["prepare", str(root), "--split", PRACTICE])
    error = capsys.readouterr().err
    assert "Seal this split" in error and all(r["capture"] not in error for r in rows)
    assert not (root / "private" / "practice-packets").exists()
    seal(root, PRACTICE)
    with pytest.raises(ValueError, match="before sealing"):
        preflight(root, PRACTICE)
    with pytest.raises(ValueError, match="mask CSV"):
        prepare(root, PRACTICE, head=True)


def test_distinct_cohorts_replay_and_detect_a_changed_sibling_manifest(pilot):
    root, _ = pilot
    prepare(root, PRACTICE)
    rows = seed(root, "held-out", count=1)
    source = root / "private" / "held-out-clips" / (rows[0]["capture"] + ".mp4")
    source.write_bytes(clip(43))
    prepare(root, "held-out")
    assert verify(root, PRACTICE)[0] == 2
    manifest = root / "private" / "held-out-packets" / "manifest.json"
    manifest.write_bytes(b"{}")
    with pytest.raises(ValueError, match="changed"):
        verify(root, PRACTICE)
