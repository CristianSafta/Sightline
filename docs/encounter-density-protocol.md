# Does asking Astra for every frame help?

Compare two native video prompts on the four public, scripted [films A–D](encounter-results.md). We know the previous results. Use fresh, independent responses for both prompts in this experiment. The earlier results stay separate. The films share a scene and some movements, so this is a small engineering comparison.

## Paired requests

Verify the source and normalized hashes against the earlier study before making a call. Reuse one silent 12 fps MP4 per pair. Alternate the first prompt across films in A, B, C, D order, starting with adaptive on A. Use the production model, instructions, schema, reasoning, eight-read limit, 512-pixel overview and 12 gaze questions. No labels or earlier answers go to the model.

* **Adaptive** uses the existing 4 fps overview, 12 fps ending and optional revisits.
* **Every frame requested** asks for all 12 fps across the movie, splitting into contiguous sections if necessary. Keep the ending check and optional revisits. Only call coverage complete when every distinct playback tick has an uncropped frame receipt.

Keep the first answer, including partial readings. No automatic retries. Stop on an unconfirmed submission, failed verification, missing usage or unconfirmed upload deletion. Do not call an incomplete batch a completed comparison. Exclude normalization from both timers. Include upload, response, deletion and validation. Retain token counts and compute pre-credit estimates with Sightline’s rate card. Report the sum, average per film and change from adaptive. No inference runs as part of scoring or testing.

## Decision measures

1. Check main outcomes on A–D with the existing [scorer](../scripts/encounter_video.py). Review the product descriptions, especially the empty withdrawal on B. Check separate attempts and third-action timing on C and D with the existing cycle windows.
2. Primary timing measure is pooled exact F1 on the 16 labeled actions in A and B. Match a claim once, by kind and half-open interval. Report hits, misses, unmatched claims and a secondary ±200 ms comparison. An unavailable action list contributes no claims and retains all labels.
3. For A and B report mapped targets and mean pixel error only on scripted targets mapped by both at the exact requested frame. Pool by target. No accuracy claim for unmeasured gaze on C or D.
4. Report verified full views per film, reads, elapsed seconds and cost alongside quality. Separate increased coverage from improved recognition. One run per condition cannot establish repeatability or real-store accuracy.
