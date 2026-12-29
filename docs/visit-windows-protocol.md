# Do five stills include both directions of the hand?

This comparison measures the opportunity to inspect a known gesture in a short edited clip. A person picks the clip boundaries. Algorithms choose which five stills to review. The hand reader gets only pictures 2–5, so a reach seen only in picture 1 cannot count. The primary measure is the fraction of windows in which **pictures 2–5 contain both a reach and its corresponding withdrawal**. A glance, item movement, return to the same opening and purchase are outside these annotations.

## Scope and selection

Freeze this plan and all three pickers before evaluating any selected video. Planning used label counts and durations, including 139 qualifying chains before length checks, 51 with a labelled hand-in-shelf phase. No picker results on these recordings informed this plan. Other studies in this project used the same videos for different questions. This is a paired timing experiment on a familiar staged dataset.

Use all 28 [MERL Shopping](https://www.merl.com/research/highlights/merl-shopping-dataset) test recordings of 15 participants. Use one-based inclusive source frames at 30 fps. Sort annotations by start, end and numerical class. Count each reach once. Exclude in order if

1. the immediately preceding interval is not a shelf inspection,
2. the next interval, allowing one intervening hand-in-shelf interval, is not a withdrawal,
3. any join from that preceding inspection through the withdrawal has next start minus current end outside 0–30 frames inclusive, or
4. the time from reach start to withdrawal end exceeds 15 seconds (more than 450 frame steps), leaving insufficient room for the longest edit.

For secondary measures, a following inspection is the very next interval after withdrawal if it is product or shelf inspection and satisfies the same join test. No skipping other activities. Zero frame difference admits shared boundaries. An interval counts at a selected frame only when the frame belongs to that specific interval, no other interval contains it, and it is at least two frame steps from each endpoint. Keep events too brief for any such frame in the denominator.

## Four edits per gesture

Start 15 or 75 frames before reach onset, stop 15 or 75 frames after withdrawal ends. Cross these choices for short/short, short/long, long/short and long/long edits. Clamp to the recording. Count clipping. Keep neighbouring activities and report separately windows intersecting any reach, withdrawal or hand-in-shelf interval outside the target chain. These edits simulate differences in lead-in and follow-through. They are neither independent trials nor a distribution of actual operator choices.

Forward-decode with single-thread OpenCV FFmpeg at 920 × 680. For each window with endpoint separation d source steps, use max(4, round(12d/30)) equal time intervals and both endpoints. Round nonnegative ties up, including each selected source frame. Convert the full image by area resizing to 320 × 237 then RGBA. This tests the selection functions at approximately 12 Hz using a common replay, separate from browser video decoding. Give the functions only RGBA, dimensions and relative times of the selected source frames. Never include the annotations, identities or filenames.

Compare five indices per method using the project selector. Keep its equal-spacing reference, original motion method and new appearance method. Include warnings and fallback selections. Require five distinct increasing indices. Stop and correct an input, decoder or execution error before reporting any result. Never silently drop a recording, window or prediction. Pin algorithm source digests before running. Save all per-window data locally and publish only aggregate counts and code.

## Reporting

For each edit and pooled, report reaches and withdrawals present individually in slots 2–5 and the primary both-directions count. Also report

- both directions plus a hand-in-shelf view in slots 2–5 among events with that annotation,
- whether slot 1 shows the preceding shelf inspection, and how often this occurs together with both directions,
- both directions plus a view of the next inspection in slots 2–5 among events with a qualifying subsequent inspection, including edits ending too soon,
- the best possible coverage for each of these measures from the same sampled grid with any ordered set of five pictures, and
- primary coverage split by presence of neighbouring gestures, and the number of events covered under all four edits.

Compute appearance minus equal spacing, appearance minus motion and motion minus equal spacing for the pooled primary measure, counting each edit equally. Report both, either alone and neither successful. Use NumPy default_rng(26122751), resample the 15 participants in ascending source order with replacement 20,000 times, keep all their recordings, edits and methods together and pool within each draw. Report the 2.5 and 97.5 linear percentiles of the differences in percentage points. Treat the intervals as descriptive. Repeated actions in one setting cannot establish cross-camera performance. Measuring coverage cannot establish that a reader correctly interprets the selected pictures or that the app can find the visit automatically.

[MERL Shopping Dataset](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) © 2016 Mitsubishi Electric Research Laboratories. B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
