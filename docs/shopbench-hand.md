# Does the predicted look line up with the hand?

**The opening and the reach often differ. The sampled action frames rarely show that disagreement.** In 60 development visits the shopper first looks at one drink and later reaches toward the other. At the app's 12 sample times, there are just two frames with a valid target on one drink while a reach toward another is starting. Both are the first frame of the movement. During all 475 sampled grips with valid product targets, the eyes and hand indicate the same drink.

This analysis uses [ShopBench](shopbench.md) development footage and the recorded local predictions. Fresh runs of both models on all 144 development visits reproduced the aggregate report byte for byte. Each gaze model receives an image and a head box. The evaluator supplies the hand destination from the 3D script after inference. Neither model reports a reach or an outcome.

## The opening frame

Of 144 visits, 126 have two tracked products and a subsequent reach or short attempt. The 66 matches contain 52 distinct opening frames. The 60 switches contain 50. The two endings of each matched pair reuse the same opening. The following table weights visits equally. The remaining 12 visits have no reach and six have only one tracked product.

| First target and eventual reach | Model | Hits | Incorrect away | Unclear | Wrong product | Other mapped miss |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Same product | Gaze-LLE | 0/66 | 42 | 6 | 0 | 18 |
| Same product | PaGE | 35/66 | 0 | 6 | 2 | 23 |
| Different products | Gaze-LLE | 0/60 | 42 | 5 | 0 | 13 |
| Different products | PaGE | 37/60 | 0 | 5 | 3 | 15 |

A **hit** is within 55.07 pixels of the scripted aim, using the [standard 5% image-diagonal rule](shopbench-scoring.md). Among the misses, **wrong product** requires a point within that radius of the other product's center and strictly closer to that center than to the target product's center. The other mapped misses can be far from both drinks. Unclear means the model supplied no definite point or direction. All 144 visits have both recorded readings. A missing reading in a new run has its own count.

### Which drink was nearer the predicted point?

For the 60 visits where the first reach goes elsewhere, compare distances to **both opening product centers** on mapped predictions only. This comparison has no distance cutoff.

| Model | Mapped | Nearer opening target | Nearer future destination | Mean distance to target center | Mean distance to destination center |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gaze-LLE | 13/60 | 12/13 | 1/13 | 142.41 px | 230.76 px |
| PaGE | 55/60 | 52/55 | 3/55 | 45.19 px | 137.36 px |

The difference between the two tests matters for Gaze-LLE. Twelve points were relatively closer to the right drink, yet none of the 60 opening readings was within tolerance of the scripted aim. Reporting only the nearer drink would also leave 47 visits out of the denominator.

A simple control predicts the center of the **future hand destination** using the answer key. It scores 66/66 on matching openings and 0/60 on switches. This deliberately privileged control shows what an overall score of 66/126 could conceal.

## The hand in motion

Of 1,728 scheduled moments, this product-only comparison excludes 164 masked frames and 20 intentional looks away from the image. The five rows partition the remaining 1,544. The denominators count moments, so a longer grip can contribute several observations. Every hit is also a mapped point.

| Phase | Gaze-LLE hits | Mapped | PaGE hits | Mapped | Hand destination control |
| --- | ---: | ---: | ---: | ---: | ---: |
| Opening | 0/144 | 35 | 83/144 | 131 | 72/132 with a subsequent reach |
| Approaching a grip | 87/195 | 121 | 134/195 | 179 | 193/195 |
| Approaching a short stop | 24/72 | 31 | 52/72 | 66 | 72/72 |
| Established grip | 245/475 | 247 | 395/475 | 430 | 475/475 |
| Other moments | 89/658 | 230 | 396/658 | 604 | No assigned destination |

During a grip, Gaze-LLE placed 245 of its 247 points within tolerance. The full denominator includes 184 incorrect offscreen answers and 44 unclear moments. PaGE supplied 430 points, two incorrect offscreen answers and 43 unclear moments.

An incoming movement runs from the [motion script's](../tools/scene/shopbench/director.py) start through the frame before finger closure or the nearest pause on a short attempt. The public action window for a short attempt starts later and includes the pause. A grip comes directly from the frame's `tracks.grip`, including any time spent holding or moving a product. Other moments include withdrawals, waits and browsing. The control uses the current hand destination during motion and the first eventual destination at the opening.

### How many conflicts actually exist?

At the full 12 Hz camera rate, the scripted aim and hand destination differ in **50 of 3,016 valid incoming frames** across 24 visits. Nine of the 50 are on short approaches. Only 27 frames occur after the onset frame. All 50 are within 250 ms of onset. In 5,575 valid grip frames there are zero conflicts. These full-rate counts come from the animation and require no model inference.

We also ran both gaze models on all 17,682 frames. The [every-frame predictions](shopbench-dense.json) let us score the 50 conflicting frames directly. PaGE hit 25/50 and Gaze-LLE hit 0/50. After onset the scores were 13/27 and 0/27. During established grips they were 4,560/5,575 and 2,836/5,575. The [full comparison](shopbench-phase1.md) also reports accuracy before the first reach.

The 12-point schedule captures **2 of 267** valid incoming moments with different targets. In the [ShopBench viewer](shopbench.md), inspect `2d92ca3065d5` at 1.50 s and `7129ccc95d49` at 1.00 s. In both, wrist displacement from the scripted starting position is zero. Neither reading hits the aim in either frame. Once the arm has progressed beyond onset, this schedule supplies **no** simultaneous disagreements.

Both models score more hits during grips. The hand, head, gaze, package position and visibility can all change together. See the [controlled renders](shopbench-phase1.md) for what happens when the grip changes and the gaze stays fixed. Only six development shoppers contributed to these counts. Treat repeated moments and shared openings as related observations.

## Reproduce the counts

Use the project Python environment and the installed ShopBench data. The [script](../scripts/shopbench_hand.py) reads only development references. It validates the manifest identity on the saved predictions, checks each reference hash and reconstructs the motion clock. Compare with [the published aggregates](shopbench-hand.json).

```sh
python -m scripts.shopbench_hand --output output/shopbench/hand.json
```

To use local 12-sample predictions already prepared by the [runner](shopbench-running.md), point `--runs-root` to the parent of `gazelle/` and `page/`. Neither command performs inference or sends data.

```sh
python -m scripts.shopbench_hand --runs-root output/shopbench/phase1 --output output/shopbench/hand-rerun.json
```

In the JSON, `phases.conflict` is a subset of the incoming or grip rows. `distinct_frames` collapses the known common prefixes. `compared` counts mapped points with two product centers. A tie contributes to neither nearer-product count.
