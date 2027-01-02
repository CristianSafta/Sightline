# ShopBench v1

The [first held-out local comparison](shopbench-heldout.md) is complete on v1.2. The 432 visits are now an evaluated test set for gaze. No Astra actions have been scored on them.

Use [ShopBench v1.2](shopbench-inspection.md) for new work. It retains the [v1.1 stopped reaches](shopbench-reach.md) and scores a turn or bringing a product close as inspection. This page documents the original release so that earlier measurements remain reproducible.

ShopBench tests a single camera watching a shopper at a drinks display. It contains **576 silent 3D videos**, 70,538 labeled frames and 2,688 action windows. The 24 adult characters each perform all 24 scenarios. The videos span 4.17 to 16.92 seconds and total nearly 98 minutes at 960 × 540, 12 fps.

## Start with one decision

Open **Experiments → ShopBench** in the local dashboard, or open `demo/shopbench/index.html` directly in a browser with H.264 support. Keep the folder together when extracting the data bundle. The smaller app distribution includes the recorded study and rebuild tools. Install the video folder separately under `demo/shopbench` to enable the gallery there.

The viewer opens on `656289902c64`. The shopper turns a berry bottle, replaces it and reaches for an orange can. Pause at a numbered sample or jump to an action. Choose **Switch ending** to compare the same frame in `202e920871d9`. Both films start with 133 identical encoded frames. Only the first ends with the can in hand. For a harder test, compare `363ee29e2060` with `e4411acf2ea2`. Both shelves look the same at the end. Only one drink left its slot.

Use **Open MP4** for a clean model input. The script target, events, ground truth and recorded predictions are drawn by the viewer, outside the video. The aqua crosshair is the projected aim. The two model colors appear at the app’s sampled moments when a model supplies a point. Distances are in source pixels.

[Local experiments and opening gaze](shopbench-phase1.md) · [Astra video and stills](shopbench-phase2.md) · [Run a model](shopbench-running.md) · [Compare results](shopbench-scoring.md) · [Rebuild the 3D scenes](../tools/scene/shopbench/README.md)

## A comparison with held-out shoppers

| Split | Shoppers | Visits | Matched pairs | Use |
| --- | --- | ---: | ---: | --- |
| Development | S01–S06 | 144 | 24 | Choose models, prompts, thresholds and sampling schedules |
| Test | S07–S24 | 432 | 72 | Run the frozen comparison once |
| Total | 24 | 576 | 96 | Check the design and file integrity |

There are 6 development and 18 test examples of **each** scenario. Methods should see only the generic silent movie and its clock. The manifest, filenames, pairing, durations as shortcuts, tags, and answers can reveal the script. Keep those out of prompts and learned features. In particular, reserve the test labels for scoring. The split holds out people. Camera families, stock, scene geometry, movement rules and scenario families repeat across splits. Shoppers are the units for uncertainty estimates.

### Recorded local runs

The gallery includes the two local models on development clips only. We also ran a fixed center prediction through the same importer. The app normalized each input, then all three methods saw the same 12 requested moments on each of the 144 videos. Of 1,728 moments, 164 were excluded by the reference mask. The remaining 1,564 included 1,544 targets and 20 offscreen looks.

| Method | Hits / eligible | Hit rate | Unclear | In-frame target reported away | Mean error on mapped targets |
| --- | ---: | ---: | ---: | ---: | ---: |
| PaGE | 1,076 / 1,564 | 68.8% | 131 | 4 | 43.4 px |
| Gaze-LLE | 465 / 1,564 | 29.7% | 131 | 749 | 58.7 px |
| Image center | 94 / 1,564 | 6.0% | 0 | 0 | 103.0 px |

A hit requires a prediction within 5% of the picture diagonal (55.07 px), or an explicit offscreen response on an away frame. PaGE scored 39.1 percentage points above Gaze-LLE. The paired shopper bootstrap gave a 95% interval of +35.7 to +42.5 points. With only six development shoppers and many shared visual cues, treat this as a description of this experiment. The biggest difference was the number of on-screen targets Gaze-LLE classified as away. Gaze-LLE recognized all 20 away samples and PaGE recognized 16. Both ran locally on the Intel GPU with OpenVINO FP16. Neither supplied action predictions.

The [dashboard summary](shopbench-dev.json) comes from `demo/shopbench/comparison.json`. Recompute the full report from the saved readings without model weights or API calls.

```sh
python -m scripts.shopbench_score gazelle=demo/shopbench/baselines/gazelle.json page=demo/shopbench/baselines/page.json center=demo/shopbench/baselines/center.json --split dev --output output/shopbench/replay.json
```

## What the movies test

| Group | Scenarios | Videos |
| --- | --- | ---: |
| No reach | Browse, look away and resume | 48 |
| Single contact decision | Stop short, grip without lifting, straighten in place | 72 |
| One pickup | Quick return, ordinary return, take, turn and return, turn and keep, change shelf, place in basket | 168 |
| Two hand movements | Two misses, retry, switch after a miss, touch then take the other, return then grip, return then take, return then basket, revisit the same unit, two returns | 216 |
| Three hand movements | Miss then grip then take, two misses then return, two misses then grip | 72 |

