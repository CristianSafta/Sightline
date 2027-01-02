# Can Astra see a change that head tilt misses?

**In 26 of 28 pairs where head tilt pointed the wrong way, Astra picked the photograph with the steeper instructed look.** It declined the other two. With the eye region hidden, it declined all 28. The result makes a case for preserving enough detail around the eyes when comparing two close views. It does not establish which product someone looked at in an aisle.

Open **Shopper → Astra readings → Gaze change**. Choose **When head tilt disagrees**. Compare the first three rows, then pick **Always disagrees**. The controls below the chart let you follow each pair across two methods. In [Try a cutoff](elevation-turn.md) the head instruction changes between recordings. That additional test uses Intel’s local estimator.

### What is the correct answer?

The [Gaze4HRI study by Sezer et al.](https://arxiv.org/html/2605.04770v1#S4.SS4) asked people to look at tabletop markers. Their headband and motion capture provide a calibrated eye position and head orientation. We calculated the ray from that position to the **instructed** marker. We have no independent measurement of the eyes’ rotation or whether someone held the requested fixation. These are two distances on a table. At a shelf, even the steeper of two looks can still land on the same product.

We took one pair per person for each of three head instructions. In each pair the closer marker, H5, lies at the steeper angle. This holds in the world, the camera and the head frames. Which picture belongs on the left was balanced within every head instruction. The H5 recording came **later in 149 of 150 pairs**. Balancing screen side cannot remove that confound. A change in posture or another cue correlated with capture order might help. The [plan](elevation-protocol.md) fixes the task, order and comparisons before the model readings.

**Astra** saw two full-detail head crops side by side and could choose left, right or no clear difference. It had no target diagram, scene labels or feedback. Each photograph pair was shown uncovered, with the same grey band over the eyes in each half, and with that band moved onto the lower face. The crops do include surrounding features. The eye cover can also hide eyelids, eyebrows and glasses. A difference between covers cannot locate a specific eye feature or establish a mechanism.

**Intel** received the original frames and published head boxes at the same times. A face detector had to find a single face centered inside the corresponding head box. The [FP32 gaze estimator](https://docs.openvino.ai/2023.3/omz_models_model_gaze_estimation_adas_0002.html) uses two eye patches and estimated pose. We aligned the patches for roll, undid the roll on the output vector and compared the estimated downward angles. It had access to different pixels from Astra. The measured head baseline uses extra motion-capture equipment. This tests complete ways to answer the question, with differing inputs.

## Results on the same 150 pairs

We used 50 people, three pairs each. The difference in instructed elevation ranged from 8.32° to 13.44°, with a median of 10.26°. The median change in measured head pitch was only 0.82°. The reference directions never tied. Randomly choosing a side on every trial would average 75 correct.

| Method | Correct | Opposite | Unclear | Correct out of 150 | 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Astra, uncovered | 143 | 0 | 7 | 95.3% | 90.7–98.7% |
| Astra, lower cover | 140 | 0 | 10 | 93.3% | 88.0–97.3% |
| Astra, eye cover | 31 | 0 | 119 | 20.7% | 12.7–28.7% |
| Measured head tilt | 122 | 28 | 0 | 81.3% | 74.0–88.0% |
| Intel, eyes and pose | 137 | 8 | 5 | 91.3% | 84.7–96.7% |
| Intel, require 2° | 81 | 1 | 68 | 54.0% | 44.0–64.0% |
| Intel, require 5° | 15 | 0 | 135 | 10.0% | 4.0–17.3% |
| Intel, pose network alone | 109 | 36 | 5 | 72.7% | 64.0–80.7% |
| Intel, share mean pose | 136 | 9 | 5 | 90.7% | 84.7–96.0% |
| Intel, skip roll alignment | 136 | 9 | 5 | 90.7% | 84.0–96.0% |

The uncovered reading got all three trials right for 45 of 50 people, two for three people and one for two people. The seven unclear replies count against the success rate. Zero opposite answers in this sample is no guarantee against future mistakes.

The Intel detector’s expanded face region crossed an image edge in ten frames of five pairs. They count as unclear. The pose network sees the whole face including the eyes. Sharing the explicit pose input between frames leaves eye patches, landmark placement and other pose cues free to differ. The 2° and 5° cutoffs apply to the model’s **estimated** change. These can be much smaller than the change in the reference.

### Where the answers changed

For each row, “first only” means the first method got the pair right and the second did not. The final column gives first minus second as a change in percentage points over all pairs.

| Comparison | Both right | First only | Second only | Neither | Change (95% interval) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Uncovered vs measured head | 117 | 26 | 5 | 2 | +14.0 (+6.0 to +22.7) |
| Lower cover vs eye cover | 31 | 109 | 0 | 10 | +72.7 (+64.0 to +80.7) |
| Uncovered vs lower cover | 139 | 4 | 1 | 6 | +2.0 (−0.7 to +5.3) |
| Uncovered vs eye cover | 31 | 112 | 0 | 7 | +74.7 (+66.0 to +82.7) |

Across people, the lower cover produced more correct calls than the eye cover for 46 and tied for four. The uncovered reading beat measured head tilt for 18 people, tied for 29 and lost for three.

All **109** differences between the two covers were changes from correct to unclear when the band moved over the eyes. The more conservative answer can be the useful one. In [a different tabletop experiment](referent-stress.md), reducing image detail led to many confident-looking answers that missed a change. The way information is lost matters.

The following are complete three-by-three tables. Read the first method down the rows and the second across the columns. The three numeric columns always refer to the second method.

| First method and result | Second method | Correct | Opposite | Unclear |
| --- | --- | ---: | ---: | ---: |
| Uncovered, correct | Measured head | 117 | 26 | 0 |
| Uncovered, opposite | Measured head | 0 | 0 | 0 |
| Uncovered, unclear | Measured head | 5 | 2 | 0 |
| Lower cover, correct | Eye cover | 31 | 0 | 109 |
| Lower cover, opposite | Eye cover | 0 | 0 | 0 |
| Lower cover, unclear | Eye cover | 0 | 0 | 10 |
| Uncovered, correct | Lower cover | 139 | 0 | 4 |
| Uncovered, opposite | Lower cover | 0 | 0 | 0 |
| Uncovered, unclear | Lower cover | 1 | 0 | 6 |
| Uncovered, correct | Eye cover | 31 | 0 | 112 |
| Uncovered, opposite | Eye cover | 0 | 0 | 0 |
| Uncovered, unclear | Eye cover | 0 | 0 | 7 |

All intervals use the same 20,000 bootstrap draws of 50 **people** with replacement. Each person brings all three head instructions and all methods into the draw. We used NumPy PCG64 seed 931721 and the 2.5th and 97.5th percentiles with linear interpolation. These descriptive intervals reflect differences between people here. They omit model repeatability, measurement error and transfer to other cameras. We do not know whether the models had prior exposure to this dataset.

## Changing the time, pose or picture order

**Changing the time** can change which side a head-only rule would choose. We checked the direction at every frame labelled open by all annotators within 500 ms of each midpoint. That meant 8,656 timestamps and 125,267 possible pairings. The requested marker order never reversed. Its smallest gap was 7.15°. The head order was stable in 105 of 150 pairs and changed in the other 45. This [timing check](elevation-timing.md) keeps the original readings. We gave the readers no alternative frames.

The table counts correct, opposite and unclear in that order. The same person can contribute to several rows. The first three and next two lines are separate ways of partitioning the full set. The last two filters overlap.

| Head and timing | Pairs | People | Uncovered | Lower cover | Eye cover | Head tilt | Intel |
| --- | ---: | ---: | --- | --- | --- | --- | --- |
| Always agrees | 90 | 43 | 86 / 0 / 4 | 84 / 0 / 6 | 29 / 0 / 61 | 90 / 0 / 0 | 80 / 7 / 3 |
| Always disagrees | 15 | 13 | 13 / 0 / 2 | 12 / 0 / 3 | 0 / 0 / 15 | 0 / 15 / 0 | 15 / 0 / 0 |
| Depends on time | 45 | 29 | 44 / 0 / 1 | 44 / 0 / 1 | 2 / 0 / 43 | 32 / 13 / 0 | 42 / 1 / 2 |
| Agrees at selected frame | 122 | 48 | 117 / 0 / 5 | 115 / 0 / 7 | 31 / 0 / 91 | 122 / 0 / 0 | 110 / 7 / 5 |
| Disagrees at selected frame | 28 | 21 | 26 / 0 / 2 | 25 / 0 / 3 | 0 / 0 / 28 | 0 / 28 / 0 | 27 / 1 / 0 |
| Absolute pitch change ≤1° | 82 | 44 | 78 / 0 / 4 | 77 / 0 / 5 | 2 / 0 / 80 | 59 / 23 / 0 | 72 / 8 / 2 |
| Total rotation ≤2° | 103 | 45 | 99 / 0 / 4 | 96 / 0 / 7 | 8 / 0 / 95 | 79 / 24 / 0 | 92 / 8 / 3 |

**Pose, answer side and exclusions.** Counts below are correct out of the indicated pairs. The first three rows refer to the instructed head position. The next two refer to the side containing H5. The exclusions remove the geometry pilot participant, the one pair where the camera shifted more than 1 mm or rotated more than 1°, or the five pairs that needed the fallback eye band. These are diagnostic subsets. All 150 pairs stay in the primary comparison.

| Included pairs | Pairs | People | Uncovered | Lower cover | Eye cover | Head tilt | Intel |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Left | 50 | 50 | 50 | 48 | 10 | 42 | 45 |
| Middle | 50 | 50 | 47 | 47 | 13 | 42 | 46 |
| Right | 50 | 50 | 46 | 45 | 8 | 38 | 46 |
| Correct side A | 75 | 50 | 71 | 71 | 18 | 63 | 67 |
| Correct side B | 75 | 50 | 72 | 69 | 13 | 59 | 70 |
| Omit pilot | 147 | 49 | 140 | 137 | 28 | 119 | 134 |
| Omit camera shift | 149 | 50 | 143 | 140 | 31 | 121 | 136 |
| Four landmark crops | 145 | 49 | 138 | 135 | 30 | 117 | 137 |

**Reversing the two photos.** We chose one pair per person in advance. Astra picked the same photograph twice in 46 of 50 cases. All 46 were right. It picked a different photograph zero times. It was unclear twice on two pairs and unclear only in the original order on two more. This makes 46/50 correct in the original layout and 48/50 in reverse. A fresh context can change an answer even without a layout change.

**Keeping the same marker.** We took two pictures from one recording per person. They were 1.30–1.53 seconds apart, median 1.50 seconds. All 50 were within 1° of the same instructed elevation. The median absolute change was 0.025° and the maximum 0.284°. Astra gave 49 unclear responses and picked B once. That was the later picture. The head and eyes could still move. These controls cannot establish a product switch or make every directional call a visual error.

| Reader on the 50 short controls | A | B | Unclear | Selected later frame |
| --- | ---: | ---: | ---: | ---: |
| Astra | 0 | 1 | 49 | 1 |
| Intel, eyes and pose | 25 | 23 | 2 | 34 |
| Intel at 2° or 5° | 0 | 0 | 50 | 0 |
| Intel, pose alone | 29 | 19 | 2 | 14 |
| Intel, shared pose | 25 | 23 | 2 | 34 |
| Intel, unaligned | 24 | 24 | 2 | 33 |

Two short controls had unusable expanded face crops in both frames. Without a cutoff the other 48 all had a nonzero local difference. At 2° the local model gave zero directions. In a much harder [test with different head instructions](elevation-turn.md), the same cutoff yielded a direction on 141 of 300 unchanged-marker comparisons. It would be a mistake to train or approve an alarm using just the 50 short controls.

## What the result changes

Try **Counts → Visit details → Pair 1 → Check first looks** to see whether one mistaken opening could erase the lead. When the angle is uncertain, **Ignore first looks** still preserves what the hand and product did. [Asking Astra for a second opinion](elevation-routing.md) is one use of an image budget. The replay shows both what this might recover and what errors would survive.

The next [retail trial](visit-pilot.md) needs counterbalanced order, changes in head direction while a target stays fixed, enough detail to test the eye cue, and a synchronized eye reference. An early photograph and a later reach are separate observations. The two-marker result gives no evidence of a purchase or of what a shopper meant to do.

The [follow-up with different head instructions](turn-pairs.md) puts the near marker first and second equally often. It uses the same 50 people, adds unchanged-marker comparisons and distinguishes a good ordering from evidence of a switch.

## How the readings were checked

All 550 first replies used separate GPT-6.3 Astra contexts in Codex. Each context read the assigned question and saw one image containing two panels. The presentation audit found 550 distinct sessions, no failed presentations and no malformed responses. We verified the image bytes, prompt bytes, displayed paths and reply order. The 550 presentations include 150 unmarked, 150 eye covers, 150 lower covers, 50 reversals and 50 short controls. They are repeated observations of 50 people.

The grouping codes allow a recount by person. They are reproducible pseudonyms. Someone with the source roster and assignment procedure can align them with that study. The public ledgers omit names, photographs, timestamps, source participant numbers and Codex session IDs.

## Reproduce the comparison

The [public observations](elevation.json) give a panel letter and group for every comparison, including unclear replies. The [intervals](elevation-intervals.json), [routing replay](elevation-routing.json) and [turn results](elevation-turn.json) are separate. The standard Python command checks the protocol and file digests, the display assignment, subgroup sizes and agreement between the two local result sets. Use `--detail` to include every cross-tabulation, cutoff and image size. The last two commands also need NumPy from the locked base environment.

~~~sh
python -B -S -m scripts.elevation_check
python -m tools.elevation.report
python -m tools.elevation.routing
~~~

**To repeat the CPU inference**, use a clean checkout and the eight dated ZIPs accompanying the [authors’ public dataset](https://drive.google.com/drive/folders/1ubiHeMHoHYO4jhBJ71hVH4rFAYd0VefY?usp=sharing). Check their [guidance](https://drive.google.com/file/d/1geqGTLEBqbfL8l44pbsuBl62g7HsKEcD/view). Replace `PRIVATE_FOLDER` with the local archive folder. The selected source needs several gigabytes in addition to those archives. Keep the source, crops, precise times, IDs and predictions private. These commands use Python 3.12 on Windows and a CPU. After the sync, use the project environment for the commands. The weights command downloads and verifies 36,393,373 bytes from Intel.

~~~sh
uv sync --frozen --inexact --extra intel
uv run --no-sync python -m tools.elevation.archives PRIVATE_FOLDER .local/elevation14/source
uv run --no-sync python -m tools.elevation.window .local/elevation14/source
uv run --no-sync python -m tools.elevation.weights --download --weights .local/models/elevation
uv run --no-sync python -m tools.elevation.packets --weights .local/models/elevation
uv run --no-sync python -m tools.elevation.replay
uv run --no-sync python -m tools.elevation.scales --weights .local/models/elevation
uv run --no-sync python -m tools.elevation.turn --replay
~~~

The original run used range reads and checked the selected ZIP members’ CRCs and the combined SHA-256 for 3,006 extracted files. We did not verify the eight entire archives during that run. The offline extractor requires the [whole archive checksums](../tools/elevation/archives.json) as well. The two paths use the same extracted-file digest. The original packets were regenerated byte for byte twice. A different video decoder or math library may produce different bytes.

[Local replay](../tools/elevation/replay.py) checks each image and prompt, geometry, display order, group, pose and categorical CPU result against the public record. It takes only Astra’s letters from the public rows. It can run without the private Astra sessions. The [original scorer](../tools/elevation/readings.py) additionally checks the private first-reply records and compares the export. Rerunning a model would create a new study. Neither the source photos nor the individual logs are in the distribution.

**Attribution.** Adapted from [Gaze4HRI](https://gazeforhri.github.io/), Sezer et al., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [source license](https://drive.google.com/file/d/1vtFqLA_i2-Xi4nYAhpMfN3xSchqbDnPE/view). Sightline selected two targets, synchronized recorded measurements, constructed the image pairs and covers, and derived the results. The [CPU implementation](../tools/elevation/ov_gaze.py) adapts Intel’s [Open Model Zoo gaze demo](https://github.com/openvinotoolkit/open_model_zoo/tree/1b8ed573991e915937610b99dcc6cdfa4f68de6a/demos/gaze_estimation_demo/cpp) with [Apache 2.0 notices](../tools/elevation/LICENSE-OMZ.txt). The four models come from the [2023.0 FP32 release](https://github.com/openvinotoolkit/open_model_zoo/tree/1b8ed573991e915937610b99dcc6cdfa4f68de6a/models/intel). No weights are bundled.
