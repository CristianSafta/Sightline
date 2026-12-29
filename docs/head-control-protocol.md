# Does an initial gaze direction stay fixed to the head?

Freeze this design before inspecting numerical measurements. Source documentation, the Parquet schema, file lengths and hashes are available at design time. This is an instrument sanity check on one person in one workcell. No camera images, trained model or identity matching enter the test.

## Record and reference

Use [Argus Science, ET3Space workcell](https://huggingface.co/datasets/argus-science/et3space-workcell/tree/f789cad755533aeaab236350e94fa9bcd5308b27), revision `f789cad755533aeaab236350e94fa9bcd5308b27`. Require SHA-256 of the three files.

| Source | Digest |
| --- | --- |
| README.md | 579d884317253f878e77cd5922b28afb5c94bbe2bde02dc0dad81d40e98a01ca |
| meta/argus_gaze.json | b648b75498322028ebdc51b2c72af516f982b721f1e1ce93207d4b8c313a4dc0 |
| data/chunk-000/file-000.parquet | 35935cbf2f6cf8183433b7096335a2276d7451c2eb294f6a0bd0c9106fb670c4 |

- Primary episode 1 has 803 nominal 30 Hz slots. The instruction was to look toward table centre while moving the head. Compare against the recorded combined gaze vector, never an assumption of perfect compliance.
- Episode 0 has 1,011 slots and instructed shifts across nine targets. Repeat the test with a fresh first second in that recording to expose dependence on the task. The marker sequence gives no exact fixation timing. Exclude the parts task, episode 2, from analysis.
- These are related readings in a single session. Report counts and descriptive errors alone. No confidence intervals based on treating consecutive frames as independent, elapsed fixation lengths, comparisons to Astra or performance claims for shoppers.

## Eligibility, applied in order

Verify zero-based frame order and 30 Hz nominal timestamps. Check that finite device times are nondecreasing. The [exporter](https://github.com/argusscience/argus-gaze/blob/main/argus_gaze/lerobot_export.py) assigns the nearest tracker reading. Anchor each nominal grid at its first device timestamp. For an exact repeated device time retain the closest slot only, breaking ties toward the earlier slot. Exclude other copies and then readings farther than half a frame (plus 10 microseconds for roundoff) from the grid. Keep every rejected slot in its respective denominator. Never interpolate or replace excluded calibration frames.

Require a finite seven-component head pose, nonzero sensor position and quaternion norm within 0.001 of one. Exclude an exact repeat of the preceding distinct-time pose as possibly stale. Require both eye-valid flags, finite eye positions between 35 and 90 mm apart and within 350 mm of the sensor. Require the combined world direction to have finite components and norm within 0.001 of one. Normalize accepted quaternions and directions. Report exclusions by the first failed condition. These checks cannot detect every bad measurement.

## Pose check independent of the alignment outcome

The metadata leaves the Euler convention tentative. The [publisher’s geometry code](https://github.com/argusscience/argus-gaze/blob/main/argus_gaze/geometry.py) describes local axes in world coordinates. Interpret the stored x, y, z, w quaternion as an active sensor-to-world rotation R. On usable episode 1 samples, examine the vector from left eye to right eye in metres. Compute root mean squared Euclidean distance from its mean after applying R transpose, after applying R instead, and with no rotation. Check the analogous sensor-to-eye-midpoint vector as a diagnostic. Proceed only if the first interocular residual is at most 3 mm and less than half each alternative. A passing test demonstrates internal consistency of derived fields, without independently validating the tracker.

## Predictions and reporting

Use slots 0 through 29 for calibration and the remainder for evaluation. Require at least ten eligible calibration samples per episode, otherwise mark that episode unavailable. The head method averages R transpose times measured gaze over calibration slots, then normalizes the mean. Rotate this one vector by each later R. The comparison simply retains the normalized mean world direction over the same calibration slots. Neither method updates during evaluation. Neither fixes a point in space. A change of eye position alone can alter the direction to a stationary point.

Measure the angular separation in degrees from the recorded direction. Report median (primary), 90th percentile using linear interpolation, counts within 5 and 10 degrees, and coverage. The thresholds are descriptive choices. Show per-second medians on the nominal clock including the final partial second. For episode 1 also separate rotations of at least 10 degrees from the first usable calibration orientation, including roll. As a sensitivity check, summarize evaluation samples that also land on the table within 50 mm of centre in the device’s surface coordinates. That surface estimate comes from the same tracker. Neither this subset nor the instructed task certifies a fixation.

Argus Science (2026). *ET3Space workcell: gaze during targets, head movement and pick and place.* Hugging Face dataset argus-science/et3space-workcell. © 2026 Argus Science LLC, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sightline computes new aggregate diagnostics from the numeric records.
