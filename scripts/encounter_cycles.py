"""Rebuild two repeat-reach controls locally from the original, audited 3D shopper."""

import hashlib
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import av
import numpy as np
from PIL import Image, ImageDraw

from tools.scene.customer import audit

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "demo" / "customer"
DESTINATION = ROOT / ".local" / "encounter-cycles"
CASES = ("case-01", "case-02")
FPS, SIZE, FRAMES = 12, (1280, 720), 216
ATTEMPTS = ((1500, 3000), (7000, 9000))
PEAKS = ((2000, 2500), (7583, 8417))
THIRD = (12500, 18000)
OFF_SEAT = (14000, 16500)
# First and last closed grip frames F67 and F136, sampled on the even ticks.
GRIP = (13833, 16750)
SHOT_TICKS = (12, 27, 41, 94, 112, 166, 183, 211)


def require(truth, message):
    if not truth:
        raise ValueError(message)


def scan(slot, half):
    # Ease from neutral to a small head turn and back, keeping both hands down.
    turns = [("look" + slot, i) for i in range(35, 35 - half, -1)]
    return turns + turns[::-1]


def approach(steps, hold):
    outbound = [("reachA", i) for i in range(steps)]
    return outbound + [("reachA", steps)] * hold + outbound[::-1]


def timeline(case):
    """All source poses before sampling. A movement index maps to F36 + index."""
    require(case in CASES, "Unknown control.")
    stop = 56 if case == CASES[0] else 35
    final = [("reachA", min(i, 131 - i, stop)) for i in range(132)]
    return [
        [("lookA", i) for i in range(36)],
        approach(12, 12),
        scan("B", 24),
        scan("A", 24),
        approach(14, 20),
        scan("A", 21),
        scan("B", 21),
        final,
    ]


def verify_poses(data, case):
    segments = timeline(case)
    order = data["order"]
    ids = [[order[name][i] for name, i in segment] for segment in segments]
    rest = order["reachA"][0]
    require(
        all(a[-1] == b[0] == rest for a, b in zip(ids[:-1], ids[1:], strict=True)),
        "Movements must meet at the same neutral pose.",
    )
    poses = [data["poses"][i] for segment in ids for i in segment]
    require(len(poses) == FRAMES * 2, "Expected exactly 18 seconds.")
    upper = [p["drinks"]["A"] for p in poses]
    lower = [p["drinks"]["B"] for p in poses]
    require(all(row["seat"] and not row["grip"] for row in lower), "Unexpected lower can movement.")
    require(
        [i for i, row in enumerate(upper) if not row["seat"]]
        == (list(range(336, 396)) if case == CASES[0] else []),
        "Wrong time off shelf.",
    )
    require(
        [i for i, row in enumerate(upper) if row["grip"]] == list(range(331, 401)),
        "Unexpected grasp time.",
    )
    early = poses[:300]
    gap_px = min(p["drinks"]["A"]["box"][0] - p["hand_box"][2] for p in early)
    gap_mm = min(p["drinks"]["A"]["gap_mm"][0] for p in early)
    require(gap_px > 9 and gap_mm > 85, "The first two reaches must stop visibly short.")
    return {"minimum_hand_gap_px": round(gap_px, 2), "minimum_sampled_gap_mm": round(gap_mm, 2)}


def frame_map(case):
    order = []
    for segment in timeline(case):
        for name, i in segment:
            if name == "reachA":
                order.append(("A-reachA", 36 + i))
            else:
                order.append((name[-1] + "-reachA", i))
    return order[::2]


