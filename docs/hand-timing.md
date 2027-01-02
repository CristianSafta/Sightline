# Mark the reach and keep the opening

**When the hand stays at the shelf, mark when it arrives and when it starts back.** In a simulation using action labels, this gave both a reach and a withdrawal for the same gesture in 545 of 552 edits. Even spacing did so in 302. Supplying two times tells the picker where the action is. A person might choose different frames. We did not measure time saved, operator accuracy, item movement or reader performance.

## Try it in Sightline

1. Open **Shopper → Try a clip** and choose a permitted local clip. If Astra is connected, choose **Review on this device instead**. Keep one gesture. Leave time for a look before the hand moves and an ending where you can inspect the shelf.
2. Choose **Mark a reach**. Scrub to the moment the hand is closest to the shelf. For a pause, choose **Hand pauses**, adjust **Arrives**, then **Starts back**. The preview updates as you move. Use arrow keys to move one sample.
3. Check the five proposed views. The picker keeps the opening and ending. It selects a frame about 0.4 seconds before arrival, one near the middle of the pause, and one about 0.4 seconds after withdrawal starts. Near a cut it uses the available frames. It needs at least six samples for the control to offer an alternative.
4. **Use these pictures** applies the proposal. **Undo timing** brings back the previous five until you change the timing again. **Cancel** and Escape leave the chosen set alone. Adjust the five views individually if needed. Checking a removal requires a clear view of the item itself.

The marks only affect the local draft. The exported Hand ZIP contains pictures 2 to 5 with a question and a packet check. The opening goes into a separate Look ZIP. The database receives neither the marks nor the selected images. Choosing times exposes the operator to later events. Give an independent reader only the opening if that could bias their judgment.

In **Shopper → Evidence → Frame timing**, change the edit around the same gestures. Try longer footage on both sides, then move one or both simulated marks by 300 milliseconds.

## What the simulation measured

