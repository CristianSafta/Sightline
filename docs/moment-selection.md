# Five frames for review

This optional picker proposes times to inspect in a short, fixed-camera clip. A reviewer can replace any image. Movement alone cannot establish gaze, a reach target, contact, possession or a purchase.

## Reproduce

Run `pnpm exec vitest run ui/visitMoments.test.ts --maxWorkers 1` from the project root. The tests generate pixel buffers directly. They cover changing lead-in and tail lengths, one or two pauses, a moving distraction, exposure changes, a transient obstruction, camera shake, still images, irregular timing and very short input. They use no customer footage or render schedule.

Use one `VisitMoments` per clip. Pass each verified RGBA sample and its actual presentation time in seconds to `observe(pixels, actualSeconds)` in increasing order. The target is 12 samples per second at up to 320 pixels on the long edge. The existing reader limits clips to 0.6–20 seconds. Use the zero-based `indices` from `finish()` to retrieve the chosen images at their verified times.

## How the picker decides

1. Compare colour contrasts between opposite blocks on a grid of at most 40 × 40. Equal additive lighting changes cancel. Two temporary contrast arrays describe the opening and previous views. The picker keeps scalar measurements per sample, releases the arrays on completion and never stores the input buffers.
2. Measure change from the previous sample and departure from the opening view. Adjust change for elapsed time and use a five-sample median to suppress isolated spikes. Integrate movement above an adaptive floor estimated from the lower fifth of the signal and its peak.
3. Choose quiet context before sustained movement, a point during its rise, a pause near 40% of cumulative movement, a later point favouring a visible departure from the opening state, and the final frame. This fraction measures accumulated change and can occur anywhere in the clip.

The picker returns five distinct ordered indices when available. With fewer than seven samples (`too-short`), weak sustained change (`low-motion`) or widespread change on at least one fifth of transitions (`unstable`), it spreads the picks over elapsed time. With fewer than five samples it returns all of them. A null warning only means there was enough local motion to use the heuristic.

## Independent check

Freeze the picker before opening evaluation clips. Have a reviewer mark visible phase intervals on the full videos without seeing either selection. Compare against five equally spaced times on the same decoded samples. Report paired differences in phase coverage per clip, the fraction needing manual replacement and warning frequency. Keep fallback clips in the comparison and separate examples where a phase was invisible.

Large unrelated movement can dominate the signal. Matching changes in opposite blocks can cancel. Brief actions, tiny objects, cuts, a moving camera or an unrepresentative opening image can mislead the picker. The thresholds are engineering choices. The synthetic tests establish behaviour under controlled changes and give no estimate of real-world accuracy.
