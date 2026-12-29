# Can a local detector suggest the shopper’s head?

**On 57 of 60 staged retail photos, the detector returned one box that closely overlapped the selected head.** Two other suggestions overlapped poorly. One photo had two candidates. A suggestion is a starting point for drawing. Check the intended shopper and adjust the box before estimating gaze, even when only one candidate appears.

## How often could a suggestion help?

We followed the [frozen plan](placement-protocol.md) on the same 30 people and two cameras as the [GOO-Real photo survey](survey-results.md), plus all 12 [synthetic stills](stills-protocol.md). The existing [Tinylens detector](detection.md) saw the unmarked RGB pixels decoded from each 1280 × 720 JPEG. We kept its original filters and used no tracking. A suggestion required exactly one detected box at least 2% wide and 2% high. Every photo with one box passed that size check.

A match requires intersection over union (IoU) **strictly above 0.50** against the annotated head or the synthetic mesh projection. IoU divides the area common to both boxes by their combined area. The last column asks whether *any* box matched. That diagnostic uses the reference after detection. It cannot tell the app which shopper to select.

| Source | Photos | No box | One box | Multiple | Suggestions matching | Any box matching |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Retail, camera 0 | 30 | 0 | 30 | 0 | 29/30 | 29/30 |
| Retail, camera 1 | 30 | 0 | 29 | 1 | 28/29 | 29/30 |
| **Retail, both cameras** | **60** | **0** | **59** | **1** | **57/59** | **58/60** |
| Synthetic, head turns | 8 | 0 | 8 | 0 | 8/8 | 8/8 |
| Synthetic, steady head | 4 | 0 | 4 | 0 | 4/4 | 4/4 |

All 60 retail photos had some overlap with the selected head. Among the 59 suggestions, median IoU was 0.822 and the middle half ranged from 0.760 to 0.879. The two misses had IoU 0.343 and 0.149. **One candidate can still be the wrong person.** Overlap cannot distinguish picking someone else from drawing a box of the wrong size. The two-candidate photo had one match and one completely disjoint box. The rule left that photo for manual marking.

The detector could suggest a box on **98.3%** of pilot photos (59/60). **96.6% of suggestions** matched (57/59), covering **95.0% of all pilot photos** (57/60). Twenty-eight participants had a matching suggestion in both views, one in one view and one in neither. Resampling 30 participants with both photos together 10,000 times gave descriptive 95% intervals of 95.0–100% for obtaining a suggestion and 86.7–100% for obtaining a matching suggestion per photo. These staged scenes tell us little about crowded aisles. The study measured neither operator time saved nor how often an operator would accept a suggestion.

## What changed in the gaze estimate?

Gaze-LLE reproduced all 60 archived retail decisions and all 12 synthetic decisions with the original head boxes. For every valid suggestion we changed only the box, including both poor matches. A correct answer required the exact zone or a correct outside call. Unknown received no credit. The photo with multiple candidates had no suggested-box run.

| Scored photos | Head box | Correct | Wrong | Unknown | False shelf calls |
| --- | --- | ---: | ---: | ---: | ---: |
| All 60 retail | Annotated | 30 | 15 | 15 | 2/23 |
| Same 59 retail | Annotated | 29 | 15 | 15 | 2/23 |
| Same 59 retail | Suggested | 30 | 16 | 13 | 2/23 |
| Same 10 synthetic | Projected | 3 | 0 | 7 | 0/1 |
| Same 10 synthetic | Suggested | 2 | 1 | 7 | 0/1 |

On the 59 paired retail photos, 53 decisions stayed the same including unknown. The two runs agreed on every one of the 42 photos both answered, with 27 correct. All six changes were on camera 0. Four unknowns became answers, three of them correct. Two correct answers became unknown. The small net change gives little reason to expect a gaze accuracy gain.

All 12 synthetic suggestions matched, with median IoU 0.745. We excluded two scripted transitions from gaze scoring. At 12.75 seconds in the head-turn film, IoU was 0.857 but the estimated zone changed from the correct A2 to A1. All four steady-head pictures remained unknown.

## Timing and reproduction

On this Intel Arc 140V with OpenVINO 2026.5.1 FP16, the detector took a median **36.5 ms** per retail photo and 53.2 ms at the 95th percentile. We warmed it once on a blank array and timed the `predict` call, including resizing, inference and box filtering. This excludes model loading and compilation, JPEG decoding, the HTTP request, gaze estimation and review. Actual wait time can differ, especially on first use or another device.

Run `python -m scripts.placement_score` from the project root for the [offline checks](../scripts/placement_score.py). They verify the frozen plan and [results](placement-results.json), survey totals, paired arithmetic, participant intervals and synthetic overlaps. The results contain aggregate retail counts and individual synthetic examples only. The checks need no retail images, network or model weights. They cannot independently verify the detector’s retail predictions.

For a full [inference replay](../scripts/placement_study.py), use the prepared [Intel environment](reproduction.md#exercise-inference) with both models and the original authorized [survey inputs](reproduction.md#photo-survey-and-matched-groups). The replay reads the verified annotation cache and the already normalized 60-photo survey. To recreate those inputs in a separate working copy, run `python -m scripts.survey_study prepare` after preparing the benchmark cache. Browser and encoder versions can affect the input digest. The archived browser version was 159.0.8154.113. No new reader answers are needed.

In PowerShell, run the following from the project root.

```powershell
$env:SIGHTLINE_DEVICE = 'intel-gpu'
uv run --no-sync python -m scripts.placement_study
```

The replay compares every result except elapsed time in memory and leaves the first measurements intact. A second run on the same device reproduced all non-timing results. No hosted model call was made.
