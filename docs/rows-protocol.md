# Should the camera be asked about rows or individual cells?

A shelf planner may need to compare the upper and lower shelves. Two ways to do that look similar in a report. First, request six cells and combine each row’s three cells afterwards. Second, remove the vertical lines and ask about just the two rows from the start. A reader who withholds a six-way choice may still see a clear row.

This follow-up was designed after seeing the [photo survey](survey-results.md) and [synthetic stills](stills-protocol.md). It is a repeated, known-data engineering experiment. This document and the input set are fixed before the first two-row answer.

## Inputs and methods

- Use all 60 photos from the survey in the same order, one from each participant at each camera. Reuse the exact browser-prepared JPEGs, operator head boxes and four corners. Include the same 12 bundled synthetic photos in a separate descriptive comparison. Do not select or replace inputs based on the results.
- The first method maps A1, A2 and A3 to Upper and B1, B2 and B3 to Lower, preserving outside and unknown. Apply this to the existing **app** responses from Astra in Codex. Keep the original six-cell benchmark out of this comparison.
- For the second, change only the grid to two rows and one column, with no names. Rebuild the guide, check and prompt with the installed photo path. Give each image to its own fresh GPT-6.3 Astra reader in Codex without other history. Give it just its marked PNG, generated prompt and local file instructions. Supply no dataset, reference, other view, answers or order cues about targets. Keep the first response, including any mistakes. Invalid responses receive no credit and count as unresolved, with the invalid count reported separately.
- Keep the local estimator as a check on geometry. Its model receives the unmarked image and head. Recompute using a two-row layout and verify whether the results equal the collapsed six-cell local calls. Treat this as a functional check on the tested backend.

## Scoring

Evaluate both Astra methods at the same resolution. Count upper, lower, outside the marked bay or unknown. Give credit only for the correct instructed row or a correct outside call. Each retail image contributes once.

The primary difference is **correct decisions per 60 pictures**, direct rows minus collapsed cells. Report wrong calls, coverage, false shelf calls on the outside targets, row confusion and the complete paired movement between right, wrong and unanswered. Give camera-specific counts. Resample the 30 participants with replacement 10,000 times, retaining both photos, to form a percentile interval on the change in correct decisions per picture. Use NumPy default_rng with seed 276041. Keep participant changes anonymous and sorted for an offline check.

For the 12 synthetic stills, retain all outputs and camera times. Exclude scripted transitions only from scoring against the intended target. Show the first example in the existing photo challenge order, regardless of outcome. No confidence interval for the single animated shopper.

No change to the app defaults, no selection of a winning model and no claim of a causal effect from a single reading. Guide appearance, response vocabulary, check string and each reader’s own variability can all affect the comparison. This study does not measure API performance or natural shopper behaviour.
