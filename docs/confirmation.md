# When should a shelf call get a second look?

[Study plan](confirmation-protocol.md) · [Anonymous counts](confirmation.json) · [Earlier two-row check](camera-results.md) · [Using your own pictures](photos.md)

On 156 staged images, checking each local shelf assignment against Astra would have withheld **34 mistakes and 15 correct answers**. It would have used 66 more second readings than asking about local unknowns alone. The two methods agreed on a shelf cell 17 times. **Four agreements were wrong. All four were B2.**

Choose **Check 78 retail photos → Check shelf calls on 156 photos**. Compare B2 with A2. On B2 the readers agreed six times and only two targets matched. One was B3. Three were outside the bay, all on camera 1. All seven agreements on A2 matched. These are observations from this sample. Choosing a new rule for B2 after seeing them would require a new test.

![Six-cell shelf with six calls on B2 and a breakdown of the targets behind them](images/confirmation.png)

## The question

A local estimate can look decisive and still put the shopper on the wrong shelf. On the first 78 photos, Gaze-LLE made 14 errors. [Asking for a second reading only when it withheld](camera-fallback.md) left all 14 in the totals. We fixed a second rule before selecting a new set. Could two readers agreeing on a cell screen out mistakes without hiding too many correct calls?

* **Local** keeps Gaze-LLE unchanged.
* **Fill gaps** asks Astra only when the local result is unknown.
* **Check shelf** also asks about every local shelf assignment. If Astra names a different cell, says outside or withholds, the system records unknown. It keeps the local outside calls.
* **Astra** uses the second reading alone.

All four rules are replays. Both readers actually saw every eligible picture. Reads below count how often a rule would use the second answer. They do not measure money, latency or review time. An unknown earns no credit. A skipped picture has no pair.

## What the second reader changed

### Six-cell test

| View | Rule | Right | Wrong | Held | Skipped | Reads | False shelf calls, paired / selected outside photos |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Both | Local | 61 | 46 | 40 | 9 | 0 | 20 of 66 / 20 of 69 |
| Both | Fill gaps | 72 | 54 | 21 | 9 | 40 | 22 of 66 / 22 of 69 |
| Both | Check shelf | 57 | 20 | 70 | 9 | 106 | 5 of 66 / 5 of 69 |
| Both | Astra | 63 | 21 | 63 | 9 | 147 | 6 of 66 / 6 of 69 |
| 0 | Local | 33 | 27 | 18 | 2 | 0 | 12 of 40 / 12 of 42 |
| 0 | Fill gaps | 40 | 30 | 8 | 2 | 18 | 12 of 40 / 12 of 42 |
| 0 | Check shelf | 32 | 8 | 38 | 2 | 52 | 0 of 40 / 0 of 42 |
| 0 | Astra | 37 | 7 | 34 | 2 | 78 | 0 of 40 / 0 of 42 |
| 1 | Local | 28 | 19 | 22 | 7 | 0 | 8 of 26 / 8 of 27 |
| 1 | Fill gaps | 32 | 24 | 13 | 7 | 22 | 10 of 26 / 10 of 27 |
| 1 | Check shelf | 25 | 12 | 32 | 7 | 54 | 5 of 26 / 5 of 27 |
| 1 | Astra | 26 | 14 | 29 | 7 | 69 | 6 of 26 / 6 of 27 |

Only **13 of the 66 local shelf assignments were both correct and confirmed**. The full Check shelf result also contains answers supplied when Gaze-LLE withheld and all its outside calls. This explains why it has 57 correct answers overall. Fill gaps alone recovered 11 correct answers and added 8 new mistakes to Local. The 20 errors remaining after Check shelf include 5 false shelf calls from outside, 7 wrong shelf cells and 8 shelf targets called outside. On three of those eight both readers mistakenly said outside. Four shared cell errors plus those three give seven shared errors in all.

### Two kinds of disagreement

| Astra on a local shelf call | Local right | Local wrong | Result |
| --- | ---: | ---: | --- |
| Same cell | 13 | 4 | Keep all 17 |
| Other cell or outside | 2 | 10 | Withhold 12 |
| Unknown | 13 | 24 | Withhold 37 |

This decomposition of the primary comparison is descriptive. Most withheld mistakes came from Astra declining to answer. A withheld answer does not supply a corrected location. On a dashboard, moving all those answers to unknown can make a valid observation look like a cold shelf.

