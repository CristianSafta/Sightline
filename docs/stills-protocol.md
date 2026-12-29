# Can one still answer the same question?

The following design fixes the picture selection and comparison before any single-photo responses are collected. It is a synthetic demonstration of the two input paths. It has no independent participants.

## Selection

Start at the first half-second midpoint, 250 ms, and take every fifth midpoint. Use the corrected 20 s original-stock film and the 10 s steady-head film. This yields eight and four photos. The rotated-stock clip repeats a trajectory so it does not enter this count. Retain transitions and looks away. Do not discard a frame because it is hard to interpret.

Take the same 1280 × 720 frame in each case. Encode to JPEG at quality 94. Use a projected head rectangle from the character mesh at that time. Do not use any eye rotation, target coordinate or label to choose that rectangle. Pass the JPEG through the photo endpoint's decoder. Mark the same head and shelf grid used for the two estimators.

## Readers

For each photo use a separate Codex reader with no preceding conversation. Give it only its own marked image and the app-generated prompt, with no study title, timestamp, merchandise list, video frames, neighbouring choices or reference. Validate its first answer with the existing photo parser. Record the raw choice including whether the reader cited the eyes, head or inadequate evidence. Keep abstentions. Do not elicit an explanation after revealing a label.

Use the Gaze-LLE photo path with the exact same JPEG and head rectangle. Keep the chosen operating point. There is no temporal tracking for a still. Compare these calls descriptively with the separately obtained Astra video decisions at the same times.

## Interpretation

Each photograph contributes one count. The opening frame of a new target does not establish how long the look lasted. Keep unknown separate from off shelf. Exclude scripted transitions from accuracy and coverage. Include every photo in the distribution of estimates. The video reader has temporal information, a different head-selection task and potentially different visual resolution. A difference between the photo and video answers cannot establish which factor caused it.

## Reproduction

The [example builder](../scripts/photo_examples.py) creates an isolated input directory per picture. Only the anonymous PNG and prompt go to a reader. The submitted answer must be in that same directory as `answer.json`. Collection checks the exact guide pixels, prompt bytes, photo digest, check string and binding to the movie. It records outputs in the separate, distributable synthetic example directories. The [release check](../scripts/audit_release.py) recomputes the media checks without making any model call. Codex model identity is session-reported. There is no paid API usage receipt.
