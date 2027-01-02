# ShopBench v1.1 · Interrupted reaches

The [current v1.2 results](shopbench-inspection.md) count a turn or bringing the drink close. This earlier analysis uses the turn-only definition.

**On the disputed visit Astra now reports a stopped reach.** The original hand curled in front of the bottle and appeared to touch it from the camera’s viewpoint. Once the wrist straightened and the fingers stayed extended, adaptive video found all 36 stopped reaches in its 22 affected visits. The local gaze models became less accurate.

Open **Experiments → ShopBench · Phase 2 → Revised reaches** to watch the example at the original claim and the revised closest approach. The local comparison at `output/shopbench/reach/index.html` has all 42 affected development visits, synchronized playback, a speed selector and a reveal button. The full dataset at `output/ShopBench-v1.1.zip` has a separate offline gallery and one answer file per movie.

## What changed

The [original analysis](shopbench-path-audit.md) found an implausible hand shape behind a physically false contact. Visit `d6c901f84def` illustrates the problem. The old generator shifted a partially formed grip away from the drink and paused it there. In the [revised motion](../tools/scene/shopbench/reach.py), the open fingers lead the approach, the wrist angle depends on the shelf, and the arm slows and reverses continuously. The hand relaxes on the way back. Different visits vary in speed, approach angle, finger spread and endpoint. The subsequent real grasp stays intact.

