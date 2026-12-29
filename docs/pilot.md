# A one-bay pilot

**Decision to make** — Can a fixed camera reliably tell a merchandising team which part of a display gets noticed often enough to justify a closer look? A directional estimate can suggest what to test next. An independent, randomized merchandising trial would be needed to estimate an effect on sales.

The numbers below are proposed design choices for a small engineering pilot. They are neither Auki requirements nor measured store results.

## Before collecting anything

Use one reserved aisle, adult volunteers who opt in, a fixed camera and an unchanged six-zone bay. Keep bystanders out of the frame. Give people a way to stop and withdraw their recordings. Establish who can access footage, whether any external processing is permitted and when originals, normalized copies and exports will be removed. The local app keeps identifiable pictures and an unencrypted database. Keep them on an access-controlled device. A cloud run requires its own authorization and budget.

Mount the camera once. Record its height, distance to the plane, approximate viewing angle, lighting, resolution, shelf dimensions and product map. Save one calibration. Redo the setup if the camera or shelf moves. Collect six separate volunteers for development. Choose placement and the intended reporting level from that development set, then freeze the protocol, models, prompts and thresholds.

## Hold out people and instructions

Recruit a separate group of 30 volunteers for an initial feasibility check. This is a planning size. It does not guarantee a useful confidence interval. Plan three 20-second clips per person, or 30 minutes of video overall. Counterbalance clip order. Give each person randomized, timed instructions outside the camera view. Keep scripts, cues, filenames and reference labels out of model inputs.

| Condition | Task | Failure to watch |
| --- | --- | --- |
| `turn` | Move the head freely between target zones and look at a phone or an adjacent bay | A nearby object projects onto the shelf in 2D |
| `steady` | Keep the head roughly steady while looking between zones, then deliberately away | A head-only estimate repeats one target |
| `occlusion` | Take a short step along the shelf, briefly obstruct the face, then resume the task | The tracker carries a stale box or switches people |

Use the [offline cue runner](cues.md) to rehearse and generate the two schedules separately. Each clip includes clear off-bay events, eight holds of 2 s and eight transitions of 0.5 s. The plan balances target zones across people and includes repeat visits. Keep a log of exclusions and deviations from the planned counts.

Instructions give the **intended** target. Independently check adherence and mark ambiguous windows `unknown` before seeing predictions. Have two reviewers label a preselected subset independently and resolve disagreements without model output. Record their agreement and missed cues. For claims about actual fixations use synchronized, calibrated eye-tracking reference data with its own validity checks. Neither an instruction nor a human estimate from this camera establishes fixation.

## Run the comparison

1. Use **New analysis → Video clip**. Reuse the fixed grid and draw a fresh head box on each opening frame. Keep personal identifiers out of study and product names. Choose **Review before running → Load timed review** to check and save the references, or label every interval by hand before inspecting model answers. Mark transitions unknown. Record deviations, failed jobs and withdrawals separately.
2. Run Gaze-LLE with one fixed tracker and configuration. Only where approved, run the direct Astra API on exactly the same normalized clip. Check provider frame coverage, deletion warnings, usage and receipts. Do not silently replace a failed job with a successful retry. Do not pool manual imports with API runs.
3. Choose **Export → Complete JSON** separately for each run after both have finished. In a private folder, group the two exports with a temporary participant code. Retain the same code across that person's conditions to preserve within-person dependence. Keep the withdrawal key elsewhere.
4. If an existing shelf estimator can be evaluated, request its time-aligned outputs and record its input advantages. Compare on the same camera moments and references. No comparison against Auki’s system has been performed here.

## Rehearse and score

[The paired scorer](../scripts/pilot.py) reads participant exports without opening the recordings. Run the rehearsal from the repository root. It loads the bundled synthetic examples in a temporary library and makes no model requests.

```sh
uv run --no-sync python -m scripts.pilot --practice
```

The rehearsal compares the packaged detector run with a Codex video review. Across two synthetic clips, 23.5 of 30 seconds have clear scripted targets. The reader got all 31 answers right but supplied only 31 answers for 47 scorable samples. One animation supplies both clips, so the paired interval is absent. This checks the scoring procedure. It gives no estimate of native API performance.

For a participant study, choose `zone`, `row`, `column` or `bay` before evaluation. **Finish and save all labels before starting the first analysis of each study.** Create a private manifest beside the exports. Use the local Gaze-LLE run as `baseline` and the direct Astra API run as `candidate`. The example shows the first pair of a larger manifest.

```json
{
  "level": "zone",
  "clips": [
    {
      "participant": "p01",
      "condition": "turn",
      "baseline": "p01-turn-local.json",
      "candidate": "p01-turn-astra.json"
    }
  ]
}
```

