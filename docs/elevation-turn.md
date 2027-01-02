# The head turns but the marker stays put

**A two-degree change can be a poor reason to count a new product.** The local gaze model gave 0 directions in 50 same-marker comparisons from a single short recording. Across separate recordings with a change in head instruction it gave 141 in 300. At least one such call affected 44 of 50 people.

These are derived comparisons on the same [Gaze4HRI](https://gazeforhri.github.io/) participants used in the [Astra study](elevation.md). The [test plan](elevation-turn-protocol.md) fixes the filters and image reductions. Every result below uses [Intel’s eye and pose estimator](https://docs.openvino.ai/2023.3/omz_models_model_gaze_estimation_adas_0002.html). It compares the two estimated downward angles in the camera view. **Astra was not asked to score new turns.**

## Keep the same person and marker

For each person, take the two tabletop markers visible under all three head instructions. Pair the left and middle instructions, middle and right, and left and right. Each person supplies six unchanged-marker and six changed-marker comparisons. Each photo is used more than once. The short control instead uses one pair per person about 1.5 seconds apart, within a single trial.

At the original resolution, choose a direction for a difference of **at least 2°**. Report the other pairs separately by whether both predictions were available. The final column counts people with one or more directional answers over people in the subset.

| Same marker | Pairs | Direction | Below cutoff | No usable crop | People |
| --- | ---: | ---: | ---: | ---: | ---: |
| Short control | 50 | 0 | 48 | 2 | 0 / 50 |
| Different head instructions | 300 | 141 | 147 | 12 | 44 / 50 |
| Left and middle | 100 | 40 | 56 | 4 | 28 / 50 |
| Middle and right | 100 | 42 | 54 | 4 | 29 / 50 |
| Left and right | 100 | 59 | 37 | 4 | 37 / 50 |
| Little camera motion | 104 | 47 | 49 | 8 | 28 / 38 |
| Similar elevation | 242 | 116 | 121 | 5 | 42 / 50 |
| Both checks | 84 | 40 | 41 | 3 | 25 / 34 |

Every unavailable reading here had an expanded face crop that crossed an image edge. The counts for each cutoff keep those cases separate from small estimates.

The head can move the eye origin. For the same marker, absolute world elevation changes by a median of 0.42° and up to 4.23°. **Similar elevation** keeps only changes of at most 1° in both world and camera coordinates. **Little camera motion** means at most 1 mm of movement and 1° of rotation. Even with both checks, nearly half the pairs produce a direction. Estimates, actual eye orientation, illumination and camera conditions can all change between recordings. The [reference](https://arxiv.org/html/2605.04770v1#S3) describes the task, without measuring the eyes’ true rotation.

## Change the marker

The person receives one instruction for each marker. The nearer point H5 requires a steeper look. Every pair has a direction in the reference. Within each pose, the two marker pictures also come from separate trials.

| Different markers, 2° | Pairs | Correct | Opposite | Below cutoff | No usable crop |
| --- | ---: | ---: | ---: | ---: | ---: |
| Same head instruction | 150 | 81 | 1 | 63 | 5 |
| Different instructions | 300 | 161 | 25 | 102 | 12 |
| Left and middle | 100 | 53 | 6 | 37 | 4 |
| Middle and right | 100 | 55 | 6 | 35 | 4 |
| Left and right | 100 | 53 | 13 | 30 | 4 |
| Little camera motion | 104 | 57 | 7 | 32 | 8 |

The proportion correct looks stable at about 54% across the first two rows. Counting the opposite answers changes the picture. The system gave the opposite direction in 1 of the 82 calls with matching pose instructions and 25 of 186 with different instructions. The second comparison reuses pictures from the first. The contrast cannot isolate the effect of pose.

### Does a different cutoff fix this?

Keep all 300 pairs in each set with different head instructions. A 0° setting still withholds exact ties.

| Cutoff | Changed, correct | Opposite | Below | Failed | Same, direction | Below | Failed | People affected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0° | 225 | 63 | 0 | 12 | 288 | 0 | 12 | 48 / 50 |
| 2° | 161 | 25 | 102 | 12 | 141 | 147 | 12 | 44 / 50 |
| 5° | 71 | 5 | 212 | 12 | 29 | 259 | 12 | 13 / 50 |

At 5° the direction is right for 71 of 76 answered changes, or 71 of 300 including withheld pairs. There are still 29 calls without a marker switch. None of these settings was validated in a store. The ratio of changed to unchanged pairs was chosen for this test. It cannot tell an operator how often a camera alert would represent a real change of product.

## Reduce the image detail

Repeat all four networks after averaging disjoint square blocks over the entire original frame. Scale the provided head box accordingly. Keep the same 2° cutoff. For the 150 different-marker pairs with matching head instructions, count a gain only if a previously opposite or unanswered call becomes correct. A loss means a previously correct call no longer is. Here all gains and losses come from movement across the cutoff.

| Frame size | Correct | Opposite | Below | Failed | Correct at both sizes | Gained | Lost | Directions in 50 short controls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1920 × 1080 | 81 | 1 | 63 | 5 | 81 | 0 | 0 | 0 |
| 960 × 540 | 78 | 1 | 66 | 5 | 72 | 6 | 9 | 0 |
| 480 × 270 | 74 | 0 | 71 | 5 | 70 | 4 | 11 | 1 |
| 240 × 135 | 76 | 4 | 65 | 5 | 57 | 19 | 24 | 5 |

Reducing both dimensions eightfold changes the number correct by just five. It replaces 19 of the correct cases and loses 24 others. Three previously unanswered comparisons now point the wrong way. The short controls give five directions. This reduction cannot specify the distance, exposure or optics needed in a store.

| Different head instructions at 2° | Correct / 300 | Opposite | Below | Failed | Same, direction / 300 | Below | Failed | People affected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 161 | 25 | 102 | 12 | 141 | 147 | 12 | 44 / 50 |
| Half | 166 | 25 | 97 | 12 | 143 | 145 | 12 | 44 / 50 |
| Quarter | 159 | 21 | 108 | 12 | 132 | 156 | 12 | 42 / 50 |
| Eighth | 138 | 21 | 129 | 12 | 115 | 173 | 12 | 37 / 50 |

## Use the result

In Shopper, **Counts → Visit details → Check first looks** shows what a changed label could do to a report. **Ignore first looks** keeps the reach and item observations. Before saving a draft, [Recheck first look](customer.md#recheck-a-doubtful-look-before-saving) opens picture 1 alone. Replacing that reading leaves the reach and item state unchanged. An uncertain look can stay unclear. Avoid choosing a replacement label because it makes a pattern stronger.

Stronger evidence would require a [prospective test](visit-pilot.md) with synchronized eye references and independent hand observations. Include trials where someone turns while looking at the same marker. Randomize the order of target cues and keep the head instructions independent of the change.

The [head-turn comparison with Astra](turn-pairs.md) reuses the 600 different-instruction pairs here. Each set tests both changes and two controls, with the same four source photographs.

## Recount

Run `python -B -S -m scripts.elevation_check --detail` for every subgroup, cutoff, scale, person count and paired transition. The [800 comparison records](elevation-turn.json) contain categorical outcomes and grouping flags. The group codes can be aligned with the source study by reproducing the assignment. The [reproduction instructions](elevation.md#reproduce-the-comparison) explain how to repeat the original inference. The full-size replay reproduced all 386 numeric estimates in resolved pairs and the failure descriptions for seven unresolved pairs. None of the source photographs is included.

Derived from [Gaze4HRI](https://gazeforhri.github.io/), Sezer et al., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sightline selected the trials, paired them across instructions, reduced the image resolution and computed the reported estimates.
