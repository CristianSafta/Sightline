# Recheck the action experiment

The published results contain counts. No MERL frames, videos, annotation files, model scores, participant identifiers, reader identifiers or hidden labels ship with the app. The first answers are separate GPT-6.3 Astra readings in Codex. Repeating the study with new readers can give different results. The ordinary checks in `scripts/action_metrics.py` use aggregate tables and do not need access to the recordings.

## Independent replication

Consult the [MERL Shopping terms](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) and [publisher](https://www.merl.com/research/highlights/merl-shopping-dataset) before working with the footage. This is a research evaluation of selected, staged instants. Keep recordings and all per-example files private.

1. Use a separate Python 3.12 environment with this project's OpenCV and NumPy versions and SciPy 1.16.3. Only the research scripts need SciPy. Run from the repository root.
2. Supply the original `Labels_MERL_Shopping_Dataset.zip` and first-session `27_1_crop.mp4` through `41_1_crop.mp4` under `.local/merl`. Place the publisher's original `Results_MERL_Shopping_Dataset.zip` under `.local/merl-baseline`.
3. Run `python -m tools.merl.prepare --test`. The [held-out plan](../../docs/action-test-protocol.md) and [pilot](../../docs/action-protocol.md) supply the prompts. The code verifies their hashes, validates the source clock, samples in one forward decode and writes the random assignments under `.local/merl/held`. Without `--test`, preparation needs subjects 21–26 and produces the separate validation pilot.
4. Read the held-out `order.json` as pairs of an opaque code and a frame count. Present only the assigned `read.txt` and numbered PNGs in ascending order to a fresh reader. Never show the key, neighbouring folders, results, time, session identifiers or evaluation details. Review privacy and processing permissions before sending any images to any service. The scripts have no network client.
5. Keep one local object in `receipts-261.json` keyed by the **one-based** queue position as a string. Each value contains `key` (opaque code), `paths` (ordered strings of the form `code/1.png`), `threadId` (unique reader identifier), `model`, `final` (one-element array containing the first unedited answer) and `ok` (true only after the local presentation log matches the requested model, prompt and image paths). Keep the actual logs for independent audit. This flag is an operator check. A submission cannot prove its origin from JSON alone.
6. Run `python -m tools.merl.evaluate`. This checks the assignment seals, all PNGs and paired pixels, the responses and protocol. It computes the fixed replay, motion-only direction and [trained comparison](MAPPING.md) with its [anchor rule](ANCHORS.md). It saves group counts in `.local/merl/held/aggregates.json`. Existing differing results fail closed. Use fresh directories for a new trial. The evaluation pins the model and assignment, including PNG encoding, to this study.
7. Run `python -m pytest -q tools/merl tests/test_action_metrics.py`. Reference release checks run when the optional publisher ZIP is present. All classification fixtures in the tests are synthetic.

The temporal reference uses future observations and labelled training data. Its score mapping is checked without using our targets. Even the subset with agreement across the eight timing maps assumes a constant 2:1 decimation without an extra trim or drift.

## Continuous recordings

The [continuous protocol](../../docs/stream-protocol.md) fixes a separate question and partition. Use the same environment and private folder with the publisher's labels and first-session MP4s 1 through 20. Keep the generated forest, frames, development records and individual responses private. The results ZIP from the previous study is unnecessary here.

1. Run `python -m tools.merl.stream_train`. This trains on 1 through 8, checks each development person in turn and refits on all eight. The output goes under `.local/merl/continuous/dev`. Changes in decoding or OpenCV can change the exact forest. The frozen checks use its byte hash.
2. Run `python -m tools.merl.stream_prepare` and then `python -m tools.merl.stream_prepare --verify`. The first run processes the first 1,800 frames from each of 9 through 20 without consulting their annotations. The second repeats the forward decode and checks every presentation. The outputs live in `.local/merl/continuous/trial`.
3. Follow steps 4 and 5 above with the new 274 entries in the new trial directory. Use `receipts-274.json` and freeze it before scoring. Grade the last frame. Two conditions share the same exact first and last pictures. Read the two conditions independently in the assigned order. A failed presentation stays in the log.
4. Run `python -m tools.merl.stream_evaluate` to verify assignments, inputs and presentation records and score the fixed candidates from the original intervals. Only the anonymous `aggregates.json` contains publishable results. New readings can change them.
5. Independently of the source data, `python -m scripts.stream_check` tests the published report's rates, point decision, workload, response totals, sensitivity and local sweep. The interval estimates are sealed and checked for consistency. Recreating their participant resampling and the event matches requires the private records. Run `python -m pytest -q tools/merl tests/test_stream_metrics.py tests/test_stream_check.py` to exercise the detector, matching and accounting logic.

## What follows a reach?

The [action chains](../../docs/action-chains.md) use the original labels. Run `python -m tools.merl.chains` to recalculate them. For [the timing study](../../docs/visit-windows.md#reproduce) use all 28 test recordings, including later sessions, and install the locked Node dependencies. Run `python -m tools.merl.windows` with the same Python environment.

For [inspection after withdrawal](../../docs/after.md), keep those 28 test MP4s, labels and the publisher's original model results. The [selection rules](../../docs/after-protocol.md) define the exclusions and timing. Work only on a private copy.

1. Run `python -m tools.merl.after --write` to prepare 80 blinded presentations under `.local/merl/after`. Run it again without `--write` to verify every file against another decode. The shuffle and source digests are fixed.
2. Follow steps 4 and 5 of the independent replication instructions for the new `order.json` and `receipts-80.json`. The assignment is one or four pictures, always ending at the same instant for the matched views of a gesture. Verify first replies against presentation logs.
3. Record `full-log-checks.json` in the same directory, keyed by opaque presentation code. Each entry has boolean fields `single`, `model`, `prompt`, `final`, `paths` and `tools` for a fresh context, expected model, exact prompt, one unmodified reply, ordered pictures and absence of extra tool use. Only mark a check true after inspecting the actual transcript. A missing or failed check cannot be replaced by a second reading.
4. Run `python -m tools.merl.after_score` to compare the resulting record with the included totals. A new run may differ. For an independent study, use a fresh private copy with a new output path and retain the original report. `python -m scripts.after_check` verifies the public accounting without private files.

Dataset credit goes to B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016. MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories.
