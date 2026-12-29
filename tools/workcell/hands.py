"""Run the same frozen hand model with and without a tracking history."""

from __future__ import annotations

import json
from contextlib import ExitStack

from tools.workcell.source import DATA, FPS, PROTOCOL, WEIGHTS, frames, verify


def run():
    import mediapipe as mp
    import numpy as np

    vision = mp.tasks.vision
    with ExitStack() as stack:
        modes = (vision.RunningMode.IMAGE, vision.RunningMode.VIDEO)
        detector, tracker = (
            stack.enter_context(
                vision.HandLandmarker.create_from_options(
                    vision.HandLandmarkerOptions(
                        base_options=mp.tasks.BaseOptions(model_asset_path=str(DATA / WEIGHTS)),
                        running_mode=mode,
                        num_hands=1,
                    )
                )
            )
            for mode in modes
        )
        for i, rgb in frames():
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
            pair = []
            for result in (
                detector.detect(image),
                tracker.detect_for_video(image, round(i * 1000 / FPS)),
            ):
                if not result.hand_landmarks:
                    pair.append(None)
                else:
                    hand = result.hand_landmarks[0]
                    pair.append([(hand[4].x + hand[8].x) * 320, (hand[4].y + hand[8].y) * 180])
            yield pair


def main():
    verify()
    predictions = list(run())
    out = DATA / "hands.json"
    out.write_bytes(
        (
            json.dumps(
                {"protocol": PROTOCOL, "points": predictions}, separators=(",", ":"), allow_nan=False
            )
            + "\n"
        ).encode()
    )
    print("Completed both hand passes over", len(predictions), "frames")


if __name__ == "__main__":
    main()
