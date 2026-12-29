# Paired retail evaluation

## Question and evidence

Can a general vision model add useful shelf information to a specialist estimator? Both methods must see the same camera moments. Compare accuracy, coverage, resolution and repeatability. These are still-image tests of target assignment, separate from the native Responses API integration and any video-duration tests.

## Fixed input

Use the same 512 testdense images as the [Gaze-LLE run](benchmark.md), drawn from one fixed GOO-Real shard. All 30 participants have observations in both camera views. “Off” means anywhere outside the marked right bay, including the other bay. Use the same two-row, three-column grid and annotated head box. Reference targets come from the dataset. They are withheld during inference.

- The local implementation takes the image and annotated head box and projects the predicted point to the marked bay. Its original rejection rules and score threshold of 0.14 stay fixed.
- The vision input is a 1024 × 576 image with an orange head outline and a thin cyan grid. Each scene is unambiguously numbered within its block. The reviewer sees only those images and the text in `scripts/paired.py` (TASK), with instructions for reading and writing files. The reviewer receives no target labels, participant IDs, names, source filenames, earlier results or neighbouring tasks. People can still be visible in the images. The grid and resizing are part of this method. This tests two complete methods with different preprocessing.
- Each blinded evaluator runs as an isolated Codex agent, inheriting GPT-6.3 Astra from the project session. The model name comes from session metadata and inheritance. There are no API receipts, video tool calls, token counts or latency measurements for these image reads. Answer choice and ordering are saved separately. Do not use the timing of an interactive session to estimate production throughput.

## Sampling and analysis plan

1. Pilot. Choose one item per participant per camera using seed 712301. Shuffle the 60 files. A fresh reader examines them in reverse order as a repeatability check. Keep the first pass as the observation and the second only for sensitivity. Retain all choices, including abstentions and mistakes.
2. Extension, after the pilot. Cover every remaining one of the 452 images in the shard regardless of the result. Shuffle the complement with a separate fixed seed, then split into disjoint blocks of up to 60 images. Use independent readers with the same input, without coaching or modifying the cue. Do not count the repeat pass or investigate outcomes by changing the grid. Report extension and full results alongside the original pilot.
3. Compare the approaches on the intersection of answered examples, with a 95% percentile interval for the difference from 10,000 paired participant-level bootstrap draws. Include off-bay examples in exact accuracy. Also show on-bay target accuracy, coverage, false shelf assignments and resolution. Images from one participant are correlated.
4. Secondary engineering check. Keep the local answer when one exists. For abstentions only, look up the frozen Astra first-pass choice. Report this offline routing calculation separately. The count routed is a workload proxy. No live batching, pricing or latency benefits have been measured. This rule was specified after seeing the pilot and before collecting the remaining answers.

This small physical setup has two fixed cameras and instructed looks. Images may be related across rows. The test cannot establish deployment readiness, generalization across stores, true eye fixation, purchase intent or the accuracy of estimated looking time. Only anonymized predictions and aggregate statistics are included in this project. Do not redistribute the source photographs.
