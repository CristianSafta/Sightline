"""Encode length-prefixed frames from the local, network-disabled tour compositor."""

import argparse
import struct
import sys
from fractions import Fraction
from pathlib import Path

import av
from av.video.reformatter import VideoReformatter

RATE = 24
WIDTH, HEIGHT = 1920, 1080
OUTPUT = Path(__file__).resolve().parents[1] / "release" / "Sightline-tour.mp4"


def encode(count, target):
    target.parent.mkdir(exist_ok=True, parents=True)
    temp = target.with_suffix(".partial.mp4")
    decoder = av.CodecContext.create("mjpeg", "r")
    decoder.thread_count = 1
    converter = VideoReformatter()
    with av.open(str(temp), "w", options={"movflags": "+faststart"}) as mux:
        mux.metadata["title"] = "Sightline | What happens after a look?"
        stream = mux.add_stream("libx264", rate=RATE)
        stream.codec_context.width = WIDTH
        stream.codec_context.height = HEIGHT
        stream.codec_context.pix_fmt = "yuv420p"
        stream.codec_context.thread_count = 4
        stream.codec_context.options = {
            "crf": "18",
            "preset": "medium",
            "x264-params": "keyint=120:colorprim=bt709:transfer=bt709:colormatrix=bt709",
        }
        for n in range(count):
            (size,) = struct.unpack(">I", sys.stdin.buffer.read(4))
            if not 0 < size < 12_000_000:
                raise ValueError("Invalid frame size.")
            buf = sys.stdin.buffer.read(size)
            if len(buf) != size:
                raise ValueError("Partial frame.")
            (frame,) = decoder.decode(av.Packet(buf))
            if (frame.width, frame.height) != (WIDTH, HEIGHT):
                raise ValueError("Unexpected frame resolution.")
            yuv = converter.reformat(
                frame,
                format="yuv420p",
                src_colorspace="ITU601",
                dst_colorspace="ITU709",
                src_color_range="JPEG",
                dst_color_range="MPEG",
            )
            # Still-image decoders mark every JPEG as an intra frame. Let x264
            # choose the cadence so adjacent screenshots can share their content.
            yuv.pict_type = av.video.frame.PictureType.NONE
            yuv.key_frame = False
            yuv.pts = n
            yuv.time_base = Fraction(1, RATE)
            for packet in stream.encode(yuv):
                mux.mux(packet)
        for packet in stream.encode(None):
            mux.mux(packet)
    if sys.stdin.buffer.read(1):
        raise ValueError("Excess frames.")
    with av.open(str(temp)) as movie:
        stream = movie.streams.video[0]
        if len(movie.streams) != 1 or stream.average_rate != RATE or stream.frames != count:
            raise ValueError("Unexpected timeline or streams.")
        actual = keyframes = 0
        for frame in movie.decode(stream):
            if frame.pts * frame.time_base * RATE != actual:
                raise ValueError(f"Frame {actual} arrived out of order.")
            actual += 1
            keyframes += int(frame.key_frame)
        if actual != count:
            raise ValueError("Incomplete stream.")
        if count > 120 and keyframes * 4 > actual:
            raise ValueError("An unexpected number of frames use intra coding.")
    temp.replace(target)
    print(
        f"Decoded and checked {count} frames, {count / RATE:.2f} s at 24 fps. {target.stat().st_size / 1e6:.2f} MB."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--frames", type=int, required=True)
    cli.add_argument("--out", type=Path, default=OUTPUT)
    args = cli.parse_args()
    encode(args.frames, args.out)
