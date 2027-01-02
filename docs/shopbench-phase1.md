# ShopBench phase 1 · Local shopper experiments

The [v1.1 follow-up](shopbench-reach.md) reruns all five local variants, the frame selectors and the product tracker on the 42 development visits with revised hand motion. The results below use the original movies.

**Use PaGE as the local gaze baseline. Keep opening attention separate from grip accuracy.** On the 120 distinct first frames, PaGE hit 69 targets and Gaze-LLE hit none. Moving only the reaching arm to the correct drink raised Gaze-LLE from 0 to 88 hits in 104 paired scenes. Gripping the other drink drew all 104 raw peaks to that drink.

Open **Experiments → ShopBench** for the model comparison, an interactive grip example and the frame inspector. With the video bundle installed, select any development visit under **Frame selection** or **Product tracking**. Choose a method, inspect a selected picture or move the slider between pictures. The markers use the same frame indices as the scoring code.

All runs in this report use the same **144 development videos** from [ShopBench v1](shopbench.md). Six synthetic shoppers each perform 24 scenarios. There are 17,682 frames at 12 fps. No paid workflows ran. This study reserved the 432 test visits. The later [v1.2 local gaze comparison](shopbench-heldout.md) scored those visits. Repeated frames, paired endings and several observations from one shopper are related. The results describe these scenes and cannot establish real-store performance.

## Four decisions

| Question | Result | What to do |
| --- | --- | --- |
| Which drink did the shopper first look at? | PaGE hit 69/120 openings. Gaze-LLE reported 29 points and missed with all 29. | Prefer PaGE for a candidate point. Keep a separate breakdown by shelf height. |
| Did the first reach follow that look? | In 60 of 126 two-drink visits it went elsewhere. PaGE hit 37 of these 60 openings. Both models performed better during grips, when the scripted gaze always followed the held product. | Measure the opening and the hand destination independently. [Gaze and reach](shopbench-hand.md) |
| Which pictures carry evidence? | At a five-picture budget, Key views showed 116/162 grips. Even spacing showed 48/72 fully clear temporary removals, compared with 25/72 for Key views. | Choose Key views for grips. Keep more temporal coverage for lifts and repeat attempts. [Frame selection](shopbench-timing.md) |
| Can the product track confirm a return? | Sampling around gaps showed an excursion in 42/48 visits with the shelf restored, versus 37/48 with even spacing. The rule withheld on all 48 positives. | Use gaps to find pictures for review. A gap alone cannot confirm removal. [Product tracking](shopbench-track.md) |

The gaze models produce no product actions. The hand analysis reads scripted destinations after inference. Product tracking starts from supplied centers. The frame-selection counts describe opportunities to see an action. No local model has been credited with correctly answering the entire look, reach and outcome question.

## Why Gaze-LLE got 0/120

We decoded frame zero of every source movie and grouped identical RGB pixels. The 24 paired endings contribute 24 repeated starts. Each repeat has the same scripted target and local first reading. Every one of the 120 distinct frames has an in-frame target. The [scorer](shopbench-scoring.md) uses the projected 3D aim and a radius of 5% of the original image diagonal, or 55.07 pixels at 960 × 540.

| First-frame result | Gaze-LLE | PaGE |
| --- | ---: | ---: |
| Hit | 0 | 69 |
| Called offscreen | 80 | 0 |
| Clear point outside tolerance | 29 | 40 |
| Multiple possible heads | 11 | 11 |
| Total | 120 | 120 |

The [app](../sightline/encounters/local.py) withholds an ambiguous head before gaze inference. The 109 remaining inputs used the same detected box for both models. For Gaze-LLE, we recorded the strongest cell in the 64 × 64 heatmap and the in-frame score before the app applied its rules.

**The zero persists beyond the first frame.** In the 132 visits with a subsequent reach or short attempt, we checked every valid frame before the first arm movement while gaze was still on the opening drink. Gaze-LLE hit **0 of 2,079**. It called 1,447 offscreen, withheld on 144 and mapped the remaining 488 outside tolerance. PaGE hit 1,183 and had at least one hit in 89 of 132 visits. These counts include the opening and repeated frames. The 2,079 observations share 1,706 distinct frames after collapsing common prefixes.