- **Counterfactual pairs.** Each shopper has four matched decisions. Grip or lift, turn and return or keep, return one then grip or take the other, and two misses followed by a grip or a temporary lift. The same-duration members have an identical encoded prefix. Correct final stock alone cannot identify the last decision.
- **Looking and reaching.** In 276 visits the first look and first hand destination match, in 252 they differ and in 48 there is no hand action. Exactly 264 first movements go to each shelf. Some changes of gaze happen after the arm begins moving.
- **False positives.** In 168 visits nothing lifts. Drinks may stay seated even as fingers close or the label turns. Half the videos have multiple hand actions. A repeated attempt on the same product is a separate event.
- **Appearance.** Six fixed-camera setups vary in yaw and elevation. Daylight, cool, warm and dim lighting each cover 144 clips. There are 114 visits with smaller head turns, 110 with duplicate stock behind a product and 80 with a foreground upright. The upright need not block the target at every frame. Half the views are mirrored, with corrected package artwork. The underlying reach uses the same anatomical side.
- **Motion.** The wrist follows curved approaches and withdrawals with different speeds. The arm bends to reach the wrist, fingers wrap around the drink, and a lifted drink follows the grip. The free arm, torso, shoulders, head and eyes move separately. Both eyes converge on a moving point. Eye shifts lead the slower head movement. Blinks and brief transitions are masked.

## Reading the answer files

Each row of `manifest.json` gives the opaque ID, split, shopper, scenario, overlapping tags, video and answer paths, SHA-256 hashes, frame count, rounded duration, pair ID and number of shared frames. Each video has one `truth/<id>.json`. All times are milliseconds from the start of that movie. Frame zero starts at 0. Use `round(frame * 1000 / 12)` for the frame clock. The end of the movie is one frame after the final sample.

| Key | Meaning |
| --- | --- |
| `products` | Tracked front units with IDs, aliases, packaging, color, initial shelf, final location and opening center. Green is apple, red is berry and orange is orange. Only the shelf-change scene has one tracked unit. |
| `first_look`, `first_reach` | Opening product target and first hand destination, including a short attempt. A missing reach is null. |
| `gaze` | One record per frame with `ms`, state, product and normalized image coordinates from the top left. Across the set there are 64,048 target, 580 away and 5,910 ignored frames. |
| `events` | Ordered kind and product with a supporting window. The start is included and the end excluded. Different kinds can overlap. |
| `tracks` | Per-frame wrist, elbow, right eye, intended aim, gripped product or null, and each unit's origin, projected center, yaw and count of visible solid pixels. |
| `camera` | Camera position, angles, mirroring and world-to-clip matrix. XYZ is in metres with Z up. Divide by homogeneous W, then map X to the image width and invert Y for the height. Product yaw is in degrees. |

Targets track a point near the package band. A blink, a gaze transition, a target outside the picture or fewer than 80 solid product pixels in its local projected region excludes the gaze frame. The pixel test shares the renderer’s depth buffer. It does not guarantee that the precise point or pupils are visible. An intentional look beyond the frame is scored as away. Background facings are distractors.

### Timed action labels

| Kind | Count | Evidence window |
| --- | ---: | --- |
| Reach | 648 | Approach through the established grip frame |
| Attempt | 240 | Approach that stops short, including the near pause |
| Touch | 648 | Established grip before withdrawal, turning or lifting |
| Lift | 504 | First departure from the original slot through initial withdrawal |
| Inspect | 120 | Turning the package while holding it up |
| Return | 288 | Back in the original slot through hand withdrawal |
| Held | 144 | Last frame, still in hand |
| Basket | 48 | Set down in the basket through withdrawal |
| Adjust | 24 | Rotation with the base seated |
| Misplaced | 24 | Set down on the other shelf through withdrawal |

Timing matters even before inference. Across all 576 clips, the 12 evenly spaced gaze samples include a frame inside 400 of 504 lift windows and 335 of 648 touch windows. This is a check of one clock. The action pipeline can request other pictures, and a missed window does not rule out indirect evidence in later frames.

## Quality checks and limits

Run `python -m tools.scene.shopbench.verify --decode` to check video and answer hashes, decode every presentation timestamp, reproject targets and package centers, compare event times to the 3D tracks, and compare the encoded prefix of every pair. The reference results are saved in `verified.json`. The [mesh audit](../tools/scene/shopbench/audit_rig.py) additionally checks the posed rigs before rendering and saves ranges in `geometry.json`.

The closest sampled hand vertex on a deliberately short attempt cleared the conservative package envelope by at least 33.34 mm. Closed grips overlap that envelope by at most 1.72 mm. The fastest sampled wrist motion was 1.34 m/s. Touch means the scripted grip is established. These kinematic checks cannot resolve first skin contact, forces or every possible mesh intersection. The scenarios cover one shopper, one shelf layout and a small product family. They exclude crowds, handoffs and checkout. A scripted aim cannot establish human attention, and holding a drink at the cut says nothing about a later purchase. Use real footage as a separate transfer check.
