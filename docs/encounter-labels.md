# Does the report find a real reach?

A person can hold a product near the shelf or pull a hand away without making a new reach. This research check asks whether the app’s automatic frame selection and action review distinguish those situations. We froze this plan after checking candidate counts in the annotations, before preparing the pictures or collecting any new responses.

## Sample

We use one four-second clip per person from the first recordings of participants 9 through 20 in [MERL Shopping](https://www.merl.com/research/highlights/merl-shopping-dataset). These are staged interactions at one overhead camera in MERL’s training split. We reuse participants from the [continuous experiment](stream-protocol.md), excluding its first 1,800 frames. Other work in this project has used label timings from these recordings and pictures from [other sessions](triage-protocol.md). Previous exposure during model training is unknown.

Use the original one-based, inclusive 30 fps intervals. Consider 120-frame windows starting at frame 1,831, then every 15 frames while a complete window fits. Search for annotated reaches intersecting the window or its nine-frame margins.

* **Six positives** each have exactly one reach in that search. It spans at least 12 frames with at least 12 frames of context inside the window on each side.
* **Six active controls** have no reach in that search. At least one withdrawal, hand-in-shelf or product-inspection interval overlaps the clip by 15 frames or more.

Both classes were feasible for all 12 participants. Assign positives to the first six participants in ascending order of the hexadecimal SHA-256 of the ASCII text `encounter1/class/P`, where P is the unpadded participant number. For each participant, take the eligible start S with the lowest digest of `encounter1/start/P/S`, using unpadded decimal numbers. Choose without viewing the video. The design samples known examples and sets the proportion of reaches. It cannot measure the frequency of reaches or the reliability of an alert in a store.

## Blind review

Use a lossless cut of the original decoded pictures. Pass it through the app’s silent 12 fps normalizer. Each clip yields 48 frames. Recreate the app’s 36 small ordered pictures for frame selection. An independent reader chooses ten interior pictures. Another reader gets those ten and both endpoints in time order with the original action question. The script also verifies the 12 gaze inputs. Gaze is independent of the action task, so we skip that question here.

For each task give a fresh GPT-6.3 Astra session in Codex only the assigned question and its numbered pictures, once in order. Use low reasoning effort for selection and medium for review. Keep the first JSON reply. No reference labels, neighbouring clips, hints, corrections, resampling or retries. Preserve failed tasks. This exercises the app’s evidence packets and validation with Codex readers. It does not test the API transport or its response constraints.

## Scoring

* The primary decision is whether a usable report contains at least one validated `reach` event. Only that explicit event counts. A touch, grip, pickup or hand already on the shelf cannot substitute. A valid empty event list means no reach reported. Missing, invalid and unusable replies count as misses in either class. Show the number correct in each group and their sum out of 12. Also report a sensitivity check including `attempt`, which requires a short reach and empty withdrawal.
* For positive clips, show how many have a `reach` anchored inside the interval. Also show the count with six source frames of tolerance on each side. Convert each displayed timestamp in milliseconds to its nearest 12 fps tick. Source frame = window start + floor(30 × tick / 12). Tolerance never changes the primary count.
* On the six positives, count how often the selected pictures include a prior view and at least two views inside the reach interval. Compare with 12 uniformly spaced pictures at the app’s gaze times using the same criterion. An invalid selection misses this check. This measures coverage of the movement only. There is no even-spacing model run to judge classification quality.

The [publisher’s labels](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) cannot score contact, pickup, return, item identity, exact eye direction or eventual purchase. A missed event could reflect the sampled views, model interpretation, validation or a difference in what the annotation means. Six cases per group at the same camera are too few for a general performance claim.

## Reproduce the research check

Use a separate Python 3.12 environment with the project dependencies and SciPy 1.16.3. Supply the original annotation archive and first-session movies described above in `.local/merl`. The [evaluation script](../scripts/encounter_labels.py) keeps private material inside `.local/report-check/labeled`. Give readers access only to their assigned task. Review permissions before processing. No API calls are made by the script.

1. Run `python -m scripts.encounter_labels prepare`. This verifies the labels, selects clips and writes the private key and input digests. It prints opaque queue codes.
2. For each code, save the unmodified selection reply as `packets/CODE/survey/answer.json`. Run `python -m scripts.encounter_labels detail` to prepare the detail tasks. Save the new replies as `packets/CODE/detail/answer.json`.
3. Run `python -m scripts.encounter_labels score` to verify the pictures, freeze replies and calculate the aggregate counts. Use `--close-incomplete` only after logging unrecoverable missing presentations. A new study requires a fresh destination. New readers can give different replies.

MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. Research and educational use. Keep all images, movies, individual responses and labels private. Cite B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