- **Direction errors.** All 29 plotted points were at least 99.6 pixels below the target. The median vertical miss was 117.8 pixels. Median straight-line error was 136.9 pixels. The nearest miss was 106.8 pixels away.
- **Offscreen decisions.** The median in-frame score across 109 inputs was 0.154. Of the 80 offscreen decisions, 26 hid a point inside the hit radius. The best in-frame score among those 26 was 0.325, below 0.5. Their best combined score, peak strength times in-frame score, was 0.086, below 0.14. Changing just the offscreen cutoff would recover zero hits. Forcing every raw peak would recover only 26/109 and discard the model's ability to withhold.
- **Head detection.** Each accepted box contained the projected eye. All 11 ambiguous openings had two boxes around one shopper. Nine were from S01. For example, the extra box in `0707e0cecb7d` covers the hair bun. Passing only the highest-ranked box to the two models in those 11 cases yielded eight hits for PaGE and none for Gaze-LLE. Supplying a projected head box from the 3D mesh on all 120 openings gave Gaze-LLE 0/120. Neither diagnostic replaces the original score.
- **Coordinates and precision.** We reprojected the scripted 3D aims, checked source and normalized movie hashes, and reproduced both models’ first-frame decisions and reported points. Gaze-LLE on PyTorch FP32 and OpenVINO FP16 agreed on 109/109 decisions and 108/109 peak cells. Both passed the project's [reference fixture](../scripts/setup_gaze.py). Using uncompressed renders at rest also yielded zero Gaze-LLE hits in 109 scenes.

The failures vary by target height. The 114 two-drink openings split evenly between upper and lower targets. The two-drink table counts all openings, including withheld frames. The six single-product scenes account for the remaining four PaGE hits.

| Opening target | PaGE hits | Gaze-LLE offscreen | Gaze-LLE plotted | Multiple heads | Gaze-LLE raw peak within radius |
| --- | ---: | ---: | ---: | ---: | ---: |
| Upper, 57 | 50 | 53 | 2 | 2 | 24 |
| Lower, 57 | 15 | 23 | 26 | 8 | 1 |

## Change one cue at a time

The [control renderer](../tools/scene/shopbench/opening_controls.py) generated additional stills from development scenes, separate from the 144 scored videos. Of 109 openings with a single detected head, 104 have two front drinks. We used the original head box in every condition and held camera, lighting, stock, shopper and torso fixed. The controls use uncompressed RGB. The first row below is the uncompressed reference for the same 104 scenes.

| Condition | Gaze-LLE hits | Gaze-LLE offscreen | PaGE hits |
| --- | ---: | ---: | ---: |
| Arm at rest, original aim | 0 | 80 | 71 |
| Grip the looked-at drink | 88 | 16 | 104 |
| Grip the other drink | 0 | 36 | 47 |
| Arm at rest, redirect only the eyes | 0 | 79 | 6 |
| Arm at rest, turn head and eyes | 0 | 74 | 66 |

In the first three rows the head and both eye transforms are identical across the three poses. In the two grip poses, all 104 Gaze-LLE peaks landed within 55.07 pixels of the scripted aim when holding the target, and all 104 landed within that distance of the **other drink's projected center** when holding that drink. Gaze-LLE reported 68 of the latter points. PaGE reported 56 points near the other drink, 47 at the intended target and one outside both regions.

The arm changes the visible scene, including occlusion and shadows. In 96 triplets every pixel inside the projected head rectangle was identical. On those 96, Gaze-LLE scored 0 at rest, 82 with a matching grip and 0 with the opposite grip. These comparisons isolate the visual effect of changing the arm pose in this rendering setup. They do not establish how the network represents hands.

The last two rows move the target to the opposite shelf. Rotating just the eyes changed a median of 59 pixels in the head rectangle. Gaze-LLE kept the same strongest cell in 93/104 comparisons. With head motion as well, it kept the cell in only 6/104 but still hit no new targets. PaGE hit both directions in 4/104 eye-only pairs and 37/104 head-and-eye pairs. For this paired test, each plotted point must be inside tolerance and strictly nearer its own aim.

### Example from one identical-head triplet

The dashboard uses `006b5fb34a5f`, the first eligible clip ID in sorted order with an unchanged head region. The target is the upper green apple bottle. Gaze-LLE's in-frame score goes from 0.027 at rest to 0.825 with the hand on the apple bottle and 0.902 with the hand on the orange can. The last prediction misses by 112 pixels.

