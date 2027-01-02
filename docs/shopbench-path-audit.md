# What caused the 40 adaptive sequence misses?

The [current v1.2 results](shopbench-inspection.md) count a turn or bringing the drink close. This earlier analysis uses the turn-only definition.

The [frozen Phase 2 comparison](shopbench-phase2.md) had 48 exact action sequences in 88 development visits. The audit replays those readings without another call. It compares the ordered action and drink labels. Timing, package wording and gaze are separate questions.

| Difference from the script | Visits | Interpretation |
| --- | ---: | --- |
| One extra inspection | 35 | The shopper brought the right drink closer while holding it. |
| Two extra inspections | 4 | Both claims occurred on distinct lifts. |
| Contact during a stopped reach | 1 | The hand and bottle overlap in projection. Their meshes remain separated. |
| Remaining unexplained mismatches | 0 | The original scorer reproduces the published totals. |

## Which motions qualify as inspection?

The [Astra guide](../sightline/encounters/cloud_protocol.py) permits turning a product **or bringing it close**. The [ShopBench definition](shopbench.md) describes a dedicated in-hand turn. The [director](../tools/scene/shopbench/director.py) assigns this event to two movement types. The [verifier](../tools/scene/shopbench/verify.py) requires a gripped product to turn through more than 20° during each such window.

In all 43 extra claims, the named drink was gripped, visible and closer to both the right eye and upper torso at the cited frame than immediately before lifting. It moved 15.3–24.3 cm out toward the aisle. The rotation across each grip was 13–17°, compared with 25.7–33.7° on the 26 scripted inspections. That separation describes this simulator. It cannot establish a human shopper’s intent.

Astra called 69 of 70 lifts inspections, including the 26 scripted turns and 43 of 44 other lifts. This makes the label a poor proxy for deliberate examination. If deliberate turns are the goal, keep the original 48/88 and align the prompt before the next evaluation. If bringing a drink close is also relevant, score that motion separately.

**Sensitivity check.** Allowing a single extra inspection between a lift and its own outcome under the conditions above gives 87/88 sequences. All scripted turns remain required. This rule was devised after examining the errors. The official score stays at 48/88. It does not test the timestamps or every sentence in the descriptions. Two of the 39 visits also had package wording errors.

## The stopped reach

In `d6c901f84def`, Astra described fingers settling against the green bottle at 2.333 seconds. The animated hand stayed at least 36 mm clear throughout the original clip and at least 38 mm clear at the cited time. The solver examined every triangle touching the right-hand mesh against the front plane of the largest package envelope at every video frame. No grip or product motion occurred.

The contact claim is physically wrong in the original scene. The animation also encouraged that reading. It used a partial closing grip shifted away from the bottle. Human review flagged the implausible gesture and prompted a separate corrected-motion evaluation. Keep this case as a rendering confound when interpreting the model failure.

## Review the evidence

The [offline audit](../scripts/shopbench_path_audit.py) requires the original bundle at `demo/shopbench` and the [exported bind meshes](../tools/scene/shopbench/README.md). Run `python -m scripts.shopbench_path_audit` at the repository root. It checks the recording digest, scores, media hashes and motion, decodes the 40 mismatches and writes these files under `output/shopbench/phase2`.

- `human-review.html` plays the original videos with both answers initially hidden. Select the mixed set to include all 88 visits. Export judgments before moving to another machine.
- `path-audit.csv` contains the 44 disputed claims, with timestamps, model wording and measurements.
- `path-audit.json` contains per-visit evidence including the 48 original matches.

For an inspection comparison, watch the quick return in `63c1285da8ca` and the explicit turn in `ee573f24e652`. The first two visits in the disputed queue are the examples described in the audit. The interface supports independent human review. It does not constitute a human accuracy study.