def sources():
    files = json.loads((SOURCES / "films.json").read_bytes())
    needed = {ref for case in CASES for ref in frame_map(case)}
    pixels = {}
    for key in ("A-reachA", "B-reachA"):
        src = SOURCES / ("visit-" + key + ".mp4")
        require(
            hashlib.sha256(src.read_bytes()).hexdigest() == files[key]["sha256"], "Unexpected render."
        )
        with av.open(src) as video:
            track = video.streams.video[0]
            codec = track.codec_context
            require(track.average_rate == 24 and (codec.width, codec.height) == SIZE, "Wrong input.")
            for i, frame in enumerate(video.decode(video=0)):
                if (key, i) in needed:
                    require(
                        frame.pts * frame.time_base == Fraction(i, 24), "Unexpected presentation time."
                    )
                    pixels[key, i] = frame.to_ndarray(format="yuv420p")
    require(pixels.keys() == needed, "Missing source pose.")
    return pixels


def encode(path, case, pixels):
    with av.open(path, mode="w", format="mp4", options={"movflags": "+faststart"}) as out:
        stream = out.add_stream("libx264", rate=FPS)
        codec = stream.codec_context
        codec.width, codec.height = SIZE
        codec.pix_fmt = "yuv420p"
        codec.thread_count = 2
        # Future frames must not influence the encoded common prefix.
        codec.options = {
            "crf": "15",
            "preset": "veryfast",
            "tune": "zerolatency",
            "g": str(FPS),
            "sc_threshold": "0",
        }
        for tick, ref in enumerate(frame_map(case)):
            frame = av.VideoFrame.from_ndarray(pixels[ref], format="yuv420p")
            frame.time_base = Fraction(1, FPS)
            frame.pts = tick
            out.mux(stream.encode(frame))
        out.mux(stream.encode())


def check_can(frame, moved):
    """A second, image-space check for this one rig, camera and red can."""
    band = frame.to_ndarray(format="rgb24")[211:350]
    red = (band[:, :, 0] > 130) & (band[:, :, 1] < 72) & (band[:, :, 2] < 93)
    # Allow occlusion by a grasping hand, including in the seated condition.
    in_hand = red[:, 655:732].mean()
    on_shelf = red[:, 756:818].mean()
    require((in_hand - on_shelf if moved else on_shelf - in_hand) > 0.05, "Unexpected red can position.")


