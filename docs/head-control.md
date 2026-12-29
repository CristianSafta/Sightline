# Does a look move with the head?

One person tried to keep looking at the centre of a table while turning, leaning and tilting. We gave a simple predictor an unusually good start. It had one second of the person’s measured gaze and the orientation of a tracker worn on the head. We fixed the average gaze direction relative to the head and rotated it with each subsequent pose.

**The shortcut missed more often in the group with larger rotations.** Below 10° of rotation from the first usable pose, the prediction came within 5° of the measured direction on 321 of 438 samples (73%). At 10° or more, including roll, that fell to 67 of 269 (25%). Median error rose from 3.68° to 7.04°. The 90th percentile rose from 7.81° to 17.00°. These thresholds describe the test. They do not define a universal safe range for a shelf.

## Would ignoring the turn help?

A second predictor kept the initial average gaze direction fixed in the room. Both predictors used the same calibration and test samples. The table gives median angular errors, with the 90th percentile in parentheses.

| Instruction | Scored after calibration | Rotate with head | Fixed in room |
| --- | ---: | ---: | ---: |
| Watch centre, move head | 707 / 773 | 4.62° (11.26°) | 4.19° (13.03°) |
| Look at nine targets in turn | 952 / 981 | 9.26° (23.52°) | 16.40° (35.99°) |

The lower median changed with the task. A fixed direction in the room can miss a stationary point when someone leans. On the 672 centre-task samples where the tracker also placed gaze within 50 mm of table centre, median errors were 4.46° and 4.08°. That check uses the same instrument.

## What stays unknown

The centre task lost 23 duplicate samples, 17 readings outside half a frame, 24 repeated poses and two failed eye checks. We kept those slots in the coverage denominator. The eye-to-eye vector varied by 0.49 mm RMS in head coordinates versus 11.44 mm with the rotation reversed. This supports the rotation convention internally.

These are correlated measurements from one workcell session. No images or model calls entered this test. For shopper review, preserve an unclear answer when the eyes cannot distinguish neighbouring targets. A head turn alone cannot certify an attention shift.

[Protocol](head-control-protocol.md) · [Aggregates](head-control.json). Run `python -m scripts.head_check` offline. For a full recount with NumPy and PyArrow, put the three pinned files in `.local/et3` as `source.md`, `argus_gaze.json` and `file-000.parquet`. Run `python -m tools.head_control.study`.

Argus Science (2026). [ET3Space workcell: gaze during targets, head movement and pick and place](https://huggingface.co/datasets/argus-science/et3space-workcell/tree/f789cad755533aeaab236350e94fa9bcd5308b27). Hugging Face dataset argus-science/et3space-workcell. © 2026 Argus Science LLC, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sightline filtered numeric records and computed aggregate errors.
