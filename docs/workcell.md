# A look can leave before a hand

Try **Shopper → Evidence → Real replay**. Freeze the overhead movie at frame 85 (2.83 seconds). The hand is over the tray. Its destination is the pink plate, and the wearable eye tracker already places gaze there. At frame 92 the estimated hand point has just crossed the dashed line. The camera’s green cursor is part of the original film. The blue hand point comes from a separate model.

This is one participant moving two parts out and back at a workbench. It illustrates a timing problem for a shelf review. Asking about the eyes only when a hand reaches a product could give the wrong lead-up to that gesture. Saving a short sequence lets a reviewer check both. This recording has an answer drawn on it. It cannot validate gaze inference, product recognition, store transfer or purchase intent. There are no Astra calls in these measurements.

## All four moves

The [plan](workcell-protocol.md) fixed the movement windows after a preliminary review of the task, video and gaze surface changes and before running a hand model. Times use the available 30 Hz video clock. Zero is the first transfer frame. Gaze is the first of three usable destination labels after three on the source. A crossing concerns the midpoint of the estimated thumb and forefinger, regardless of any part in the hand.

| Move | Gaze change | Independent frames at line | Video tracker at line | Tracker crossing minus gaze | Allow ±3 frames |
| --- | ---: | --- | --- | ---: | ---: |
| Tray to plate, first | 81 | 82–100, unresolved | 91–92 | 333–367 ms | 233–467 ms |
| Tray to plate, second | 176 | 150–157, unresolved | 182–183 | 200–233 ms | 100–333 ms |
| Plate to tray, first | 269 | 254–289, unresolved | 280–281 | 367–400 ms | 267–500 ms |
| Plate to tray, second | 358 | 409–412, misleading | 369–370 | 367–400 ms | 267–500 ms |

**The main hand method failed here.** Independent detection returned a hand in 220 of 517 frames, of which 193 passed the location check. Three brackets exceed the six-step limit. The fourth would suggest a 1.70–1.80 second lead. At frame 409 that method put the hand at (397, 112) in the full camera image, above the displayed crop. The hand visible on film is already at the tray. The bracket is a detector jump. A margin and a maximum gap were insufficient safeguards.

The second pass used the same [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) in video mode, preserving state across frames. It returned a hand on 383 frames with 372 positions in bounds. The four observed crossing brackets follow the gaze change, including with the ±100 ms clock shift. Moving the line ten pixels either way changes the crossing by zero to two frames and retains this ordering. The table keeps the original method visible. The extra pass is a sensitivity check. The cursor could influence either pass. There is no independent reference hand time or contact sensor here.

## Can the clocks support this?

- Verified the numerical samples against the full-rate file, including the times, eye validity flags, gaze points, surface and head pose. Three transfer samples were over half a frame from nominal time. Thirteen failed the two-eye check, including 12 without a surface. That leaves 501 of 517 frames. The timeline shows all 16 holes.
- For an additional check after timing, locate saturated green pixels throughout the crop. Require at least 20 pixels where green exceeds 130 and exceeds both other channels by more than 80. Take the median column and row. We found a marker in 500 usable frames. Dividing the supplied camera coordinates by two gives a median separation of 1.38 pixels at the published 640 × 360 scale. Leaving them unchanged gives 365.92 pixels.
- The 90th percentile separation was 4.83 pixels and the maximum was 88.90. We flag distances above 12 pixels (21 frames, including changes 81 and 358) and the missing marker on frame 515. The surface label comes from the tracker data, even when the cursor lags. The ±100 ms display is a sensitivity calculation. The resampled variable-rate source sets a limit on synchronization. We never shift frames to improve the fit.
- A separate instruction in this same recording asked the person to look at the table centre and move their head. Of 803 frame labels, 23 reuse sample times, 40 are outside the timing limit, two fail the eye check and two remaining points lie on another surface. The reasons overlap. Among the 759 usable table frames, 121 showed at least 15° of rotation from the starting pose. Of these 118 stayed within 50 mm of the initial median gaze point and 48 within 25 mm. For the 33 with at least 30° these counts were 33 and 13. Dropping 21 exact pose repetitions among the 759 gives 109 of 112 and 31 of 31 within 50 mm in the two groups. These adjacent frames represent one short task. The [head-direction test](head-control.md) on the same session asks a different question and excludes calibration and repeated poses.

## Recheck

The [release record](workcell.json) includes rounded hand estimates for playback, per-frame surface intervals, clock checks and the movie digest. Null means no point. An empty list means the estimate failed the position check. The overlay uses the original frame coordinates and the supplied crop. Run `python -B -S -m scripts.workcell_check` offline to rebuild every bracket independently from the displayed estimates, verify both clocks’ counts and check the movie and protocol bytes. The numeric source files, both full videos and the weights stay out of the package.

To repeat the primary processing from the repository root, use an isolated Python 3.12 environment. The first step downloads the [pinned inputs](../tools/workcell/sources.json) and Google’s [hand model](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) into `.local/argus16`. This command set skips the head camera, episode index file and unrelated metadata.

```text
python -m tools.workcell.source --fetch
python -m pip install mediapipe==1.5.0 numpy==2.5.5 pyarrow==26.0.1 av==19.1.0
python -m tools.workcell.hands
python -m tools.workcell.replay
```

We used 64-bit Windows on CPU. Both hand modes reproduced the same unrounded points across a second pass. Both encodes gave the same 517 frames and movie bytes. Other library builds or CPUs can produce different floating point estimates or encoded bytes. Use `python -m tools.workcell.timing` to inspect numerical results separately. The optional `--publish` on the replay command replaces the repository’s movie and measurements.

Argus Science (2026). [ET3Space workcell: gaze during targets, head movement and pick and place](https://huggingface.co/datasets/argus-science/et3space-workcell/tree/f789cad755533aeaab236350e94fa9bcd5308b27). Hugging Face dataset argus-science/et3space-workcell. Copyright 2026 Argus Science LLC. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sightline selected and cropped the overhead transfer sequence, transcoded it to silent H.264 at 256 × 168, calculated timing diagnostics and added annotations.
