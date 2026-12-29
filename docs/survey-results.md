# What changed when the app handled the same 60 photos?

**The app workflow gave ten fewer correct answers and eight fewer mistakes.** The original Astra benchmark answered 60 of 60. With the installed photo survey’s marked picture and prompt, Astra answered 42. A dashboard that showed accuracy only among answers would hide this tradeoff.

## One decision per picture

We reused the original GOO-Real pilot. The same 30 people contributed one photo in each of two camera views. Across the 60 pictures, 37 instructed targets fell inside the six-zone bay and 23 outside it. A correct answer means the exact zone, or outside when the reference was outside. Each withheld answer gets zero credit per opportunity and stays out of the accuracy among answers.

| Method and input | Correct | Wrong | Withheld | Correct among answers | False shelf calls on 23 outside targets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Astra in Codex, original benchmark | 45 | 15 | 0 | 45/60 · 75.0% | 3 |
| Same benchmark, reverse-order repeat | 43 | 16 | 1 | 43/59 · 72.9% | 3 |
| Astra in Codex, single-photo survey | 35 | 7 | 18 | 35/42 · 83.3% | 1 |
| Gaze-LLE, single-photo survey | 30 | 15 | 15 | 30/45 · 66.7% | 2 |

The survey produced 60 valid first responses. Of the 23 shelf decisions, 19 cited head direction alone and four cited eyes as well. Another 19 photos were classified outside. Of the 18 withheld, 17 were unclear and one was obstructed. These are model-provided reason codes. There was no independent measurement of eye visibility.

- **Answer rate** fell by 30.0 percentage points, with a paired 95% interval from −41.7 to −18.3.
- **Correct per photo** fell from 45/60 to 35/60. The change was −16.7 points, with a paired 95% interval from −25.0 to −8.3.
- Among the **42 shared answers** the two Astra workflows chose the same label 41 times. The original got 36 right and the app got 35. The original also got nine right on the 18 photos the app withheld.
- Among the **34 photos both survey methods answered**, Astra got 29 right and Gaze-LLE got 26. The local method returned the same 60 decisions under both the original CPU workflow and the app’s Intel GPU workflow, including abstentions.

The two intervals resample 30 participants with both photos together, 10,000 times with replacement. They describe variation within this pilot. Conditioning on answered cases changes the mix of photos, even for the same model.

## Which estimates disappeared?

| View | Benchmark, correct / answered | Photo survey, correct / answered | Local, correct / answered | Pictures |
| --- | ---: | ---: | ---: | ---: |
| Camera 0 | 25 / 30 | 18 / 19 | 19 / 25 | 30 |
| Camera 1 | 20 / 30 | 17 / 23 | 11 / 20 | 30 |

| Source | A1 | A2 | A3 | B1 | B2 | B3 | Outside | Unknown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Instructed target | 11 | 12 | 4 | 4 | 4 | 2 | 23 | 0 |
| Original Astra | 5 | 16 | 3 | 3 | 7 | 3 | 23 | 0 |
| Survey Astra | 4 | 12 | 2 | 2 | 2 | 1 | 19 | 18 |
| Survey Gaze-LLE | 12 | 5 | 0 | 3 | 2 | 1 | 22 | 15 |

Of 37 on-bay targets, survey Astra answered 24 and located 18 exactly. It answered 18 of the 23 outside targets and correctly rejected the bay on 17. Open **Photos → 60 · Photo survey**. Pick A2 and switch between estimates and targets. Even a cell count that exactly matches the reference can include both misses and wrong assignments.

## What the check establishes

The [plan](survey-protocol.md) fixed the pilot and outcomes before the new reads. Each fresh Codex reader saw one marked image and the app’s `photo-grid-v1` prompt with its check value. The browser normalized the image to 1280 × 720 and the installed server prepared the final guide. Compared with the [original benchmark](paired-protocol.md), image preparation, presentation, instructions and number of images per reader changed together. This study cannot isolate their effects. The standalone HTML draws its marks separately. No paid Responses API call was made.

For a new camera, test the exact workflow with known targets before using its heatmap. Keep unknown counts visible. A withheld answer could hide a real look, and a confident wrong assignment can move a count into a different product.

## Check the numbers

The [choices](survey-choices.json) record each anonymous decision, the local configuration and digests of the inputs and first responses. The [results](survey-results.json) include matrices by camera, shared-answer totals and sorted participant differences without source photographs or personal identifiers. [Reproduction](reproduction.md#photo-survey-and-matched-groups) separates the offline arithmetic check from recomputation with the original annotations.

A different [matched-group experiment](comparison-protocol.md) uses the original 512-image benchmark to measure apparent change between groups whose instructed targets agree exactly. It uses the original benchmark choices, including cases outside this 60-photo pilot.