Of all 156 selections, the error count fell by 21.8 percentage points (95% participant interval 15.4–28.4). The correct count also fell by 9.6 points (5.0–14.7). Both changes have a fixed direction under this rule. The intervals reflect how much the magnitudes vary when resampling the 20 participants, keeping both cameras together. They cannot tell us what a lost answer is worth or establish a net gain. Report the two counts and the workload together.

### Does it help with a simpler question?

Collapse each target and both initial answers first. Then replay the rules. For each row of this table the 66 extra reads, 156 selections and nine skips stay fixed. This is separate from [asking for two rows directly](rows-results.md).

| Decision | Fill gaps, right / wrong / held | Check shelf, right / wrong / held | Mistakes withheld | Correct answers lost | Shared wrong shelf calls |
| --- | --- | --- | ---: | ---: | ---: |
| Cell | 72 / 54 / 21 | 57 / 20 / 70 | 34 | 15 | 4 |
| Row | 89 / 37 / 21 | 66 / 16 / 65 | 21 | 23 | 3 |
| Bay | 96 / 30 / 21 | 70 / 13 / 64 | 17 | 26 | 3 |

On the earlier two-row panel, replaying the same rule required 33 extra reads, withheld seven wrong answers and seven correct ones, and kept four shared wrong shelf calls. That panel helped form this question and uses a different prompt. The samples stay separate.

**Product decision.** Keep this comparison inside the camera check. Do not silently change ordinary surveys. Test the camera and intended level of detail on new volunteers before choosing a policy. If an exact placement matters, inspect where both readers made the same error. If the question is simply whether anyone looked at the bay, counting only agreed shelf calls may hide useful answers.

## What went through the app

We drew 156 different photos from [GOO-Real](https://github.com/upeee/GOO-GAZE2021), four per available participant and camera combination. All 234 source files across this and the earlier study have distinct image bytes. The 20 people, two views and staged retail scene overlap the earlier panel. The sample holds out new images only. Each annotation represents an instructed look. It cannot confirm eye fixation, identify a shopper’s preferred product or predict a purchase.

We mapped each instructed target onto the original right bay with two rows and three columns, then locked those targets before inference. The installed app normalized the photos and asked its local detector for one head per picture. An automated browser took every single valid box without adjustment. During import it reran detection for verification and required every box and every omission to match exactly. Each picture had one fixed head decision. We skipped eight pictures with multiple heads and one with none. A human operator should still review every mark. We kept the nine skipped targets in the selected totals.

Each of the remaining 147 pictures went to one fresh GPT-6.3 Astra reader in Codex. Each reader got one marked PNG, the app’s prompt and file-handling instructions. The file-handling instruction included a folder code such as `p012`. The code was its position in a shuffled list, so the isolation was not literally blind to that number. It revealed no source order, participant number, annotation or local answer. No product name was supplied to the estimator. We kept the first responses, re-created and verified the guide bytes, imported the replies in reverse order, then requested Gaze-LLE predictions from the comparison panel. The browser checked each normalized image, head box, shelf grid and empty names against the original request. Both camera checks used disposable libraries. No photo or shelf report was saved. The app records manual imports as unverified because matching a reply to a photo cannot prove who answered it.

All 147 first replies parsed. The detector overlapped the annotated head by more than 0.50 intersection over union on 146 of 147 accepted marks. We used the annotated head boxes only to check the detector. The instructed targets cannot verify where a participant's eyes actually fixated.

The two stages used separate UI builds. The comparison control was added after preparation. Both fingerprints are in the archive. The paired run checked every normalized photo, guide, prompt and head against preparation before using any reply. We regenerated all eight ZIP groups and confirmed the original Check JSON was byte-identical before and after local inference. We did not call the paid API.

## How to verify it

The [study file](confirmation.json) contains anonymous joint frequencies, counts by target and a frequency table of participant-level changes. The latter uses rows of `[selected, wrong removed, correct lost, participants]`. The app’s **All 156 · Study JSON** downloads this file as data. The software only records manual imports as unverified. Hashes help check consistency and cannot authenticate readers or their independence.

Run `python -m scripts.confirm_score` in the project environment to calculate all four rules at each level for each camera and both together. The scorer uses the public records, with no photos or model weights. [Reproduction details](reproduction.md#repeat-the-156-photo-shelf-check) explain the private browser exercise and its limits.