We used the same 138 gestures in 28 staged [MERL Shopping](https://www.merl.com/research/highlights/merl-shopping-dataset) recordings as the [original frame test](visit-windows.md). Each of 15 people contributes multiple observations. Adding either 0.5 s or 2.5 s to each end makes four versions per gesture. A view counts only when it is at least two frames inside the corresponding annotation, with no overlapping activity. The hand reader sees only pictures 2–5. A second nearby reach cannot earn a hit for this one.

We chose the 0.4 s spacing on 108 other gestures from first sessions in the training set. We already knew the evaluation scores of the earlier automatic pickers. We [fixed the rules](hand-timing-protocol.md) and [implementation](../ui/handPictures.ts) before testing the timing aid on the 552 edits.

| Padding before and after | Even | Clip middle | One mark | Second mark if paused | Two marks |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.5 s and 0.5 s | 128 | 75 | 97 | 136 | 136 |
| 0.5 s and 2.5 s | 73 | 0 | 97 | 137 | 137 |
| 2.5 s and 0.5 s | 90 | 2 | 97 | 136 | 136 |
| 2.5 s and 2.5 s | 11 | 75 | 97 | 136 | 136 |
| Total out of 552 | 302 | 152 | 388 | 545 | 545 |
| All four edits out of 138 gestures | 0 | 0 | 97 | 136 | 136 |

**Clip middle** puts a mark halfway through the clip, regardless of the hand. **One mark** uses the midpoint between the labelled end of reach and start of withdrawal. Both supply one time. That difference was worth 236 windows in this sample. The two-mark rule uses both annotated times. An operator who knew which gestures included a separate hand-in-shelf phase could supply two marks only on those and get the same number correct. This does not test whether people can reliably make that choice.

| Which gestures? | Edits | Even | One mark | Two marks |
| --- | ---: | ---: | ---: | ---: |
| No annotated pause | 352 | 217 | 348 | 348 |
| Hand stays in the shelf | 200 | 85 | 40 | 197 |
| No nearby gesture | 362 | 223 | 255 | 362 |
| Another gesture in the edit | 190 | 79 | 133 | 183 |

Grouping by pause and by nearby activity gives two separate partitions of the same 552 edits. For a tight cut, a single mark at the shelf actually caught **31 fewer** gestures than evenly spaced pictures. Across the edits with a pause, 157 more showed both directions with two marks. Long pauses make a single central time a poor guide to when the hand entered and left.

### What was in the pictures?

| Moment | Denominator | Even | Clip middle | One mark | Second if paused | Two marks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reach | 552 | 355 | 297 | 400 | 552 | 552 |
| Withdrawal | 552 | 408 | 326 | 388 | 545 | 545 |
| Both directions | 552 | 302 | 152 | 388 | 545 | 545 |
| Earlier inspection in picture 1 | 552 | 464 | 464 | 464 | 464 | 464 |
| Inspection and both directions | 552 | 268 | 128 | 330 | 459 | 459 |
| Both and hand inside | 200 | 47 | 14 | 40 | 197 | 197 |
| Both and a following inspection | 404 | 210 | 86 | 230 | 338 | 338 |

All methods keep the endpoints. They miss the same 88 earlier inspections. The earlier label records shelf inspection without an eye coordinate. A view of a hand moving back from a shelf cannot tell us whether a product came with it.

### Match the same edit across methods

Each row compares with even spacing. The percentage point interval is the middle 95% of 20,000 resamples of whole people, with all recordings and edits kept together. This covers participant variation here. The marks still come from the annotations.

| Alternative | Both | Alternative only | Even only | Neither | Difference in percentage points |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clip middle | 76 | 76 | 226 | 174 | −27.2 [−31.4, −22.6] |
| One mark | 240 | 148 | 62 | 102 | +15.6 [7.7, 22.7] |
| Second if paused | 300 | 245 | 2 | 5 | +44.0 [39.7, 48.4] |
| Two marks | 300 | 245 | 2 | 5 | +44.0 [39.7, 48.4] |

## How sensitive is it to a mistimed mark?

Add a timing offset before snapping to the nearest sampled picture. Early means negative. If the second time lands before arrival, use the arrival time twice. Each cell is the number of edits out of 552 that still show both directions.

| Arrival ↓ · Start back → | −300 ms | −200 ms | On time | +200 ms | +300 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| −300 ms | 540 | 544 | 533 | 500 | 477 |
| −200 ms | 546 | 548 | 541 | 509 | 499 |
| On time | 548 | 548 | 545 | 529 | 524 |
| +200 ms | 552 | 552 | 549 | 532 | 532 |
| +300 ms | 548 | 548 | 548 | 536 | 532 |
| **Single mark shifted once** | 239 | 353 | 388 | 359 | 309 |

The same **509** edits worked for all nine combinations through ±200 ms. **473** worked for every one of the 25 combinations. With a single mark the corresponding numbers were 348 and 235. Some errors happen to improve the count. No row establishes an error distribution or a better offset for a future operator.

## Check what the browser actually decodes

A follow-up used the [application’s clock](../ui/trackVideo.ts). The fixed study grid divides a clip into nearly equal intervals. The browser seeks every 1/12 s, then separately requests the last frame. Which frame it gets depends on the decoder.

We made a silent H.264 counter with 30 frames per second at each of the 202 distinct durations. These artificial 160 × 96 videos carry a frame number in their pixels. A second read of the selected samples verified all 1,010 evenly spaced review pictures per pass. Both offline Chrome passes returned the same 16,591 sample times. For every extracted PNG the decoded counter matched the reported time within 1.1 microseconds.

The browser returned a different sample grid for 424 of the 552 edits. We mapped those times back to the annotations and reran the same selection and scoring rules. These are exploratory results on the same actions. They test timestamps on the artificial videos. Compression, camera exposure and human judgment remain untested here.

| Both directions | Common study grid | Measured Chrome grid | Gained | Lost |
| --- | ---: | ---: | ---: | ---: |
| Even spacing | 302 | 303 | 1 | 0 |
| Clip middle | 152 | 150 | 2 | 4 |
| One mark | 388 | 388 | 0 | 0 |
| Second if paused | 545 | 548 | 3 | 0 |
| Two marks | 545 | 548 | 3 | 0 |

On the browser grid the two-mark results survived all nine inner shifts on 516 edits and all 25 shifts on 484.

## Recheck

Run `python -B -S -m scripts.hand_check` with standard Python. It checks the [timing aggregates](hand-timing.json), [browser replay](hand-clock.json), original controls, digest pins, paired counts, partitions and timing grid. Recomputing outcomes and participant intervals requires the private source labels.

Use a separate copy and the [MERL research setup](../tools/merl/README.md). Only the original label ZIP is needed here. From the project root run these commands with the locked app dependencies, SciPy 1.16.3, Node 24, Playwright and Chrome. Use a new private folder for each clock run. The generated clips have only numbers encoded as light and dark blocks.

~~~powershell
python -m tools.merl.hand_timing
python -m tools.merl.hand_clock
node tools/merl/hand_clock.mjs .local/merl/hand-clock 1
node tools/merl/hand_clock.mjs .local/merl/hand-clock 2
python -m tools.merl.clock_score
~~~

[MERL Shopping Dataset](https://www.merl.com/research/highlights/merl-shopping-dataset) © 2016 Mitsubishi Electric Research Laboratories. [Research and education terms](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt). B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016. The study distributes only aggregate results.
