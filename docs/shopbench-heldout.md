# ShopBench v1.2 · Local gaze on 432 held-out videos

**PaGE hit 3,723 of 4,757 eligible moments (78.3%). Gaze-LLE hit 1,334 (28.0%).** PaGE led for each of the 18 held-out shoppers. The paired advantage was 50.2 percentage points, with a 95% shopper bootstrap interval of 46.3 to 53.8 points. This supports PaGE as the local gaze default for these scenes.

All three methods completed every clip, including the revised stopped reaches. There were 5,184 scheduled moments per method. The answer key masks 427, leaving 4,691 targets and 66 offscreen moments. We ran the 12-sample application workflow. The full 52,856-frame reference is used to check opportunity for look and hand disagreement. No dense inference, Astra calls or action predictions are included.

| Local method | Development, 144 videos | Test, 432 videos | Test answers | Test unclear | Distinct opening hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| PaGE | 1,059/1,564 (67.7%) | 3,723/4,757 (78.3%) | 4,615 | 142 | 266/360 (73.9%) |
| Gaze-LLE | 421/1,564 (26.9%) | 1,334/4,757 (28.0%) | 4,612 | 145 | 1/360 (0.3%) |
| Image center | 94/1,564 (6.0%) | 291/4,757 (6.1%) | 4,757 | 0 | 0/360 |

The different shopper groups and different answer rates matter. PaGE withheld 129/1,564 on development (8.2%) and 142/4,757 on test (3.0%). Accuracy per test shopper ranges from 57.7% to 90.2%. The higher test score does not establish a model improvement.

## Why the first look still fails

The 72 matched pairs share their openings. We hashed decoded first frames and checked identical labels and model points for both endings. Counting every clip gives 316/432 for PaGE and 1/432 for Gaze-LLE. Counting each distinct image once gives 266/360 and 1/360.

- Gaze-LLE labelled **270 of 360** visible opening targets offscreen, declined 9, and mapped 81. Just one mapped point was within tolerance, 30.5 pixels from the target on S11's `3d32eb44e90a`. Both offscreen classification and spatial error contribute.
- PaGE labelled none of the openings offscreen, declined 9 and mapped 351. Of these, 85 points were outside tolerance.
- Across the full clock Gaze-LLE got 66/66 true away moments and also called 2,610/4,691 visible targets away. PaGE got 55/66 true away moments and made just 12 false away calls. Reporting offscreen recall alone would favour Gaze-LLE.

## When the hand is informative

| Visible target phase | PaGE | Gaze-LLE |
| --- | ---: | ---: |
| Opening, per visit | 316/432 | 1/432 |
| Approach to contact | 488/585 | 248/585 |
| Approach stopping short | 143/196 | 14/196 |
| Grip | 1,313/1,461 | 806/1,461 |
| Other target moments | 1,408/2,017 | 199/2,017 |

In 192 two-drink visits the first look and first reach pointed to different drinks. PaGE found 145 of those opening targets and Gaze-LLE found zero. During action the data offer a much weaker test. Only 30 of 781 sampled approaches had a different gaze target from the hand destination, with 19 PaGE hits and zero Gaze-LLE hits. None of the 1,461 sampled grips disagreed. The conflict subset overlaps the approach rows.

Across all reference frames there were 182 conflicts in 8,914 approach targets and none in 16,670 grip targets. All approach conflicts occurred within three frames of movement onset. A model can do well during grip by following the hand. Include sustained looks at a second product during handling in a future independent test.

## What was held out

All 18 test characters (S07–S24) perform all 24 scenarios. The six development characters are disjoint. Stock, skeleton families, cameras, environment and scenario logic recur. The result measures generalization across synthetic shoppers under these conditions. It cannot establish accuracy on real customers or unseen stores. Treat this as a completed test. Future changes informed by these results need an independent confirmation set.

The standard app clock samples 12 moments including both ends. We used the published 5% diagonal rule at 960 × 540 (about 55 pixels). A target hit needs a point inside that radius. An offscreen label needs an explicit away response. Unclear samples stay in the denominator. The comparison uses paired differences over eligible samples with 2,000 bootstrap draws of whole shoppers, seed 2026. It keeps multiple frames and paired endings from one shopper together.

We checked the full v1.2 manifest, source video hashes, prediction receipts, model versions, Intel device settings, normalized input hashes and sample schedules across all three methods. Test runs match the pipeline and runner fingerprints of the corrected development recordings. The archived development comparison combines those with unchanged recordings made under the earlier pipeline fingerprint. It is a reference, not a fresh paired run on the same people.

Two MP4s (`56c39e649ff1`, `e147833d1f48`) reported a normalized track end 1 ms earlier than the source. Before retrying, the recovery pass verified all 116 and 74 presentation timestamps on the exact 12 Hz clock, respectively, and identical requested samples. The runner independently normalized the original bytes again and matched the verified media hash. No frame was added or removed. The manifest and all scoring rules stayed fixed.

## Reproduce

Use the [model setup and runner](shopbench-running.md) with the full v1.2 folder and Intel GPU. The published [summary](shopbench-heldout.json) includes counts by shopper, tag, scenario, opening type and motion phase. The detailed local output is `output/shopbench/heldout/comparison.json`. With the saved run directories present, verification is offline.

```sh
python -m scripts.shopbench_heldout --check
```

The command above is for **archived runs**. It requires the exact original runner and pipeline fingerprints. Keep `output/shopbench/heldout` and its receipts intact.

For a **fresh comparison**, use PowerShell from the project root with the local models installed. Score all three current runs together in a new directory. The runner itself checks every presentation timestamp and both sampling schedules before accepting a 1 ms container difference. Save the new comparison separately from the published report.

```powershell
$env:SIGHTLINE_DEVICE = "intel-gpu"
$root = "output/ShopBench-v1.2/shopbench"
$runs = "output/shopbench/fresh-test"
if (Test-Path -LiteralPath $runs) { throw "Choose a new output directory" }
foreach ($name in @("center", "gazelle", "page")) {
    python -m scripts.shopbench_run $name --root $root --split test --output "$runs/$name"
    if ($LASTEXITCODE -ne 0) { throw "Review the $name run and its receipts" }
}
python -m scripts.shopbench_score --root $root --split test --output "$runs/comparison.json" "center=$runs/center" "gazelle=$runs/gazelle" "page=$runs/page"
if ($LASTEXITCODE -ne 0) { throw "Review the comparison inputs" }
```

See the [cross-benchmark audit](benchmark-audit.md) for differences in gaze targets, coverage, timing and product identity.
