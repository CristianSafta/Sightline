# Does temporal context separate reaching from inspecting?

## Question and scope

Can a reader distinguish a shopper with a product in hand from someone inspecting the shelf? Can the same reader tell a reach toward the shelf from a withdrawal? Compare a single still with an ordered five-frame window on identical labelled instants. Then reverse the window in a separate request. This is an exploratory validation pilot with the [MERL Shopping Dataset](https://www.merl.com/research/highlights/merl-shopping-dataset) from [Singh, Marks, Jones, Tuzel and Shao, CVPR 2016](https://doi.org/10.1109/CVPR.2016.216). The data are for research and education under the [publisher’s terms](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt). Do not include images, video, labels or identifiable records in the deliverables.

This document fixes the pilot before reading any target frames or measuring motion on the validation examples. The design used a single developmental view of the first training participant reaching, metadata including interval counts, the original label documentation and [a secondary description of frame numbering](https://huggingface.co/datasets/Voxel51/MERL_Shopping_Dataset). The source is a staged overhead camera. The task asks about the action centred in an already selected moment. It cannot give an event rate, false alerts per hour, real-store performance, the probability of removal, gaze direction, purchase or intent.

## Sampling

1. Take the first session for each of the six original validation participants (numbers 21 to 26). Use the complete raw 920 × 680 videos at 30 frames per second. The publisher’s separate prediction results use 15 fps and do not set the timing here. Treat each MATLAB tlabs interval as one-based and inclusive. Tag each frame by the set of actions present. More than one distinct action disqualifies a frame. Zero active actions defines background.
2. For each of the five actions and background, find contiguous single-class runs with at least 21 frames. A midpoint is the earlier of the two middle frames for an even length. For background require the whole candidate run to lie between the first and last labelled frames. Select one run per class per recording by the smallest lowercase SHA-256 of the ASCII string `merl1/{participant}/{class}/{first}/{last}`. All numbers are decimal integers without zero padding. Class numbers are 1 to 5 in the published order and 0 for background. If no run qualifies keep a missing record. No frame substitutions after viewing. Select all eligible classes even if one is missing.
3. Present only the decoded full-resolution centre image, or the five images at offsets −8, −4, 0, +4, +8 frames from that instant. Both endpoints are at least two frames inside the run, reducing sensitivity to annotation boundaries. Each presentation spans 0.533 seconds or one instant. Save lossless PNGs from the same sequential decode. Remove file metadata, labels and timestamps. Identical input frames must have identical bytes across conditions.
4. For reach and withdraw only, also submit the five PNGs in reverse order. Use new opaque request codes, identical filenames within each case and the identical multi-frame prompt. The intended direction flips by construction. It is a counterfactual about **visible movement**, not a relabelling of a pick as a put. Reverse individual decoded images in time, without re-encoding a movie. Source compression can still leave artifacts, as discussed in [Bader et al.](https://arxiv.org/abs/2612.17284).

## Blind task

Each presentation goes to an independent fresh GPT-6.3 Astra context in Codex. Give it no inherited conversation, reference answer, other examples, model predictions or information on class balance. Randomize the request order with a recorded seed. Read each requested image once in display order. An interrupted read with no model choice may be retried with a fresh reader and recorded. Freeze the first final answer. Count invalid answers as unknown and record them separately. Keep the response, opaque request code and presentation digest for replay. No live API calls or model training.

Use the following cue for a still.

> One overhead image shows a moment in a shop. Classify the visible action at this instant.

For a sequence use the following cue.

> Five overhead images show one shop scene in time order, about 0.13 seconds apart. Classify the visible action at the middle image using the surrounding images.

The rest of the prompt is shared.

> The shelf is at the top. Choose the single best description. Use reach when a hand moves toward or into the shelf, withdraw when a hand moves away from the shelf with or without an item, inside when a hand remains in the shelf area while interacting, product when examining a product held away from the shelf, shelf when looking at the shelf without reaching or touching it, other for visible behavior outside these actions, and unknown when the visual evidence is insufficient. Base the decision on what is visible. Do not infer a transaction or motive. Reply with exactly one lowercase word from reach, withdraw, inside, product, shelf, other, unknown.

## Controls and reporting

A simple directional baseline tracks image corners between adjacent frames with pyramidal Lucas–Kanade optical flow. For each adjacent pair detect up to 250 corners (Shi–Tomasi, quality 0.01, separation 6 pixels) in the rectangle x 20–95%, y 25–65% of each full frame. This rectangle was chosen from the training view. Use a 21 × 21 window, maximum pyramid level 3, 30 iterations, epsilon 0.01. Keep tracking successes with forward–back error at most 1.5 pixels and vertical motion of at least 2 pixels. The signed median vertical change across the four pairs determines direction (up is reach). Fewer than six usable tracks or an absolute median below 2 pixels gives unknown. This rule is evaluated **only on the known directional subset**. Report the same rule on reversed inputs. It is a privileged two-way baseline which need not decide if a reach exists.

For the still and the ordered sequence, show a matrix with all six classes and unknown. Report correct, wrong and unknown counts over all selected instants. Also report correct among answered with coverage, per-class recall, the paired changes in correctness, and the totals for the two inspection labels and the two directional labels separately. The macro-average gives each represented class equal weight. For direction, count pairs where the ordered *and* reversed answers are both correct. A time-invariant deterministic classifier cannot score a pair. A correct reversal alone is insufficient. State the number of qualifying participants, missing strata and distinct instants. Describe any participant exceptions. Avoid confidence claims from six validation participants.

This is an exploratory test. Keep the original participant test split (27–41) untouched for a separately planned follow-up. If ordered frames help, check whether two endpoints suffice and whether motion alone can do the same job. To test live use, a new study needs past-only context and unselected background time.
