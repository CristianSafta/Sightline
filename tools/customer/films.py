"""Build silent MP4s without mixing information across the controlled cut."""

from __future__ import annotations

from fractions import Fraction
from io import BytesIO

import av
from PIL import Image

from tools.customer.trial import PUBLIC, SOURCE, TAILS, check, dump, load, sha, write
from tools.scene.customer.timing import FPS, PREFIX, SLOTS, TAIL, controls, file

TICK = Fraction(1, FPS)


def encode(paths, source=SOURCE):
    # No temporal prediction crosses the join. Keep the first segment of each
    # clip and the complete corresponding ending bit-identical across pairings.
    data = BytesIO()
    with av.open(data, "w", format="mp4") as dest:
        stream = dest.add_stream("libx264", rate=FPS)
        stream.codec_context.width, stream.codec_context.height = 1280, 720
        stream.codec_context.pix_fmt = "yuv420p"
        stream.codec_context.thread_count = 2
        stream.codec_context.max_b_frames = 0
        stream.codec_context.gop_size = 32
        stream.codec_context.options = {"crf": "20", "preset": "medium"}
        for i, path in enumerate(paths):
            with Image.open(source / path) as image:
                raw = av.VideoFrame.from_image(image)
            raw.pts = i
            raw.time_base = TICK
            dest.mux(stream.encode(raw))
        dest.mux(stream.encode(None))
    return data.getvalue()


def combine(opening, ending):
    output = BytesIO()
    with av.open(output, "w", format="mp4") as dest:
        index = 0
        stream = None
        extra = None
        for fragment in [opening, ending]:
            with av.open(BytesIO(fragment)) as src:
                video = src.streams.video[0]
                if stream is None:
                    extra = video.codec_context.extradata
                    stream = dest.add_stream_from_template(video)
                else:
                    check(extra == video.codec_context.extradata, "H.264 configuration changed")
                for j, packet in enumerate(src.demux(video)):
                    if packet.pts is None:
                        continue
                    check(packet.pts == packet.dts and (j or packet.is_keyframe), "Unsafe join")
                    packet.pts = packet.dts = index
                    packet.duration = 1
                    packet.time_base = TICK
                    packet.stream = stream
                    dest.mux(packet)
                    index += 1
    return output.getvalue()


def decoded(data):
    with av.open(BytesIO(data)) as src:
        check(len(src.streams) == 1, "Unexpected stream")
        stream = src.streams.video[0]
        stream.codec_context.thread_count = 2
        check(stream.average_rate == FPS and stream.frames == PREFIX + TAIL, "Wrong timing")
        check(
            stream.codec_context.width == 1280 and stream.codec_context.height == 720, "Wrong image size"
        )
        values = []
        for i, frame in enumerate(src.decode(stream)):
            check(frame.pts * frame.time_base == i * TICK, "Presentation time drift")
            values.append(sha(frame.to_ndarray(format="yuv420p").tobytes()))
        check(len(values) == PREFIX + TAIL, "Early end")
        return values


def inspect(data, prefixes, endings, look, case):
    values = decoded(data)
    check(prefixes.setdefault(look, values[:PREFIX]) == values[:PREFIX], "Different opening")
    check(endings.setdefault(case, values[PREFIX:]) == values[PREFIX:], "Different ending")


def make(source=SOURCE, public=PUBLIC):
    starts = {k: encode([file("look" + k, i) for i in range(PREFIX)], source) for k in SLOTS}
    docs, prefixes, endings = {}, {}, {}
    for tail, paths in controls().items():
        ending = encode(paths, source)
        for look in SLOTS:
            data = combine(starts[look], ending)
            episode = f"{look}-{tail}"
            inspect(data, prefixes, endings, look, tail)
            path = public / f"visit-{episode}.mp4"
            write(path, data)
            docs[episode] = {"file": path.name, "sha256": sha(data)}
            print(path.name, len(data), flush=True)
    check(len(docs) == len(TAILS) * 2 and prefixes["A"] != prefixes["B"], "Missing film")
    target = public / "films.json"
    if target.exists():
        partial = load(target)
        check(partial.items() <= docs.items(), "Different movie manifest")
        if partial == docs:
            return
    staged = target.with_suffix(".pending")
    dump(staged, docs)
    staged.replace(target)


if __name__ == "__main__":
    make()
