# Can one or two marks recover both halves of a reach?

This study simulates a reviewer at a **known shelf**. They mark when a hand reaches the shelf and, if it pauses, when it starts back. Sightline suggests five pictures. Does that reveal both directions of the same gesture more often than even spacing? Does it preserve an earlier view and a later inspection?

This is a sensitivity check with timing from annotations. A person may interpret the marks differently or find the gesture hard to see. Never present the results as an automatic detector, a measurement of operator performance, a product pickup or an improvement in Astra accuracy. Marking the times gives the picker information about the action. It can also cost the reviewer time and show them what happens after the opening look.

## Rationale and development

[Moltisanti et al.](https://dimadamen.github.io/single_timestamps/) examined how a single approximate time can help train an action recognizer. [Ego4D](https://ego4d-data.org/docs/benchmarks/hands-and-objects/) annotates moments before, during and after object changes. Here the task is to sample around a hand movement using a reviewer cue. We have no reference for the moment an object leaves its slot in this dataset.

The [earlier study](visit-windows.md) found that long lead-ins and follow-through often put both directions between samples. We have seen those scores on all 552 evaluation windows. We explored timing offsets from 8 to 20 native frames on the 108 eligible chains in first sessions of the 20 MERL training participants using virtual padding. In 38 there was a hand-in-shelf phase between reach and withdrawal. For the others, the median gap was 0.10 s. Across all training cases the median withdrawal lasted roughly 1 s. We chose a symmetric **0.4 s** gap to allow a few samples of placement error while keeping a picture in each direction for short gestures. The training exploration used virtual windows without clipping. Freeze this plan and the selector before looking at assisted performance on the 15 evaluation participants.

## Sample, cues and controls

Use the same [selection, 30 fps labels, approximately 12 Hz grid and scoring rules](visit-windows-protocol.md) for all 138 gestures in 28 test recordings of 15 people. Each receives the four edits. The original 552 windows are already known to have no clipped edges. Reconstruct them from the annotation ZIP alone. Require the earlier counts, all four even-spacing results, and no change to the grid. Keep the selected start and end pictures. Run the actual browser function [handPictures.ts](../ui/handPictures.ts), SHA-256 on LF text `dd74eca975b394b97dbea2edd2b23e447191bbdd3c746a0c5e811f77de44f1bf`. Independently reconstruct the results using integer source-frame arithmetic.

- **Two marks**, primary. Place “arrives” at the annotated end of the reach and “starts back” at the annotated start of the withdrawal. Both share the same frame in some instances. The selector receives only the sample times and two indices.
- **One mark**. Use the midpoint between those two annotations as a single time. This supplies an approximate position in the shelf phase. It does not supply its duration.
- **One mark, then a second for a pause**. Use two marks only if the annotation includes a distinct hand-in-shelf phase. Use one mark otherwise. This gives the simulator knowledge of which gestures include a pause.
- **Clip middle**. Use the midpoint of the edited clip as a single time, with no action-specific information. This tests whether narrower spacing near the middle is enough.
- **Even spacing**. Use [the original five indices](visit-windows-protocol.md). This is the current default for a local clip. Treat this as a different amount of input from a reviewer. The tightest edit already assumes someone identified both boundaries.

Snap cues to the nearest available sample, breaking ties earlier. Reserve two samples on each side inside the chosen window. Snap arrival first. Constrain departure to be no earlier than arrival. For a single mark use that same sample twice. Choose the nearest sample to 0.4 s before arrival strictly between the first and arrival. Choose the nearest sample to 0.4 s after departure strictly between departure and the last. Use the nearest sample to the midpoint of the marked times, inclusive, in the middle. Retain five distinct chronological samples. Check every selection against actual timestamps.

## Count all results

The primary outcome is the proportion of windows containing the annotated reach and its withdrawal somewhere in pictures 2 to 5. Count non-overlapping frames at least two source steps inside the specific annotation. For each method, also report all other measures from the previous study, the number of gestures where both directions are visible in all four edits, and the breakdowns by edit, hand-in-shelf phase and neighbouring activity. Retain the prior shelf inspection in picture one as a separate measure. It is not a gaze label.

Show successes unique to either method, shared successes and joint failures against the evenly spaced selection. Report differences in percentage points and descriptive 95% percentile intervals on the pooled primary measure. Use NumPy PCG64 seed 26122751 and draw 15 people in ascending source order with replacement 20,000 times. Resample their full groups of recordings, gestures and edits, using the same draws for every method. Pool within each draw. Use linear quantiles.

For the two-mark version, add independent timing errors of −0.3, −0.2, 0, +0.2 and +0.3 seconds to each mark before snapping. Retain all 25 combinations. If the times cross, the second mark clamps to the first. Report each cell and how often the primary criterion survives all combinations, also within ±0.2 s. For the single mark use the same five shifts. This grid does not simulate the frequency of any error in practice. No threshold selection on evaluation results. Keep all underlying annotations and individual records private. No new reading of people’s pictures is required.

[MERL Shopping Dataset](https://www.merl.com/research/highlights/merl-shopping-dataset) © 2016 Mitsubishi Electric Research Laboratories. [Publisher terms](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt). B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
