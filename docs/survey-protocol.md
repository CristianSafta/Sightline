# Does the benchmark carry over to Photo survey?

This follow-up was planned after the [512-image study](paired-protocol.md) and the [synthetic stills](stills-protocol.md). The six-cell benchmark produced 511 Astra answers. In the twelve synthetic examples the single-photo reader gave just one answer. Collection, scene, image preparation, prompt and reader context all differed. Do **not** transfer the 511/512 answer rate to the product.

## Fix the question before reading the images

Reuse the original **60 pilot photographs**, one per person per camera, in their original shuffled order. No resampling, tuning or replacement. Compare the full app handoff with the original pilot first pass. Keep the original reverse-order repeat separate. This is a paired engineering check on known data. It cannot estimate generalization.

1. Extract only the 60 files from the verified GOO-Real shard. Pass each file through the same browser `prepareShot` function as the installed application. Keep the fixed six-cell grid and annotated head. Use the server's JPEG decoder, marked PNG, check value and current `photo-grid-v1` prompt.
2. For each photo, start a fresh GPT-6.3 Astra reader in Codex. It gets one anonymous marked PNG, the prompt and local read/write instructions. Withhold ground truth, order information about targets, dataset identity, earlier answers and all other photos. Save its first response. Reject invalid JSON as a failure and give it no credit. Keep valid unknowns separate. No reader can ask for another view or have its answer corrected.
3. Run the installed Gaze-LLE photo estimator on the same decoded images and head markers with the original threshold, on the prepared Intel device. Keep all decisions. This comparison uses different image preparation and hardware from the original benchmark.
4. For all 60, report answered, correct, wrong and withheld. The primary check is the change in **answer rate** versus the original 60 Codex first-pass answers. Also report the change in exact hits per 60 counting every unknown as no credit, false shelf calls over all outside targets, accuracy among answers and change in assigned cell counts. Check both cameras. Use 10,000 paired bootstrap draws of participants for the two main differences. Report shared-answer counts explicitly if comparing both methods.
5. Keep every new decision in an anonymous archive and publish aggregate evidence. Do not redistribute input photos or labels by person. A reviewer can recompute the comparisons with the original annotations. Grouped sufficient statistics support an offline recheck with no images.

The app requests a more explicit reason for withholding a choice and a stricter JSON response. Its grid rendering and input size also differ. This check changes those factors together. It cannot isolate the cause of a difference or determine paid API performance. It carries no provider receipt, latency measurement or billing data.