def check_video(path, case, sheet):
    hashes = []
    previous = None
    joins = set(np.cumsum([len(part) // 2 for part in timeline(case)[:-1]]))
    seam_errors = []
    with av.open(path) as movie:
        track = movie.streams.video[0]
        codec = track.codec_context
        require(
            len(movie.streams) == 1
            and track.average_rate == FPS
            and (codec.width, codec.height) == SIZE
            and track.duration * track.time_base == 18,
            "Unexpected video tracks or clock.",
        )
        for i, frame in enumerate(movie.decode(video=0)):
            require(frame.pts * frame.time_base == Fraction(i, FPS), "Misplaced frame.")
            pixels = frame.to_ndarray(format="yuv420p")
            hashes.append(hashlib.sha256(pixels).digest())
            # The shared neutral pose is verified above at 24 Hz. At 12 Hz,
            # a movement's last included frame is one source tick before rest.
            region = pixels[60:710, 310:840]
            if i in joins:
                seam_errors.append(float(np.abs(region.astype(np.int16) - previous).mean()))
            previous = region
            if i in (27, 94, 166, 183, 206):
                check_can(frame, case == CASES[0] and i == 183)
            if i in SHOT_TICKS:
                idx = SHOT_TICKS.index(i)
                image = (
                    frame.to_image()
                    .crop((260, 30, 930, 715))
                    .resize((290, 296), Image.Resampling.LANCZOS)
                )
                draw = ImageDraw.Draw(image)
                draw.rectangle((0, 0, 99, 20), fill="#13233a")
                draw.text((5, 3), f"{case}   {i / FPS:.2f} s", fill="white")
                sheet.paste(image, ((idx % 4) * 290, (idx // 4 + 2 * CASES.index(case)) * 296))
    require(len(hashes) == FRAMES and len(seam_errors) == 7, "Incorrect video length.")
    require(max(seam_errors) < 3, "Visible change at a join.")
    return hashes, round(max(seam_errors), 3)


def build(directory=DESTINATION):
    audit.verify()
    data = json.loads((audit.HERE / "audit.json").read_bytes())
    geometry = {case: verify_poses(data, case) for case in CASES}
    pixels = sources()
    directory.mkdir(parents=True, exist_ok=True)
    manifest = {
        "synthetic": True,
        "width": SIZE[0],
        "height": SIZE[1],
        "fps": FPS,
        "duration_ms": 18000,
        "intervals": "Integer milliseconds from start, ending just before the second timestamp.",
        "target": "upper red can",
        "empty_reaches_ms": ATTEMPTS,
        "extended_holds_ms": PEAKS,
        "third_excursion_ms": THIRD,
        "grip_ms": GRIP,
        "cases": {},
    }
    sheet = Image.new("RGB", (1160, 1184))
    hashes = []
    with TemporaryDirectory(dir=directory) as temp:
        root = Path(temp)
        for case in CASES:
            path = root / f"{case}.mp4"
            encode(path, case, pixels)
            frames, seam = check_video(path, case, sheet)
            hashes.append(frames)
            manifest["cases"][case] = {
                "path": path.name,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "off_seat_ms": OFF_SEAT if case == CASES[0] else None,
                "expected": ["attempt", "attempt", "lift", "return"]
                if case == CASES[0]
                else ["attempt", "attempt", "touch"],
                "max_join_luma_error": seam,
                **geometry[case],
            }
        different = [i for i, (a, b) in enumerate(zip(*hashes, strict=True)) if a != b]
        require(different and different[0] == 168 and 183 in different, "Wrong shared prefix.")
        manifest["shared_decoded_frames"] = different[0]
        sheet.save(root / "contact.png")
        (root / "fixture.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        # Existing outputs are never replaced. A repeat run must reproduce them.
        for path in root.iterdir():
            dest = directory / path.name
            if dest.exists():
                require(
                    path.read_bytes() == dest.read_bytes(),
                    f"Existing {dest.name} differs from this build.",
                )
            else:
                with dest.open("xb") as f:
                    f.write(path.read_bytes())
    return manifest


def score(case, events):
    """Score accepted event dictionaries. Product attribution requires a separate text review."""
    require(case in CASES, "Unknown control.")
    if events is None:
        return {"assessed": False, "two_attempts": False, "third_outcome": False, "third_timing": False}
    stats = Counter(e["kind"] for e in events)

    def times(kind):
        return sorted(e["ms"] for e in events if e["kind"] == kind)

    def inside(time, window):
        return window[0] <= time < window[1]

    def matched(windows):
        return sum(any(inside(ms, w) for ms in times("attempt")) for w in windows)

    touches = times("touch")
    lifts, returns = times("lift"), times("return")
    outcome = not any(stats[k] for k in ("held", "drop", "restock", "misplaced", "basket"))
    if case == CASES[0]:
        outcome = (
            outcome
            and len(lifts) == len(returns) == 1
            and lifts[0] < returns[0]
            and inside(lifts[0], THIRD)
            and inside(returns[0], THIRD)
        )
        timing = outcome and inside(lifts[0], OFF_SEAT) and returns[0] >= OFF_SEAT[1]
    else:
        outcome = outcome and not lifts and not returns and any(inside(t, THIRD) for t in touches)
        timing = outcome and any(inside(t, GRIP) for t in touches)
    return {
        "assessed": True,
        "attempts": stats["attempt"],
        "attempt_windows": matched(ATTEMPTS),
        "attempt_holds": matched(PEAKS),
        "two_attempts": stats["attempt"] == 2 and matched(ATTEMPTS) == 2,
        "early_touch_or_lift": sum(ms < THIRD[0] for ms in touches + lifts),
        "third_outcome": outcome,
        "third_timing": timing,
    }


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