I checked alignment against sampled frames from six [MERL Shopping](https://www.merl.com/research/highlights/merl-shopping-dataset) training reaches already available in the project. Those overhead examples help with arm posture. Their labels cannot verify contact or tell us whether a reach was deliberately interrupted. The animation also draws on [synchronized frames of reach and grasp](https://publications.idiap.ch/downloads/papers/2011/Castellini_IEEETAMD_2011.pdf#page=3) and [Chen and Saunders’ stop-signal experiment](https://www.psychology.hku.hk/saunlab/pubWork/chen_2018.pdf). The revision uses synthetic joint curves. No human footage went into the new dataset or Astra requests.

**Data checks.** We regenerated 168 of 576 videos and copied the other 408 intact. The seven templates cover one miss, two misses, retrying the same drink, changing drinks, a miss followed by a grip and take, and two misses followed by either a grip or a lift and return. All 70,538 frames decoded and all 96 pairs retained identical encoded prefixes until their scheduled fork. All 240 revised attempts reached their minimum separation inside the original attempt window. Every vertex of every triangle touching the hand stayed in front of the conservative package envelope at each sampled frame. The closest lower bound was 26.7 mm across the full release and 32.1 mm in development.

The angle between the forearm and the line from wrist to middle knuckle was measured on both animations at the same frame, chosen by the revised closest approach. The median dropped from 29.9° to 8.1° in the 60 development attempts. The original wrist was already straighter in three cases. In `d6c901f84def` the angle changed from 36.6° to 8.5°. Both gestures missed the drink. The hand in the revised clip came a little closer to the bottle envelope.

## Did Astra distinguish a stopped reach from a touch?

The [runner](../scripts/shopbench_reach_astra.py) uses the same 22 adaptive, 12 every-frame and 17 stills visits that had a short reach in [Phase 2](shopbench-phase2.md). These groups overlap. The original and revised comparisons use the same contextual gaze prompts, model, sample clock, aliases, scorer and product order. We checked the single missed reach and a repeated attempt before continuing. Both checks count in the results.

The benchmark requires a one-to-one match on the correct drink inside its original interval. We also show how many stops Astra timed correctly when we ignore drink identity. False contact counts a visit once if a touch or lift was reported before the first approach ending in a real grip. On visits without a grip, the entire clip is checked. Full sequence compares ordered actions and drinks without requiring the exact timestamp. Product outcome covers lifts, returns and final disposition. As in Phase 2, an unambiguous drink color can identify the product even if Astra confused the package shape. A missing name receives no product credit.

**51 reruns across 22 distinct visits cost an estimated $11.54 of the additional $25.** All 85 underlying requests completed using GPT-6.3 Astra. The video receipts confirm deletion of all 34 temporary uploads. The remaining 17 readings used three still-image requests each. Ten of those readings warned about frame spacing or occlusion. Every attempt had at least one sampled frame in all three workflows in both versions.

| Original → revised | Visits | Timed stops | Timed with correct drink | False contact | Full sequence | Product outcome | Timed action F1 | Rerun cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive video | 22 | 35 → 36 / 36 | 35 → 36 / 36 | 1 → 0 | 9 → 10 | 22 → 22 | 76.1% → 76.4% | $4.29 |
| Every frame | 12 | 24 → 24 / 24 | 24 → 22 / 24 | 0 → 0 | 6 → 6 | 12 → 12 | 76.2% → 73.0% | $4.03 |
| Stills | 17 | 27 → 30 / 30 | 27 → 30 / 30 | 0 → 0 | 7 → 8 | 17 → 17 | 80.0% → 87.3% | $3.22 |

**Adaptive video.** The original attempt at 2.08–3.17 seconds in `d6c901f84def` was scored as a reach and touch. In the revised clip Astra identified the attempt at 2.75 seconds. All 20 genuine grips still had a touch report on the right drink between approach onset and grip end. The original and revised runs both passed all six strict matched pairs. Twelve of the 22 revised sequences still had one extra inspection each. The prompt permits bringing a drink close while the benchmark requires a dedicated turn. The scoring rule remains unchanged.

Replacing only the 22 affected readings in the original adaptive cohort gives **49/88 exact paths**, up from 48/88, with 88/88 product outcomes. This combines 22 new evaluations with 66 readings from unchanged videos. All 39 remaining path mismatches concern inspection. A single corrected error in a targeted development rerun is weak evidence for a general change in model performance.

**Every frame.** All 12 revised runs read every frame. Astra correctly timed both stops in `8cee6e938930` at 3.417 and 7.167 seconds but only described a shelf. It left both product fields blank. It correctly identified the green apple can when the shopper eventually gripped, lifted and returned it. The number of strict pairs fell from six to five because that check requires both stops on the correct drink.

**Stills.** Two reaches previously described as ordinary reaches became stopped attempts in `d6c901f84def` and `da207bf417a7`. In `e4411acf2ea2` the original report placed one attempt just beyond the window. The revised timestamp fell inside. Two full sequences became correct and one became incorrect. In that last visit, `91d5582f5675`, the reader saw both interrupted reaches and missed a later real grip, despite receiving a frame from the grip at 9.917 seconds in both versions.

## Which workflow to use

**Keep adaptive video for distinguishing hesitation from real grips.** The direct comparison uses the same 12 revised visits, six shoppers and six pairs for each workflow. The shopper stops twice, then either grips the drink in place or lifts and returns it. A strict pair requires two correct attempts, no premature contact and the right outcome in both visits, plus an explicit touch for the grip in place. The grip reports column credits a touch on the correct unit from approach onset through grip end. Timed action F1 still requires the narrower event intervals.

| Same 12 revised visits | Stops on correct drink | Grip reports | Strict pairs | Full sequences | Timed action F1 | Cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive | 24/24 | 12/12 | 6/6 | 6/12 | 76.2% | $2.45 |
| Every frame | 22/24 | 12/12 | 5/6 | 6/12 | 73.0% | $4.03 |
| Stills | 24/24 | 10/12 | 4/6 | 4/12 | 85.5% | $2.28 |

All three got every product outcome right on these 12 visits. Stills had the best timing score but omitted the touch on two stationary grips. The comparison is small. It uses a single reading per version and workflow. Sampling, compression and model variation can also affect the answers.

The full Phase 2 comparison retains each workflow’s original scope. Replacing only the changed movies gives the following totals. The 136 reused readings cost nothing on this rerun.

| Workflow | New + reused | Full sequences | Product outcomes | Timed action F1 | Gaze hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Adaptive | 22 + 66 | 49/88 | 88/88 | 72.3% | 909/949 |
| Every frame | 12 + 12 | 12/24 | 24/24 | 72.8% | 246/251 |
| Stills | 17 + 58 | 49/75 | 75/75 | 82.1% | 764/801 |

## Local gaze

All five variants were rerun on all 42 development clips, 5,741 frames each for the dense runs. The 60 attempts account for 940 frames. The same blink, transition and visibility masks leave 893 for scoring. All references, masks and sample clocks are identical across the two versions. Both models gave identical responses at the opening of each visit. Within each version the two sample schedules also agreed at every one of their 504 shared times per model.

| Method | Original, whole visits | Revised, whole visits | Original, during attempts | Revised, during attempts |
| --- | ---: | ---: | ---: | ---: |
| PaGE, 12 per clip | 334/454 | 317/454 | 66/75 | 59/75 |
| Gaze-LLE, 12 per clip | 131/454 | 87/454 | 52/75 | 22/75 |
| PaGE, 12 fps | 3,779/5,265 | 3,635/5,265 | 791/893 | 693/893 |
| Gaze-LLE, 12 fps | 1,588/5,265 | 1,140/5,265 | 565/893 | 275/893 |
| Center, 12 per clip | 4/454 | 4/454 | 0/75 | 0/75 |

**Comparison with Phase 1.** The action window in the table starts halfway through the approach and includes the stop. The [original hand study](shopbench-hand.md) used the incoming motion from its first frame up to the scheduled stop. The two intervals overlap. Using that original definition, PaGE fell from 593 to 525 hits out of 812 at 12 fps and from 52 to 46 out of 72 at 12 samples. Gaze-LLE fell from 270 to 97 out of 812 and from 24 to 11 out of 72.

Replacing only the 42 changed visits in the 144-visit development set gives these full-set totals. All 102 unchanged visits keep their original readings.

| Gaze schedule | PaGE, original → revised | Gaze-LLE, original → revised | Eligible samples |
| --- | ---: | ---: | ---: |
| 12 per clip | 1,076 → 1,059 | 465 → 421 | 1,564 |
| 12 fps | 11,284 → 11,140 | 5,070 → 4,622 | 16,198 |

During the 893 eligible attempt frames, Gaze-LLE lost 329 previous hits and gained 39. Of the losses, 156 became offscreen calls, 170 landed outside the target radius and three became unclear. Across all these frames its offscreen calls rose from 191 to 362. PaGE gave no offscreen calls. Its hit rate fell despite mapping more points. On the 1,009 frames with an established grip, Gaze-LLE changed from 570 to 568 hits and PaGE from 846 to 844.

**Change only the arm.** The [controlled comparison](../scripts/shopbench_reach_control.py) excludes 178 repeated frames at the start of matched pairs and 81 frames without a usable original detector box. It renders 634 original poses and changes only the right upper arm, forearm, wrist and fingers. It keeps the original effort parameter and head box for both predictions. This fixes the torso, head, eyes, display, timing, camera and light. Moving the arm can still change shadows and occlusion.

| Uncompressed pairs with identical head and detector-crop pixels | Original arm | Revised arm |
| --- | ---: | ---: |
| Gaze-LLE hits | 313/474 | 135/474 |
| Gaze-LLE raw peaks inside the radius | 431/474 | 250/474 |
| Gaze-LLE offscreen calls | 135/474 | 227/474 |
| PaGE hits | 466/474 | 417/474 |

Even the raw Gaze-LLE peaks moved away from the target. Adjusting an offscreen threshold alone cannot recover that loss. In these scenes the visible arm supplies a strong cue to both models. Keep onset, approach and grip scores separate. The six shoppers, repeated movements, shared assets and correlated frames limit generalization to stores.

## Frame selection and product tracking

| Evidence in at least one selected frame | Original | Revised |
| --- | ---: | ---: |
| Attempt, five Key views | 48/60 | 44/60 |
| Attempt, five motion picks | 36/60 | 33/60 |
| Attempt, five evenly spaced | 31/60 | 31/60 |
| Attempt, twelve evenly spaced | 58/60 | 58/60 |
| Established grip, five Key views | 22/36 | 31/36 |

No five-picture schedule captured both attempts in any of the 12 matched-ending clips. Twelve evenly spaced frames covered both in 10/12. This measures opportunity to see evidence, separate from what a reader reported.

The tracker lost the position of the attempted product at least once in 11/60 original windows and 0/60 revised windows. It reported no false movement or return during those windows in either version. Its five selected views showed temporary clearance in 8/12 restored visits on both versions, versus 5/12 with even spacing. It confirmed 12/18 stationary controls after the revision, up from 10, and abstained on all 12 real returns. The tracker starts from supplied product centers and cannot classify a touch.

## Reproduction

The full release has a v1-compatible manifest with a separate revision field and the parent digest. Stable IDs allow pairing. Use the media hash and the manifest to distinguish versions. The original bundle and the published Phase 1 and 2 scores remain intact. New model work used development shoppers only. This study reserved the 432 test visits. The later [v1.2 local gaze comparison](shopbench-heldout.md) scored those visits.

To replay, keep the [original bundle](shopbench.md) in `demo/shopbench` and the corrected 42-visit subset in `demo/shopbench-reach`. The [saved readings](shopbench-reach-readings.json) include local aggregate inputs and the arm-control predictions. The [comparison](shopbench-reach.json) includes per-visit Astra claims. The following command verifies the replay locally without submitting work.

```sh
python -m scripts.shopbench_reach_results --check
```

If you have the complete v1.1 release, you can use it in place of the 42-visit subset. Keep v1 in `demo/shopbench` for the comparison. This verifies the two sets of videos and answer files, then replays the same 51 readings from disk.

```sh
python -m scripts.shopbench_reach_results --check --root output/ShopBench-v1.1/shopbench
```

The [build instructions](../tools/scene/shopbench/README.md) describe preparing the exported rigs. With those inputs, a fresh render uses the following commands. The full build reuses the 42 corrected dev visits. Both builds expect an empty destination. The complete release can be evaluated by passing `--root output/ShopBench-v1.1/shopbench` to the [model runner](shopbench-running.md).

```sh
python -m tools.scene.shopbench.build_reach
python -m tools.scene.shopbench.build_reach --full
python -m tools.scene.shopbench.verify --root output/ShopBench-v1.1/shopbench --decode
```

For a fresh local comparison, run **both** sets of 42 development clips with the same code, model weights and device. Keep the archived runs in `output/shopbench/phase1` and `output/shopbench/reach` intact. From PowerShell with the project environment active and the [local models](shopbench-running.md) installed, run the following commands.

```powershell
$runs = "output/shopbench/fresh-reach"
if (Test-Path -LiteralPath $runs) { throw "Choose a new output directory" }
$revised = "demo/shopbench-reach"
$manifest = Get-Content -Raw -LiteralPath "$revised/manifest.json" | ConvertFrom-Json
$subset = foreach ($item in $manifest.cases) { "--case"; $item.id }
foreach ($m in 'page','gazelle','center','page-dense','gazelle-dense') {
    python -m scripts.shopbench_run $m --root demo/shopbench --split dev @subset --output "$runs/original/$m"
    if ($LASTEXITCODE -ne 0) { throw "Review the original $m run" }
    python -m scripts.shopbench_run $m --root $revised --split dev @subset --output "$runs/revised/$m"
    if ($LASTEXITCODE -ne 0) { throw "Review the revised $m run" }
}
python -m scripts.shopbench_reach_local --root $revised --original-runs "$runs/original" --runs-root "$runs/revised" --output "$runs/comparison.json"
if ($LASTEXITCODE -ne 0) { throw "Review the paired comparison inputs" }
```

The following separate development tools write to fixed paths under `output/shopbench`. Use a disposable working copy with the rendering inputs when regenerating the historical arm, frame and tracking controls. The archival bundle builder uses the original runner fingerprints.

```sh
python -m scripts.shopbench_reach_control
node scripts/shopbench_frames.mjs --reach original
node scripts/shopbench_frames.mjs --reach corrected
python -m scripts.shopbench_reach_frames
python -m scripts.shopbench_reach_track
```

The [bundle builder](../scripts/shopbench_reach_bundle.py) expects the full verifier output saved as `verified.json` inside the new full directory. Its gallery includes local 12-sample overlays for the 42 fresh development visits, with the 102 unchanged visits drawn from the original recordings. Every reading retains its source. The two local run identities differ because a field for gaze evidence was added to the shared result schema. The detector, gaze models and sampling code were unchanged.

MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. Used privately for research reference. B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
