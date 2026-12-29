# When is a second reading worth losing a local answer?

## Why test this

In the [78-picture camera check](camera-results.md), a [second opinion on unknowns alone](camera-fallback.md) recovered 13 correct answers and left 14 accepted errors untouched. This follow-up asks whether a second reader can screen assignments to a particular shelf cell. The original two-row results informed the question. This plan fixes the rules and a new six-cell sample before examining the selected outcomes.

## Inputs

Use only the verified validation shard in [the camera protocol](camera-protocol.md), from [GOO-Real](https://github.com/upeee/GOO-GAZE2021). The 20 participant numbers, two cameras and staged setting overlap that experiment. Only the pictures are held out. The material could overlap model training. This is a test of a workflow in a familiar scene.

1. Use the original 512 validation rows in file order. Exclude the earlier 78 indices, reconstructing them with the exact selection in `scripts.field_study.sample`. We inspected participant-camera group sizes to determine that each group has at least four other pictures.
2. Group remaining indices by participant number and camera. Iterate sorted pairs with one Python 3.12 `random.Random(731526)` generator. Sample four indices without replacement per pair. Shuffle the combined list with the same generator. Keep all 156 selections across 39 pairs, 80 from camera 0 and 76 from camera 1. Verify unique source image bytes across this panel and the earlier 78. Do not replace failures or choose cases by target or head quality.
3. Use the same right-bay quadrilaterals as the earlier study. Divide each into two rows and three columns. The annotation maps to one of six cells or outside. These are instructed targets in a staged retail dataset. They cannot establish fixation or product preference.

## Procedure

Use the installed application on Chrome and the prepared Intel device. Lock targets before inference. Keep the target codes and names outside prompts, guides and model requests. Request one local head detection per picture. Keep each single valid suggestion without adjustment. Skip missing, ambiguous or invalid suggestions for both methods and count them by target. A person operating the app would still need to check every mark.

Give each prepared picture to one fresh isolated GPT-6.3 Astra reader in Codex. Supply only that picture's marked PNG, the current app prompt and file handling instructions. Do not reveal identities, labels, source filenames, order, other answers, model comparison or policy. Preserve each first answer, including abstentions. Record malformed or missing answers separately and leave them unprocessed. Do not ask for another answer. An imported reply cannot authenticate a model. No paid API.

Verify each marked guide and prompt before importing. Run the installed Gaze-LLE estimator on the same normalized images with the same confirmed boxes, corners, grid and current operating point. Check equality of the paired inputs. Use all available pairs to evaluate the rules offline. Keep detector skips in selected denominators. If a transport, browser or setup issue interrupts the run, correct the tooling and replay the same inputs and first answers.

## Decisions

Use exactly these four policies at the original six-cell resolution.

| Policy | If local says outside | If local names a shelf cell | If local says unknown |
| --- | --- | --- | --- |
| Local | Keep | Keep | Keep unknown |
| Fill gaps | Keep | Keep | Use Astra |
| Check shelf | Keep | Keep only if Astra agrees on the cell, otherwise unknown | Use Astra |
| Astra | Use Astra | Use Astra | Use Astra |

The primary comparison is **Check shelf versus Fill gaps**. The extra consultations are exactly the local shelf assignments. Count incorrect local assignments removed, correct local assignments lost and mistakes both methods accepted. Show both correct and incorrect differences per selected photo. A withheld result earns no credit and is distinct from an incorrect assertion. There is no assumed exchange rate between an error, a missed correct answer and an extra consultation.

Show a descriptive 95% percentile interval for the two paired differences per selected photo. Group by participant, retaining both camera views together. Publish an anonymous frequency table of (selected, wrong removed, correct lost), expand in sorted tuple order and resample 20 participants with replacement in 10,000 draws using NumPy `default_rng(731526)`. Divide each sampled sum by its sampled selection count. These intervals describe variation among the observed participants, without adjustment for multiple comparisons.

For each camera and pooled, report correct, wrong, withheld, skipped and number of consultations for each policy. Distinguish false shelf assignments among outside targets from wrong cells for shelf targets. Count false assignments per selected outside photo, including detector skips. Also show the completed denominator. Every eligible picture is actually read by both methods. Simulated consultations represent workload only. No latency or cost inference.

As a secondary calculation, collapse targets and both six-cell answers to rows, or to one bay, **before** applying each rule again. This asks whether agreement at a coarser level could preserve useful answers. It is separate from prompting for rows directly. Replay the four rules separately on the already-known 78 two-row cases for context. Do not pool studies or tune rules from the new results.

Use a separate calculation to check the app's joint counts by camera and the four policies against the original inputs and outputs. Publish aggregate counts and whole-run fingerprints only. Keep photographs, per-picture answers, annotations, logs, participant numbers, marks and guide archives out of version control and release files.
