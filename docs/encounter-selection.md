# Do the extra previews help?

**Decision.** For a longer video, is a separate picture-selection request worthwhile for detecting reaches? We compare the same action reader with 12 chosen pictures and 12 evenly spaced pictures. We fixed this protocol before selecting the footage, viewing any frames or collecting replies. In the earlier [four-second study](encounter-labels.md), both methods showed enough of every labeled reach. That study did not test how an action reader would use the evenly spaced pictures.

## Eight continuous clips

Use the same [MERL Shopping](https://www.merl.com/research/highlights/merl-shopping-dataset) training participants 9 through 20 and first sessions as the four-second study. Exclude the first 1,800 frames already used for [the earlier stream trial](stream-protocol.md). Recreate each short clip’s first frame using the frozen selection code. Leave a gap of at least 30 full frames between it and any new clip. The camera and people are familiar. Model training exposure is unknown.

Consider every complete 540-frame window (18 seconds) starting at one-based frame 1,831 and every 15 frames thereafter. To avoid partial events, exclude windows where either endpoint is within six frames of, or inside, an annotated reach. Preserve all internal reaches and keep quiet periods. Impose no minimum or maximum number of reaches. From each eligible person take the window with the lowest SHA-256 of ASCII `selection1/start/P/S` for unpadded person P and start S. Use the eight eligible people with the lowest SHA-256 of `selection1/person/P`. Fail if fewer than eight qualify. Sort digests lexicographically. Only annotation metadata, file integrity and clocks govern selection.

## Two picture schedules

Check each cut pixel for pixel against its source, then use Sightline’s regular normalization to 216 pictures at 12 fps. The gaze task is independent and unused. Each action answer costs one review of 12 full-size pictures, always including the first and last.

* **Chosen** adds one reader of the app’s 36 small previews. These combine 24 evenly spaced anchors with 12 local motion peaks. Use the first reply’s ten interior picks and the endpoints. Give a separate reader only those 12 full-size pictures, with their times.
* **Even** rounds each of 12 evenly spaced instants between normalized frames 0 and 215 to the nearest frame, exactly like the app’s gaze sampling. Give those 12 pictures to another reader using the identical action question, resolution, time labels and response checks.

Use one fresh GPT-6.3 Astra session in Codex per task. Use low effort for preview selection and medium for every action review. Show only the assigned question and ordered images, once. Keep the first answer with no hints or retries. Random opaque codes determine presentation order. Hide the reference labels, condition names, other answers and clip pairing. Times can reveal the spacing pattern. Include any invalid, unusable or missing report as zero detections. A failed selection also has zero chosen coverage. Report failures separately. No live API calls are needed.

## Score once

The **primary measure** is pooled event F1, twice the number of matched reaches divided by reported plus labeled reaches. Leave a zero denominator undefined. Report exact counts to show misses and unmatched reports. Count only accepted `reach` events. A grip, touch, short attempt or product movement alone cannot be converted into a reach.

Map each anchor back to its 12 fps tick. The one-based source frame is window start + floor(30 × tick / 12). For each clip, match predicted anchors in time order to the unused annotated reach containing the anchor that ends soonest. Break ties by earlier start, then annotation order. This maximizes the one-to-one count for points in intervals. Duplicate reports cannot both claim the same reach. Additional unmatched reports are false positives for this test. Unmatched annotations are misses. Repeat independently with six source frames (0.2 seconds) added at each end as the only timing sensitivity. This tests when the evidence picture falls, without estimating the start or end of the entire action.

Also show the number of labeled reaches matched by both conditions, each alone and neither, and the number of people where each method matched more reaches. For each condition count how many labeled reaches have a picture before the interval and at least one inside it. Report the stricter version with two inside as well. Coverage is an opportunity to see the movement. It cannot measure recognition quality.

Eight clips at one staged overhead camera are a design check. A higher F1 is a directional result only. Reader variability, brief actions between pictures and annotation uncertainty remain. The [publisher’s labels](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) cannot validate pickups, put-backs, gaze, product identity or purchase. Model behavior on the paid API may differ.

## Reproduction

Use the private data and separate Python environment described in the [earlier protocol](encounter-labels.md). The [script](../scripts/encounter_selection.py) keeps all footage, individual records and labels in `.local/report-check/selection`. Run from the project root.

1. Run `python -m scripts.encounter_selection prepare`. Give one reader at a time only the question and numbered pictures under each assigned `survey/CODE/survey` directory. Save the first answer in that same folder as `answer.json`.
2. Run `python -m scripts.encounter_selection detail`. Use the new queue to obtain independent first replies under `reads/CODE/detail`. Preserve each reply as `answer.json`.
3. Run `python -m scripts.encounter_selection score` to recheck sources, prompts, pictures and replies and write the aggregate table. Use `--close-incomplete` only to count irrecoverable missing presentations as failures. New trials require fresh destinations and can yield different results.

MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. Research and educational use. Keep source material and per-clip records private. Cite B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
