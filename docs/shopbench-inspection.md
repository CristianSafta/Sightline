# ShopBench v1.2 · What counts as an inspection?

**Adaptive video matched 87 of 88 full action sequences, up from 49.** We rescored all 187 existing readings offline at no additional cost. Both columns use the exact same movies, responses and product aliases. The change measures agreement with a revised answer key. It tells us nothing about an improvement in the model itself.

Open **Experiments → Inspection scoring** to switch between the full workflows and their 24 shared visits. The [machine-readable results](shopbench-inspection.json) include the visits gained and lost, all remaining sequence discrepancies, and missed inspection windows.

## Results

| Workflow | Full sequence, v1.1 → v1.2 | Now pass | Now fail | Timed action F1 | All actions in time | Product outcomes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive | 49 → 87 of 88 | 39 | 1 | 72.3% → 78.1% | 18 → 18 of 88 | 88/88 |
| Every frame | 12 → 23 of 24 | 11 | 0 | 72.8% → 77.4% | 0 → 0 of 24 | 24/24 |
| Stills | 49 → 60 of 75 | 18 | 7 | 82.1% → 84.1% | 30 → 32 of 75 | 75/75 |

These groups overlap. On the **same 24 visits**, adaptive video went from 12 to 24 correct sequences, every frame from 12 to 23, and stills from 9 to 18. Full sequence checks action names, product identity and order. The timing score separately matches each event to its window. All actions in time requires both a perfect sequence and no timing errors. The gaze and product outcome scores are unchanged.

| Timed inspection matches | Turn only | Turn or bring close | Inspection claims, unchanged |
| --- | ---: | ---: | ---: |
| Adaptive | 24/26 | 65/70 | 69 |
| Every frame | 12/12 | 24/24 | 24 |
| Stills | 25/25 | 45/57 | 49 |

## What changed in the answers

The [Astra guide](../sightline/encounters/cloud_protocol.py) says “inspect = turns or brings an item close.” The former answer key labeled a dedicated in-hand turn. The [new rule](../tools/scene/shopbench/inspection.py) also requires an inspection for a visible draw toward the shopper. It uses the recorded motion independently of any prediction. A turn and approach during one continuous lift count once.

The prompt gives no exact distance. To make bring-close reproducible we use the package dimensions. During the draw, the drink must be gripped, visible by the existing 80-pixel criterion, at least one package diameter (61 mm) out from its starting depth and at least one radius (30.5 mm) closer to the shopper’s eye. The reference spans the first through last qualifying frames before the next movement, including any scripted turn interval. A turn alone still qualifies. There is no minimum dwell time. Straightening a seated item remains an adjustment. The [scorer](shopbench-scoring.md) still penalizes missing events, extra claims, duplicates and incorrect drinks.

The reference field `basis` distinguishes `close`, `turn` and `both`. All 504 lifts in the 576 videos qualify as bringing a drink close. Of those, 120 also include a separate turn. **This release cannot measure whether a model distinguishes a lift from bringing an item close.** The two always co-occur in these animations. Use the preserved turn labels for deliberate rotation. Neither observable motion proves intent. This is a retrospective definition change after reviewing errors. This study reserved the 432 test visits. The later [v1.2 local gaze comparison](shopbench-heldout.md) scored those visits.

## Remaining errors

- **Adaptive.** The 39 old discrepancies all clear. In `292810cb83ff` the berry can moves from about 33 cm to 26 cm from the eye during a direct transfer to the basket. At 2.917–3.333 s the revised answer requires inspection. Astra reported the lift and basket placement and omitted this brief approach. That omission explains the new failure. The [earlier audit](shopbench-path-audit.md) explored allowing extra claims. Requiring the motion on every qualifying visit also tests omissions.
- **Every frame.** In `8cee6e938930` Astra correctly timed two interrupted reaches but did not name the drink for either one.
- **Stills.** Of 15 remaining sequence misses, eight omit an inspection, four omit a touch and three reverse two events. In addition to event order, check the input frame schedule before interpreting timing differences.

## Matched transfer controls

The original 504 lifts all meet the revised inspection definition. The separate [transfer controls](../tools/scene/shopbench/controls.py) add six pairs of synthetic upper-to-lower shelf transfers. Each pair uses one adult rig, camera, package, duration, opening, grip timing and final shelf. The videos share the encoded frames through the start of the lift. Neither route includes a scripted turn. Both draw the item 144 mm out of the shelf. One route also carries it 106 mm sideways, away from the face.

The frozen `turn-or-bring-close-v1` rule must find one inspection on the direct path and none on the lateral path. An always-inspect answer therefore gets six of twelve binary decisions right and fails every pair. These controls test the rule. No new provider readings have been collected, and the previous study scores are unchanged. The same synthetic assets and camera logic limit any conclusion about real users.

To verify the separate controls, run `python -m tools.scene.shopbench.controls PATH` on their extracted folder. To recreate them, prepare the [renderer and adult rigs](../tools/scene/shopbench/README.md), then run `python -m tools.scene.shopbench.controls --build NEW_DIRECTORY`. Verification checks hashes, every decoded timestamp, common video prefixes, trajectories, visibility and event labels. The verification command works without the renderer.

Before a new comparison, record the control manifest digest, model version, input schedule and decision rule. Give readers only the anonymized videos in shuffled order. Keep the manifest and reference tracks separate until the answers are locked. Report both per-clip accuracy and pairs correct on both decisions. Report missing answers separately and count them as failures. Keep these results separate from v1.2 and from any consented field validation.

## Reproduction

[Download and extract ShopBench v1.2](shopbench-running.md#install-the-data) so the gallery lives in `output/ShopBench-v1.2/shopbench`. Open `index.html` to review the revised event windows. Pass that directory with `--root` to the runner and scorer for future v1.2 comparisons. Keep results in a new output directory for each manifest.

The [offline replay](../scripts/shopbench_inspection_results.py) uses 136 unchanged [Phase 2](shopbench-phase2.md) readings and the 51 replacements from the [motion study](shopbench-reach.md). It checks archive digests, movie hashes and the earlier scores before comparing definitions. It never requests a prediction.

```sh
python -m scripts.shopbench_inspection_results --check --root output/ShopBench-v1.2/shopbench
python -m tools.scene.shopbench.verify --root output/ShopBench-v1.2/shopbench --decode
```

To build a fresh copy from the verified v1.1 directory with an empty v1.2 destination, run `python -m scripts.shopbench_inspection_bundle`. It copies media unchanged, derives new answer files, verifies the release and builds the offline gallery, baseline comparisons and ZIP. Run `python -m scripts.shopbench_inspection_results` to regenerate the dashboard data.
