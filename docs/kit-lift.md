# When a hand moves away from the table

**A hand near an object was a poor reason to count a lift.** On 340 holds, hand and object boxes overlapped often enough to signal a lift 293 times. Waiting for the hand to rise cut that to 28. The cost was high. The rise rule also missed 453 of 696 lifts.

For a shelf review, keep a later picture in which the product itself is visible. A grip, a moving hand and a product leaving its place are different observations. A missing view can hide the action. These results come from instrumented kitchen and workshop tasks. They do not measure Astra or customer behaviour.

## What the rules saw

The annotation supplies the hand and the instant the approach ends. Each rule can inspect six earlier frames and the first ten after that instant. We set thresholds on 160 labelled actions from two people doing two cooking tasks. The test uses four other people on seven other tasks. The [frozen plan](kit-lift-protocol.md) specifies the split, track matching, three-frame medians and thresholds. We used only the published 3D boxes and per-hand labels.

| Rule | Lifts found / 696 | Holds called lifts / 340 | No answer | Balanced accuracy | Both correct / 151 pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hand overlaps an object | 625 | 293 | 1 | 51.8% | 15 |
| Hand rises | 243 | 28 | 0 | 63.3% | 37 |
| Selected object rises | 126 | 16 | 228 | 51.3% | 13 |
| Both rise | 95 | 6 | 228 | 50.5% | 12 |
| Right hand means lift | 332 | 137 | 0 | 53.7% | 0 |

Balanced accuracy gives equal weight to the fractions of lifts and holds correctly classified. Unknowns count as errors. On this mix of events the hand rule got **555 of 1,036** right overall, below overlap’s **672**. Calling everything a lift would get 696 right and have 50% balanced accuracy. The choice of metric matters.

The hand rule improved balanced accuracy for all four people and four of seven tasks. It struggled when people took apart a hard drive held in the hand (42.4%) and when hammering nails (45.6%). Its 93.1% calibration score did not carry over. The pairs column uses one lift and one hold by the same hand in the same take wherever both occur. The hand rose more for the lift on 96 pairs and more for the hold on 55. The proximity signals tied on 120. Repeated actions from four people give limited information about other settings.

## What breaks

- **Timing.** Shifting the supplied instant five frames earlier reduced hand rise from 63.3% to 48.7% balanced accuracy. Shifting it five frames later increased it to 75.0%. The latter window can include the next action. These were planned sensitivity tests. With the original timing and the first action still in progress throughout the ten frames, the hand rule scored 65.6% on 877 events.
- **Tracking.** Pick one object by proximity before the action and follow the same track. Its rise could not be measured on 191 of 696 lifts and 37 of 340 holds. Missing evidence skewed toward lifts. Restricting the comparison to the 808 events measurable by all rules gives object rise 59.8% and hand rise 62.7%. We have no independent target IDs. A track match can follow the wrong object.
- **Supervision.** The [paper, sections III–IV](https://h2t.iar.kit.edu/pdf/Dreher2019.pdf#page=3) describes a detector trained on the dataset, OpenPose hands, depth clustering and smoothing over previous frames. Only our decision rules use the held-out split. A labelled hold means the hand steadies something for use. The annotation cannot prove physical stillness or a return to the original position.

## Accounting and reproduction

We counted 2,559 hand approaches across 540 takes. The calibration set contributed 160 and the combinations sharing a person or task with calibration contributed 974, which we set aside. Of 1,425 test approaches, 42 lacked a closing retreat, 292 started with another action and 55 began with a hold but included a lift. This left 1,036 eligible events from 280 test takes. Adjacent identical labels are merged. All 540 sequences had a frame numbered at the exclusive end of the labels. We left that extra frame unused.

Calibration yielded native-coordinate thresholds of 0 for proximity, 30 for hand rise, 20 for object rise and 20 for joint rise. The [aggregate matrices](kit-lift.json) include every method by person, task and sensitivity check. To verify the public counts without downloading data, run `python -m scripts.kit_lift_check`. Synthetic tests run with `python -m pytest -q tests/test_kit_lift.py`.

To repeat the measurements, put the unmodified [action labels](https://bimanual-actions.humanoids.kit.edu/download/bimacs_rgbd_data_ground_truth.zip) and [derived 3D boxes](https://bimanual-actions.humanoids.kit.edu/download/bimacs_derived_data_3d_objects.zip) under `.local/kit-measure/`. Run `python -m tools.kit_lift.study` from the project root. This checks both SHA-256 digests and the plan, reads one recording at a time and compares the full result with the public report. It uses the standard library.

Credit goes to Christian R. G. Dreher, Mirko Wächter and Tamim Asfour, [KIT Bimanual Actions Dataset](https://bimanual-actions.humanoids.kit.edu/original_dataset), [RA-L 2020](https://doi.org/10.1109/LRA.2019.2949221). KIT publishes these annotations and derived tables under [CC0 1.0](https://bimanual-actions.humanoids.kit.edu/terms-of-use). We used no RGB or depth images.