| At rest | Grip apple | Grip orange |
| --- | --- | --- |
| ![Resting arm](../demo/encounters/shopbench-rest.webp) | ![Hand on the target bottle](../demo/encounters/shopbench-same.webp) | ![Hand on the other drink](../demo/encounters/shopbench-other.webp) |

## Whole visits

At the app’s 12 sample times per video, 164 of 1,728 moments were masked for blinks or transitions. The remaining 1,564 include 20 intentional offscreen looks. The two models each answered 1,433 times. A missed point, a false offscreen call or an unclear answer counts against the hit rate. The [recorded comparison](shopbench-dev.json) and fresh runs match on all 432 standard readings, including the center baseline.

| Method | Hits | Hit rate | In-frame targets called offscreen |
| --- | ---: | ---: | ---: |
| PaGE | 1,076 / 1,564 | 68.8% | 4 |
| Gaze-LLE | 465 / 1,564 | 29.7% | 749 |
| Image center | 94 / 1,564 | 6.0% | 0 |

### What changes at 12 frames per second?

Both every-frame runs finished all 144 videos. The [full-frame results](shopbench-dense.json) exclude 1,484 masked moments, leaving 16,198 scored frames, including 133 intentional offscreen looks. The two schedules gave identical readings at all 1,728 shared times for each model. Giving longer visits and longer actions more weight changes the overall rate.

| Method | Hits | Hit rate | In-frame targets called offscreen |
| --- | ---: | ---: | ---: |
| PaGE | 11,284 / 16,198 | 69.7% | 40 |
| Gaze-LLE | 5,070 / 16,198 | 31.3% | 7,476 |

The fast sampling schedule caught all 50 frames in 24 visits where the eye target differed from the intended hand destination. PaGE hit 25 and Gaze-LLE hit none. Restricting to 27 frames after motion onset gives 13 PaGE hits and none for Gaze-LLE. Even at this speed there were no simultaneous gaze–grip disagreements in the videos. Of the 5,575 valid grip frames, PaGE hit 4,560 and Gaze-LLE hit 2,836. This is why the controlled stills above matter.

## Reproduce locally

With the project environment active and the dataset and local weights installed, run the [local runner](shopbench-running.md) on development only. The results go under `output/shopbench/phase1`. Use fresh directories for a fresh inference run. A matching existing directory reuses verified predictions.

```powershell
foreach ($model in 'gazelle','page','center','gazelle-dense','page-dense') {
    python -m scripts.shopbench_run $model --split dev --output "output/shopbench/phase1/$model"
}
python -m scripts.shopbench_hand --runs-root output/shopbench/phase1 --output output/shopbench/phase1/hand.json
python -m scripts.shopbench_dense
python -m scripts.shopbench_dense --check
```

The [comparison script](../scripts/shopbench_dense.py) checks input hashes, devices, versions, one completed prediction per video and agreement between the phase and whole-clip scorers. It writes the five-method report to `output/shopbench/phase1/comparison.json` and the full-rate movement analysis to `output/shopbench/phase1/hand-dense.json`. The second command rechecks the published dashboard totals without writing.

The published [opening summary](shopbench-openings.json) can be regenerated from the [peak records](shopbench-opening-readings.json) without weights, videos or GPU access using `python -m scripts.shopbench_openings check`. This also checks the app's decision rules. For a fresh probe use the [renderer setup](../tools/scene/shopbench/README.md) through the asset export, the original v1 bundle, the installed Intel graphs for both models and the CPU Gaze-LLE weights.

```sh
python -m tools.scene.shopbench.opening_controls
python -m scripts.shopbench_openings prepare
python -m scripts.shopbench_openings detect
python -m scripts.shopbench_openings gpu
python -m scripts.shopbench_openings cpu
python -m scripts.shopbench_openings page
python -m scripts.shopbench_openings score --runs-root output/shopbench/phase1
python -m scripts.shopbench_openings check
```

The [probe script](../scripts/shopbench_openings.py) compares every standard reading and normalized hash with the original run when given `--runs-root`. A mismatch prevents replacing the published audit. The separate [timing](shopbench-timing.md) and [tracking](shopbench-track.md) reports include their own replay commands. All model inputs were clean frames. No display markers or answer labels were drawn into the videos.
