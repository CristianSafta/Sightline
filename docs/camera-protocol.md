# Can a camera check catch a misleading zero?

Fixed after the earlier [row study](rows-results.md), before examining gaze labels, running models or collecting replies for this panel. The earlier prompt sometimes lost lower targets and replaced them with views outside the shelf. Test the installed workflow end to end on a different group of volunteers. Keep the two cameras separate. This is a new check in the same staged scene, with no store deployment or API evaluation.

## Selection

Use [GOO-Real](https://arxiv.org/abs/2105.10793) via the [pinned snapshot](https://huggingface.co/datasets/markytools/goorealv3/tree/ac7a9a5369490e6a7106797c4de25967b176a978). Use only `val` in zero-based shard 10. The Parquet manifest gives 509,625,026 bytes and SHA-256 `9540041752021c29e6d2b7186d44bc169a0e5f4ee7ee92333fa80396bf74a61e`. We inspected split, participant and camera IDs to choose a source disjoint by recorded participant number from both our development and test photographs. This does not certify independence from a model's training data.

1. Verify 512 eligible photos, 20 participant numbers, 39 observed participant-camera pairs, and no ID overlap with the earlier one-shot development and test-dense groups. Do not fill the missing pair.
2. Group in file order by participant number and camera. Iterate sorted pairs and use one Python 3.12 `random.Random(51209)` instance to sample two indices without replacement per pair. Shuffle the combined list with the same generator and assign p001 through p078. Do not select on target, pose, model success or head quality. Do not replace failures.
3. Use the two existing shelf quadrilaterals from the [original benchmark](benchmark.md). Map the annotated target to the upper half (A1), lower half (B1) or outside (off) using the same homography. Treat these as instructed targets. The task is to locate an indicated object from a photograph. It does not establish gaze duration or fixation.

## Run through the app

Use the local installed release, Chrome and the prepared Intel GPU backend. For each camera, give the browser the original photographs in their shuffled relative order. Load a grid file, enter the target codes and lock them before making predictions. Keep the labels outside model inputs, prompt files and ZIP folders. Use **Suggest head locally** once for each photo. Accept an unedited single valid suggestion, even if its overlap is poor. Leave photos with missing, invalid or ambiguous suggestions unprocessed and report their number. This fixed automation tests the cost of depending on the detector. A field operator should check every box.

- For Gaze-LLE, run the local estimator on each eligible picture. Keep its first result including unknowns. Use the existing release threshold.
- For Astra, prepare the two-row guides as a batch. Use the installed photo prompt unchanged. Send one numbered folder at a time to a new GPT-6.3 Astra reader in Codex without shared conversation history or results. Keep the first answer for each photo and report any malformed answer. No re-prompting, voting or corrections. The app receives valid replies in reverse order within each camera. Compare ZIP entries again before importing. Never present a pasted answer as a verified provider receipt.
- Compare the fresh exports of the camera checks with an independent reference calculation. Check detected head boxes across passes. Confirm the operator did not save ordinary survey or video reports. If a transport, setup or browser issue interrupts a run, fix the tooling and replay the same inputs and first answers. Document any substantive deviation.

## Analysis

Primary measure is correct assignments per selected photograph (row or outside). All 78 count even if no usable answer arrived. Report correct, wrong, withheld and unprocessed separately. Show the paired difference between Astra and Gaze-LLE, with a descriptive 95% percentile interval from 10,000 paired resamples of the 20 participants using NumPy default_rng(51209). Sample participants with replacement, keeping each person's pictures together and recomputing the difference over the sampled pictures. Report the two cameras separately. Avoid treating the two pictures per pair as independent.

For each method and camera report the target-by-estimate matrix, lower-row targets, lower assignments and their intersection. Report false shelf calls per **all** outside targets. Show the browser's separate denominator when some photos lack results. Describe unsupported groups explicitly. Compare the detector with the annotated heads using intersection over union above 0.50 among suggestions. Keep source photos, labels, head boxes, links between people and observations, and receipt text out of the distribution. Publish aggregate tables, anonymized paired counts for recalculation and whole-run digests. No thresholds will be learned from this panel.
