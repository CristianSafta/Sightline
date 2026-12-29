"""Make private 20 s or shorter tests by copying H.264 packets, then compare decoded samples."""

import argparse
from hashlib import file_digest, sha256
from itertools import islice, pairwise

import av

from tools.merl.prepare import BASE, require, save
from tools.shelf_events.predict import SESSIONS, SOURCE, stamp
from tools.shelf_events.train import HOME

PROTOCOL = "654381289dbf4b8b8d8e8c957d901662303af995bc99626b39487eaa6a78582a"
FOLDER = HOME / "short"
MANIFEST = FOLDER / "manifest.json"


def boundaries(keys, n):
    """Group complete runs in pairs without creating an unreadable final sliver."""
    require(
        keys and keys[0] == 0 and keys == sorted(set(keys)) and keys[-1] < n, "Unexpected key frames"
    )
    starts = keys[::2]
    if n - starts[-1] < 18:
        require(len(starts) > 1, "Source too short")
        starts[-1] = keys[-2]
    ranges = list(pairwise([*starts, n]))
    require(all(18 <= b - a <= 600 for a, b in ranges), "Clip outside browser limits")
    return ranges


def pixels(frames, first, n):
    hasher = sha256()
    count = 0
    for f in islice(frames, n):
        require(f.pts * f.time_base * 30 == first + count, "Unexpected decoded timestamp")
        require(f.format.name == "yuv420p" and (f.width, f.height) == (920, 680), "Wrong decoded format")
        hasher.update(f.to_ndarray(format="yuv420p"))
        count += 1
    require(count == n, "Truncated clip")
    return hasher.hexdigest()


def packet_groups(packets, stream):
    n = len(packets)
    require(stream.name == "h264" and stream.frames == n and stream.average_rate == 30, "Wrong source")
    keys = [i for i, p in enumerate(packets) if p.is_keyframe]
    groups = boundaries(keys, n)
    for a, b in groups:
        ticks = sorted(p.pts * stream.time_base * 30 for p in packets[a:b])
        require(ticks == list(range(a, b)), "Key frame does not delimit a complete run")
    return groups


def save_clip(path, stream, packets):
    if path.exists():
        return
    start = packets[0].pts
    with path.open("xb") as fp, av.open(fp, "w", format="mp4") as dest:
        target = dest.add_stream_from_template(stream)
        target.time_base = stream.time_base
        for p in packets:
            p.pts -= start
            p.dts -= start
            p.stream = target
            dest.mux(p)


def session(key, offset, folder):
    p, s = key
    path = BASE / f"{p}_{s}_crop.mp4"
    with path.open("rb") as f:
        video = file_digest(f, "sha256").hexdigest()
    clips = []
    with av.open(str(path)) as source, av.open(str(path)) as raw:
        original = raw.streams.video[0]
        original.codec_context.thread_count = 1
        decoded = raw.decode(original)
        stream = source.streams.video[0]
        packets = [p for p in source.demux(stream) if p.size]
        groups = packet_groups(packets, stream)
        for j, (a, b) in enumerate(groups):
            name = f"part-{offset + j:04d}.mp4"
            out = folder / name
            save_clip(out, stream, packets[a:b])
            expected = pixels(decoded, a, b - a)
            with av.open(str(out)) as check:
                item = check.streams.video[0]
                item.codec_context.thread_count = 1
                require(
                    len(check.streams) == 1 and item.average_rate == 30 and item.frames == b - a,
                    "Bad fragment",
                )
                actual = check.decode(item)
                require(
                    expected == pixels(actual, 0, b - a) and next(actual, None) is None,
                    "Not pixel identical",
                )
            with out.open("rb") as f:
                hashed = file_digest(f, "sha256").hexdigest()
            clips.append(dict(file=name, start=a, count=b - a, pixels=expected, sha=hashed))
        require(next(decoded, None) is None, "Extra source frames")
    return dict(key=key, video=video, clips=clips)


def prepare(folder=FOLDER):
    require(PROTOCOL == stamp(SOURCE / "docs/edge-browser-protocol.md"), "Different cut protocol")
    folder.mkdir(exist_ok=True, parents=True)
    total = ix = 0
    records = []
    for session_key in SESSIONS:
        row = session(session_key, ix, folder)
        total += sum(q["count"] for q in row["clips"])
        ix += len(row["clips"])
        records.append(row)
        print(
            "Checked",
            len(records),
            "of 28 recordings",
            ix,
            "clips",
            total,
            "decoded pictures",
            flush=True,
        )
    require(total == 115662, "Unexpected source length")
    save(folder / MANIFEST.name, dict(protocol=PROTOCOL, recordings=records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prepare", action="store_true", required=True, help="Write or verify private test clips"
    )
    parser.parse_args()
    prepare()
