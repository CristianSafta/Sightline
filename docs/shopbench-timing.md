# What survives a five-picture budget?

**Key views kept the most grips. Five even pictures kept the most initial lifts and fully cleared drinks at the same budget.** On the 12 clips where a shopper reached short twice before gripping a drink, every five-picture method missed at least one attempt. Twelve even pictures covered both attempts in 10 clips.

We replayed all 144 [ShopBench development videos](shopbench.md), covering six synthetic shoppers and 24 scenarios. The browser verified all 17,682 presentation timestamps. No picker warned or fell back. The 432 held-out clips remain outside this experiment.

| Required evidence | Five even | Motion picks | Key views | Twelve even |
| --- | ---: | ---: | ---: | ---: |
| Exact opening frame | 144 / 144 | 0 / 144 | 144 / 144 | 144 / 144 |
| Established grip | 26 / 162 | 84 / 162 | 116 / 162 | 73 / 162 |
| Initial lift | 54 / 126 | 35 / 126 | 14 / 126 | 102 / 126 |
| Short attempt | 31 / 60 | 36 / 60 | 48 / 60 | 58 / 60 |
| Full clearance during a temporary removal | 48 / 72 | 26 / 72 | 25 / 72 | 58 / 72 |
| Every removal cleared in a visit ending with unchanged stock | 30 / 48 | 14 / 48 | 17 / 48 | 37 / 48 |
| Both attempts in the matched grip and return films | 0 / 12 | 0 / 12 | 0 / 12 | 10 / 12 |
| Both attempts in any two-attempt visit | 4 / 18 | 2 / 18 | 6 / 18 | 16 / 18 |

These are opportunities to see an action. No model answered a question here. Twelve even pictures use the app’s gaze schedule. Astra’s selected stills workflow separately chooses its own action pictures.

## Follow one drink

In clip `0c83643175da`, the shopper puts back the berry drink before taking the apple drink. Frame numbers start at zero. Key views selected frames **0, 28, 37, 132 and 195**. Frames 37 and 132 show established grips on different drinks. The berry drink clears the shelf in frames **48–79**. Five even pictures included frame 49 and missed both grips. A reviewer who needs to distinguish a pickup from a grip should check the intervening video.

## How to read the counts

Each grip, lift or short attempt counts once if any chosen picture falls inside its scripted window, including the start and excluding the end. A short attempt includes the approach and near pause. A picture inside it alone cannot prove that a hand withdrew empty. The matched two-attempt group shares its early movements in six pairs. The two misses with twelve even pictures are the two endings of one pair. The broader group adds six clips with two short reaches toward different drinks.

Each return closes the preceding lift of that same unit, including a second lift of a previously returned drink. Between departure and reseating, a picture qualifies when the back edge of the package is beyond the shelf front (`Y − 0.0305 > 0.037` metres) and at least 80 solid product pixels are visible. This can occur after the initial lift window. All 72 episodes had a qualifying frame. The 48-visit subset requires every tracked product to finish at its starting position and every temporary removal to have a qualifying picture.

The closest comparison to the [earlier 14-film study](visit-timing.md) uses six clips each of browsing, stopping short, gripping in place and lifting then replacing. Require the first and final frames plus the relevant attempt, grip or clearance. Browsing requires only the endpoints. Under this exact-frame rule, five even pictures covered 18 of 24 visits, motion picks 0, Key views 23 and twelve even pictures 24. Motion picks always started after frame zero, so this result alone says little about what opening direction remained visible. The earlier study accepted a range of opening frames.

## Reproduce the comparison

Install the project dependencies, the video bundle in `demo/shopbench` and a Playwright-compatible Chrome with H.264 playback. From the repository root, run the first command to replace the [per-clip frame selections](shopbench-frames.json), then the second to check the [saved totals](shopbench-timing.json). Omit `--check` to write fresh totals. To rescore without Chrome, run only the second command.

```sh
node scripts/shopbench_frames.mjs
python -m scripts.shopbench_frames --check
```

The [offline capture](../scripts/shopbench_frames.mjs) passes a generically named movie to [scanVisit](../ui/trackVideo.ts) in Chrome. Five even pictures, [motion picks](../ui/visitMoments.ts) and [Key views](../ui/visitSelection.ts) share the same decoded samples. Every zero-based index must agree with its presentation timestamp within two microseconds. The capture records the browser and library versions, source and manifest digests, verified frame counts and any fallback. Decoding or resampling differences across browser builds may affect the picks.

The [scoring pass](../scripts/shopbench_frames.py) reads the reference files separately, checks their hashes and verifies both fixed schedules. The [inspector intervals](shopbench-windows.json) contain inclusive first and last frame numbers. A gap in visibility separates two ranges even within one action. The six shoppers share animation rules, product families and camera setups. Treat the counts as diagnostics for this synthetic development split.
