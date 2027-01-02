# Compare ShopBench runs

See the [scoring audit](benchmark-audit.md) for product resolution and the difference between first contact and completed grip. The [held-out results](shopbench-heldout.md) use the unchanged 5% gaze threshold.

The [v1.2 inspection study](shopbench-inspection.md) scores a turn or bringing a drink close. Pass `--root output/ShopBench-v1.2/shopbench` to select that answer key. To rescore the published Astra readings without any calls, run `python -m scripts.shopbench_inspection_results --check`.

[Run the pipeline](shopbench-running.md) once per variant. Score the same split offline from the repository root. This example compares two saved local runs. It prints the overall results and saves the breakdown by action, scenario, tag and clip.

```sh
python -m scripts.shopbench_score gazelle=output/shopbench/gazelle page=output/shopbench/page --split dev --output output/shopbench/comparison.json
```

The first named method is the baseline. Add more `NAME=PATH` arguments to compare each with that baseline. Paths can point to run directories or the [recorded development readings](shopbench.md#recorded-local-runs). The default split is `dev`. Set the evaluation rules on development cases, then use `--split test` for held-out shoppers. Use the same `--root`, `--case` or `--limit` as the runner if you selected a subset. Missing predictions remain in the report. A small prefix is useful for checking integration. It may omit entire scenarios or shoppers.

## Read the report

Start with `methods.<name>.overall`. Compare `cases`, `shoppers`, `status` and each task's `assessed` count before comparing rates. A blank rate (`null`) means the task has no assessments or the denominator is zero. All rates use a scale of 0 to 1. The same summaries appear under `scenarios` and `tags`. Tags overlap, so adding their counts can double-count clips.

**Gaze.** Each clip contributes the 12 requested moments from the app, including the first and last frames. Dense runs use these same moments in `gaze` and separately report all frames of dense readings in `dense_gaze`. Ignore references leave the denominator entirely. Among eligible moments, a hit requires either an explicit away response for an offscreen reference or a mapped point within 5% of the image diagonal of a scripted target. Use `--radius 0.03` to repeat with a tighter 3% threshold. Pixel distance accounts for the image aspect ratio.

- `hit_rate` uses all eligible moments, including unclear and missing replies. `coverage` counts mapped or away answers over that same denominator.
- `target_hit_rate` and `away_recall` separate the two tasks. `mean_error_px` includes only mapped predictions on target frames. A low error with few mapped targets may reflect selective answering.
- Native video sometimes supplies an adjacent supporting frame. The primary score uses the requested time. `shifted` counts eligible moments supported by a different timestamp. Fast motion can affect this score.

**Actions.** The scored kinds are reach, attempt, touch, lift, inspect, return, held, misplaced, adjust and basket. Other observations and free-text descriptions receive no credit or penalty. A timed match requires the same kind and product with `start_ms <= event.ms < end_ms`. Each prediction and reference can match once. The scorer processes anchors in time order and takes the earliest ending available window. This preserves separate attempts and penalizes duplicates. A hold must land on the last frame.

- `precision`, `recall` and `f1` pool counts over clips assessed for actions. `by_kind` exposes the individual counts. `recall_all` includes missed opportunities on every selected clip. Check `false_lift_cases` against `no_lift_cases` for spurious pickups on controls.
- `exact_path_rate` requires the entire ordered sequence of kind and product pairs, including repetitions. Sort by prediction time or reference start time, preserving list order for ties. `exact_timed_paths` additionally requires every event to match a window. `exact_path_rate_all` uses every selected clip.
- An empty action list earns an exact path on an empty control. A null list means unassessed and earns no credit. A gaze-only method has null action rates.
- `exact_outcome_rate` compares the ordered lift, return, basket, misplaced and held claims for each product, preserving repeats and disregarding timing. A missed lift followed by a missed return fails even when the final stock matches. `matched_endings` requires a correct outcome sequence on both films of a selected pair. Check `both_assessed` against `pairs`. Unpaired selections are counted separately as `single_members`.
- `input_coverage` counts action windows that contain at least one logged action picture or confirmed native video frame. It uses only clips with an input log and includes events the model missed. `windows_sampled` gives the per-clip count. A frame inside a window cannot guarantee a clear view.

**First look and first reach.** The `link` metric tests both product IDs together. A case needs a valid opening gaze target and both scripted IDs. The first predicted gaze point must be nearest to one unique opening product center within the gaze radius. The earliest reach or attempt must identify a product. `coverage` counts resolvable pairs and `hit_rate` counts pairs with both IDs correct, each over eligible clips. A swapped pair fails even if both products appear in the answer. Event timing is scored separately.

**Paired differences.** Under `paired`, each delta is candidate minus baseline on cases where both assessed that task. Gaze weights eligible moments and path and link weight eligible clips. An unclear reply or an unresolved link still counts against the method. A delta of 0.04 is four percentage points. The 95% interval resamples shoppers with replacement 2,000 times using seed 2026, keeping each shopper's clips and both methods together. With fewer than two contributing shoppers the interval is omitted. Few rigs, repeated choreography and shared assets limit generalization even when the interval is narrow. These synthetic comparisons cannot establish accuracy on shoppers in a real store.

## Score a different model

Give the model only the silent movie and its playback clock. Save one raw [Reading](../sightline/encounters/models.py) per case as `<id>.json` in a fresh directory. Supply 12 gaze samples on `sample_times(duration_ms)` or all normalized frames for a dense gaze-only model. Action-only readings use an empty gaze list. Each event needs an anchor, an ordered list of evidence times including the anchor and a short description. Use normalized coordinates measured from the top left.

Use consistent product labels. Exact product IDs take priority. Otherwise a label must match one product through its ID or aliases, ignoring case and punctuation. Aliases of at least three characters can occur as whole phrases inside longer names. Ambiguous or missing products count as extra claims. Review the zero-based indices under `cases.<id>` to distinguish naming problems from missed actions.

The scorer checks the answer file digest and clock. For directories from the runner, it also verifies the manifest digest, source receipt and prediction digest. Independent files without runner metadata are marked `provided`. Their provenance must be checked separately. Invalid readings stop scoring. No inference or API requests occur during scoring.
