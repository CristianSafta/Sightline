# Can a native video report locate a real reach?

We fixed this follow-up after seeing the two earlier still-picture results and before submitting these movies to the API. It is a paired workflow comparison on familiar material. It cannot isolate the effect of file format, or establish accuracy in another store.

## Same movements and camera

Use every clip in the [selection study](encounter-selection.md). That study used eight different people at one overhead camera and 20 independently labeled reaches. Each 18-second cut contains 540 original frames at 30 fps. Keep all eight, including any quiet periods. Check the source selection, labels, prior scores and normalized file fingerprints. Feed the lossless cut through the installed upload endpoint and require a byte match to the earlier silent 216-frame MP4 before submitting it. Stop on a mismatch.

## One readout per clip

Use the existing Native video option in Sightline with the stock shopper question, GPT-6.3 Astra, medium reasoning and at most eight hosted video reads in a single response. Give it no target times for actions, file names, reference labels, other answers or hints about how many reaches to expect. Ask the usual 12 gaze questions in the same call. Only the actions are scored. Submit clips in sorted opaque survey order. Save the first report, including a failure or partial result. Never retry to improve a reading. Check remote deletion receipts. Keep all recordings, individual reports, file identifiers and the answer key private.

## What counts

Reuse the [earlier matching code](../scripts/encounter_selection.py). The primary measure is pooled event F1. A hit requires a verified `reach` anchor within a labeled reach interval. Touch, pickup and attempted reach do not substitute. A failed or unavailable action report gives zero detections and remains in the denominator. If the batch stops before all clips were attempted, do not publish a complete comparison.

Convert each verified anchor to the source frame visible at that instant. Map display tick t to the one-based clip start plus floor(30 × t / 12). Score anchors in ascending order. Each can claim one unused inclusive interval, taking the earliest ending interval first. Report matches, misses and unmatched detections. Repeat the calculation with six source frames (0.2 s) of tolerance on either side. Use the same two rules for all three workflows.

For each comparator, count intervals matched in both, only one or neither, and how many people had more matches with each workflow. Separately measure visual coverage. Count a labeled interval as covered if the workflow had a full view before it and one or more within it. Also report coverage with at least two frames inside. A frame made available by the video tool does not imply the model recognized the action. Report verified full-frame counts, reads, elapsed time and metered estimates where available.

The two stills workflows used fresh Astra sessions in Codex, one seeing 12 evenly spaced images and the other seeing 12 images after a separate selection step. The native workflow uses the hosted API, a combined question and variable frame selection. Costs and latency for the earlier Codex sessions cannot be inferred from API usage. MERL labels do not validate gaze, product identity, pickups, returns or sales.

MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. Research and educational use. See the [dataset](https://www.merl.com/research/highlights/merl-shopping-dataset) and B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