```sh
uv run --no-sync python -m scripts.pilot --manifest .local/pilot/plan.json --output .local/pilot/results.json
```

The scorer recomputes the results from observations. Both exports must show complete labels at submission and the same revision as the study's first queued run. Editing the labels and re-exporting both runs makes that study ineligible, even if the original run was removed. Older studies without a recorded history are also ineligible. These checks cannot establish that a reviewer was blind to predictions outside the study.

The scorer rejects gaps, repeated participant conditions, identical normalized media and changes in layout or estimator settings. Check for overlapping excerpts separately. A direct API answer needs a recorded full frame in its window within 125 ms of the midpoint. A missing frame must yield `unknown`. Check `methods.candidate.receipts` for missing frames and clips without confirmed upload deletion. The scorer checks internal consistency only. Retain the original receipts privately.

The aggregate output omits participant codes, filenames, titles, frame-level observations and hashes. Keep small groups private because totals can still describe one person.

The `timed_reviews` summary separates clips without a cue record. For double reviews it gives agreement on the 32 half-second hold windows per clip, including agreement on unknowns and excluding the eight forced movements. Disputed windows are excluded from scoring. The summary also counts extra exclusions during import. Timed records must match across exports, match the manifest condition, come from the held-out cohort and retain the original import revision. The scorer cannot check the participant code against the original download because the database omits it. Keep that check in the operator log.

## What would justify a larger trial?

Use the difference in **correctly assigned time as a share of scorable time** as the primary comparison. Each sample contributes its actual length, including a partial final window. Longer scorable clips have more weight. Unknown estimates earn no credit. Unknown references are excluded. Inspect `excluded_predictions_ms` to see how much time each method assigned to each region during those excluded windows. These estimates enter a full-clip shelf report and can change which region leads. The secondary shared-answer score describes only the samples both methods answered.

Choose tolerances with the retailer in advance. If the smallest change worth acting on is ten percentage points, an initial tolerance could be five points of error in each region's share of scorable time. The report writes five points as `0.05`. Check each condition as well as the pooled result.

| Check | How to interpret it |
| --- | --- |
| `region_support` and `share_error` | Each region shows reference time and the number of contributing people. Signed error is predicted time minus reference time divided by all scorable time. A region with no targets is untested even if its error is zero. The overall maximum is undefined when no shelf targets exist. |
| `clip_errors` | Opposite errors can cancel. Overestimating A1 by 20 points in one clip and underestimating it by 20 in another equally long clip gives zero pooled bias. The mean and 90th percentile use the largest absolute regional error in each clip with shelf targets. Each eligible clip counts once. |
| `clip_errors.leader` | Among clips with one clear leading region, count matches, different leaders, predicted ties and no shelf prediction. Tied references are counted separately. A single-region view has no ranking. |
| `off_coverage` and `shelf_coverage` | Fraction of clear samples answered within each reference class. Withholding every off-bay answer could leave high overall coverage and zero false shelf calls. The false shelf rate counts calls against **all** clear off-bay samples, including abstentions. |
| `shelf_correct_time_share` | Correctly assigned time on shelf targets divided by time with clear shelf targets. A method cannot raise this measure by recognizing looks away. |

The 95% intervals use 10,000 resamples of whole participants, keeping both methods and each person's clips together. A measure needs at least two contributing participants for an interval. For regional bias this means two participants with targets in that region. Draws with an empty denominator are omitted from the corresponding interval. The report gives usable draw counts for shelf and off-bay measures. These are descriptive intervals for individual measures, without adjustment for multiple comparisons. Rare events can give a zero-width interval. An observed zero cannot rule out future errors.

For an initial progression rule require all of the following.

- Each included participant has all three conditions. Every clip has shelf targets and off-bay controls. Each condition tests every displayed region across multiple people. Report exclusions and failures against the planned 90 clips. Resolve substantial attrition before relying on complete pairs.
- The lower end of the paired 95% interval for the candidate's gain in correct time is above zero. The candidate answers at least 80% of clear shelf samples and 80% of clear off-bay samples separately. At most 5% of clear off-bay samples receive a shelf label. Report raw denominators and uncertainty even when these point targets are met.
- Every reported region meets the agreed share error tolerance. Before collection, also set acceptable limits on errors within individual clips and on how often the leading region is missed if the team will use rankings. Check accuracy, coverage, timing and failure cases separately for turns, subtle shifts and obstructions.
- Actual provider charges, retries, processing delays, data controls and cleanup fit the agreed operating budget. Estimated cost per minute covers recorded usage only. Add failed attempts from billing records.

If a condition fails, inspect the examples and change one factor on development data. A coarser level suggested by the exploratory results requires confirmation on a fresh held-out cohort. If estimates cannot resolve the intended decision, withhold the heatmap for that use.
