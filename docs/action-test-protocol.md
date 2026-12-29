# How many frames buy a better action estimate?

## Question

On the [original MERL Shopping participant test split](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt), does showing the two endpoints of a half-second window preserve most of the improvement seen with five frames? Can a still decide which instants deserve a second reading? The [validation pilot](actions.md) motivated both questions. This follow-up fixes the sampling, prompts, routing rule and summaries before extracting the test frames, measuring their motion or inspecting any test predictions. It is a comparison on known instants, with future context. It cannot establish continuous event detection or real-store precision.

## Data

Use only first sessions for participant numbers 27 through 41, with a maximum of one instant per participant and label. Keep all six classes and the eligibility rule from the [validation protocol](action-protocol.md). One-based 30 fps frame labels are treated as inclusive. A run needs at least 21 consecutive frames with just that label. Only internal unlabelled runs are eligible for Other. Use the smallest ASCII SHA-256 of `merl1/{participant}/{class}/{first}/{last}` and the earlier middle frame. No selection on the basis of visibility, outputs or the trained baseline’s availability. Report missing cases without substitution. Compute the number and median duration of eligible runs separately by label.

Verify the original label archive hash, subject split and source video format. Keep all video, raw annotations, input folders, assignment IDs and response receipts in a private local research folder. See [Singh et al., CVPR 2016](https://doi.org/10.1109/CVPR.2016.216) and the publisher's research terms. No public example images may be taken from these recordings.

## Conditions

1. Centre still at t.
2. Ordered endpoints at t − 8 and t + 8, with no centre frame.
3. Ordered sequence at t − 8, t − 4, t, t + 4, t + 8.

Decode once at native 920 × 680. Encode lossless PNG, preserve pixel values within paired presentations and verify file hashes. Use opaque codes, filenames 1.png through N.png, and randomize presentation order with Python random.Random(6126127). One fresh GPT-6.3 Astra reader in Codex per presentation. No inherited conversation, target label, class distribution, baseline output or other examples. For the first and third conditions reuse the validation cues verbatim. For the endpoints use the following cue.

> Two overhead images show one shop scene in time order, about 0.53 seconds apart. Classify the visible action occurring midway between the two images.

Use the shared task and seven-word vocabulary in the pilot unchanged after every cue. First final answer only. Preserve unknown and count invalid responses as unknown. Keep failure counts separately. A tool failure before any answer can be retried in a new context. Audit reader model, image paths, order and prompt against the original request. Each arm is defined by its images and corresponding cue. The endpoint condition requires classifying an intervening moment that the reader cannot see directly. A comparison with five frames includes both the centre image and the two intermediate frames.

## Operational replay

Treat reach, withdraw and inside as the three hand phases. Freeze one rule. If the still calls a hand phase, substitute the endpoints answer including unknown. Otherwise keep the still. Count the still plus two extra images per referral, and one plus one requests. This is an offline policy replay, with recorded choices for every condition. A frame count is a workload proxy. There are no dollar, throughput or real API latency estimates from this trial.

## Comparisons

- Primary outcome is the paired change in the fraction of correct choices over all selected moments when moving from endpoints to five frames. Count unknown as not correct. Report the interval in percentage points, gains and losses. The endpoint alternative will be described as within five points only if the upper limit of the five-frame advantage is below five percentage points. A wide interval leaves this undecided.
- Report the same contrasts for still to five, still to endpoints and replay to five. Report exact counts and unknowns by class, confusion tables, unweighted mean class recall, coverage, accuracy conditional on answering, and hand phases pooled into one class. Show sensitivity and false calls of the pooled hand class, shelf inspections called product and product inspections called shelf. Keep ordered reach versus withdrawal distinct.
- Show the distribution of within-participant differences. Compute paired 95% percentile intervals from 20,000 resamples of participants with replacement, retaining all their selected rows. Use numpy.random.default_rng(731226), sorted participant indices and the same draws for every contrast. Use ratios of summed correct counts to summed eligible counts. The sample is staged, on the same camera as the pilot and potentially familiar to the underlying model. Intervals quantify participant variation only.
- Report motion-only direction on known reaches and withdrawals with the original Lucas–Kanade rule. It has an easier two-way task. Also record a directional result for a simpler two-image version, using the same rule between the two endpoints. Do not use ground truth to pick whichever performs better for a particular clip.
- Exploratory comparison with the publisher’s trained model only if the class mapping can be independently established from its own reported segment scores, without optimizing against target labels. Use maximum absolute error 0.00002 for the unique match of event maxima with action columns, leaving background. Without a unique assignment omit this comparison. To handle unknown 30 fps to 15 fps phase, enumerate both starting frames, both thumbnail numbering origins and both rounding directions. Keep the original sample. Compare on the subset where all eight maps yield the same valid six-frame chunk, reporting coverage, and show the range under the individual maps. Treat any extra trimming or timing drift as a limitation. The model uses broader temporal context and labelled training data. Neither its scores on this selection nor Astra’s are directly comparable with published full-stream metrics.

The held-out data have one use in this design. Keep errors and missing strata in the results, and label any analysis added after scoring as exploratory.
