# Finding a temporary pickup with five pictures

A product can leave the shelf and end up exactly where it started. Which five frames should a reviewer see? This experiment runs Sightline’s [product tracker](../ui/productTrack.ts) locally on all **144 ShopBench development visits** from six shoppers. The 432 held-out visits remain outside this experiment.

**Tracking helped find five more visits to review.** Among 48 visits where all front units returned to their original slots after at least one pickup, tracking supplied a clear view in 42. Even spacing supplied one in 37. All five additional visits had a useful frame in the middle of a tracking gap. The tracker itself failed to follow any cleared product within the specified spatial tolerance.

| Evidence supplied by five views | By tracking | Even spacing |
| --- | ---: | ---: |
| At least one excursion shown, 48 restored visits | 42 | 37 |
| Every excursion shown, 48 restored visits | 33 | 30 |
| Individual excursions shown, 72 returns across all visits | 52 | 48 |

Both methods found evidence in 37 restored visits. Tracking alone found five and both missed six. In 27 of the 42 successes, the midpoint of the longest interior gap showed the very unit whose print the tracker had lost. In the other 15, a different product's excursion was visible. All 48 visits share just six shoppers and repeat the same movement scripts.

For example, open development clip `eb1d9ae0c3eb` using the [ShopBench viewer guide](shopbench.md). The five evenly spaced views use frames 0, 20, 40, 59 and 79, counting from zero. The selected views use 0, 22, **45**, 62 and 79. At 3.75 s the orange drink is clear of the shelf. The tracker has lost its print at that moment.

## What the tracker received

The experiment supplies **the opening center of every front unit** as a substitute for an operator marking a package. It tracks 282 units across 17,682 frames. Each tracker uses the same 10 × 12 pixel rectangle centered on the supplied point. No detector located the products. The tracking process receives RGB frames and opening coordinates alone. No model sees a future position, product name, event, shopper or scenario.

The Python reader decodes the original MP4s with PyAV and scales them to 320 × 180 at 12 fps. Node runs the app's TypeScript `ProductTracker` and `selectProductFrames` on each unit. This uses the app's analysis resolution and sampling clock. Browser decoding and resampling can produce different pixels. The tracker can reject a flat or ambiguous opening print and can leave gaps later.

For a single budget of five pictures per visit, choose the track with the greatest observed displacement in analysis pixels. Earlier opening order breaks ties, including a complete tracking failure. Keep the app selector's five indices for that track. The comparison uses the endpoints and the nearest frames at one quarter, half and three quarters of the clip. Both selectors supply five views. Tracking requires looking through the entire movie first.

## What counts as evidence

Each return is paired with the preceding departure of that same unit. An image qualifies between departure and reseating when the back of the unit clears the rail (`Y − 0.0305 > 0.037` metres) and the rendered unit has at least 80 visible pixels. Merely rotating in place or beginning a lift cannot earn credit. Two excursions of the same unit need separate evidence. A frame can show the right product even if the tracker followed a different print. This measures the opportunity for a reader to see the excursion. No reader was asked to recognize it.

## Could the tracker confirm the pickup?

The overall numbers hide the critical failure. After excluding supplied opening points, 34,495 unit observations met the visibility threshold. The tracker returned 26,757 positions. Of those, 26,694 landed within 12 original pixels of the projected center of the **same** front unit. But across 3,583 visible observations where the product cleared the rail, there were only 60 reported positions and **zero** within 12 pixels. This includes held and transferred products as well as temporary pickups. The tracker localizes printed detail, while our distance measures error from the original unit's projected center. Turning a package, covering its print with fingers or exposing a similar unit behind it can break that correspondence.

A separate local decision rule uses the full track. Call a return if the winning track moves at least 16 analysis pixels and finishes within four pixels of the start, with both endpoints observed. Cite the largest observed displacement. Call the visit stationary only when every tracker reports a position within four pixels of its origin throughout. Otherwise withhold.

| Ground truth | Called return | Called stationary | Withheld |
| --- | ---: | ---: | ---: |
| At least one lift and original stock restored | 0 | 0 | 48 |
| No lift, including grip and rotation controls | 0 | 22 | 20 |

The rule answered 22 of 90 visits. It raised no false alarm on 42 controls and missed every positive. The other 54 visits ended with changed inventory and contribute to frame and event evaluation only. We fixed these distances for this development experiment. A single pixel threshold cannot guarantee physical clearance across camera angles. The [earlier path study](path-results.md) used calibrated crops, a different matcher and a much narrower range of motion. Use the gap as a cue to review the video before claiming movement.

## Reproduce locally

Use the project Python environment, Node 24 and the full ShopBench folder under `demo/shopbench`. The first command tracks all development clips and compares the result with the [published report](shopbench-track.json). The second reuses the local tracks. No network, model weights or provider calls are needed.

```sh
python -m scripts.shopbench_track
python -m scripts.shopbench_track --cached
python -m pytest -q tests/test_shopbench_track.py
```

The [Python scorer](../scripts/shopbench_track.py) checks source hashes, frame times and cache identity. The [Node worker](../scripts/shopbench_track.mjs) reads the tracker directly from the app. Scratch records stay in `.local/shopbench/track`. Use `--jobs 1` for lower concurrent CPU usage. Decoding and scaling can vary between environments. Investigate any discrepancy before using `--write` to replace the published report.
