# Five pictures starting from a whole recording

**The simple shelf line kept all three phases for 72 of 138 gestures.** A trained reach detector paired with itself running backwards captured 82. The extra ten came with 354 more suggestions to inspect. Neither result includes the cost of identifying the item in the pictures. The [browser run](edge-browser.md) on short clips is the closer match to the shipped picker.

We tested 64.26 minutes of footage including the quiet periods. Fifteen people contributed 28 recordings of one staged retail shelf. The 115,662 frames include 425 labelled reaches. Of those, 239 lacked a preceding shelf inspection, 10 lacked the specified withdrawal, 37 failed an interval constraint and one chain took too long. We kept every remaining gesture in the denominator. A shelf inspection label says nothing about where within the shelf the eyes pointed.

## Results and cost

Every suggestion delivers five pictures. Each forward cue gets at most one labelled reach. **Extra** counts cues outside a reach or duplicating a reach. **Minutes** adds the span of each set, counting overlapping time again. A reviewer could spend more or less time per set. The first three picture scores use the same 138 eligible gestures.

- **Both** means that pictures 2–5 show both the approach and the withdrawal of the same gesture.
- **All three** additionally requires picture 1 to show the preceding inspection. This is the primary measure.
- **Strict** places the three phases in pictures 1, 2 and 4.
- **Five** asks for a hand pause and a subsequent inspection as well, in that order. Only 38 gestures have all those annotations. A picture needs two frames of margin and no competing label.

| Strategy | Offered | Matched of 425 | Extra | Minutes | Both | All three | Strict | Five of 38 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| One second | 775 | 362 | 413 | 38.8 | 96 | 79 | 52 | 0 |
| Training delay | 775 | 362 | 413 | 44.3 | 102 | 84 | 62 | 0 |
| Reverse pass | 775 | 362 | 413 | 42.9 | 100 | 82 | 66 | 8 |
| Withdrawal fit | 775 | 362 | 413 | 41.9 | 94 | 76 | 54 | 4 |
| Even spacing | 775 | 362 | 413 | 42.9 | 101 | 83 | 66 | 6 |
| Earlier opening | 775 | 362 | 413 | 62.3 | 100 | 85 | 72 | 12 |
| Later closing | 775 | 362 | 413 | 62.3 | 95 | 75 | 66 | 10 |
| Both extended | 775 | 362 | 413 | 81.6 | 95 | 81 | 72 | 14 |
| Published model | 426 | 323 | 103 | 28.2 | 94 | 51 | 45 | 7 |
| Line 36% | 277 | 212 | 65 | 19.9 | 64 | 50 | 45 | 5 |
| Line 41% | 366 | 246 | 120 | 25.2 | 82 | 71 | 66 | 9 |
| Line 46% | 421 | 254 | 167 | 28.3 | 87 | 72 | 69 | 11 |
| Line 51% | 467 | 236 | 231 | 31.1 | 82 | 72 | 66 | 11 |
| Line 56% | 497 | 235 | 262 | 32.9 | 79 | 69 | 61 | 9 |

The eight methods starting from the same detector matched 362 reaches (5.63 per minute). Of these 344 fell within the first second, 18 later. There were 394 inactive and 19 duplicate cues (6.43 extra per minute). The forward, reverse and withdrawal passes skipped 3, 9 and 1 triggers at their caps. A proposal can use later frames. Timely frame placement here cannot establish processing latency.

**The reverse pass adds little to the primary score.** Both it and the one-second comparison got 75 gestures, only Reverse got seven, only One second got four, and both missed 52. The difference was +2.17 percentage points. The paired 95% participant bootstrap interval was −2.92 to +8.89. A 43-frame delay from the training data captured two more than Reverse (difference +1.45 points, interval −7.26 to +8.28). No gesture showed all five ordered roles with that delay. Of 775 forward cues, 242 had no qualifying reverse match. Of 121 matched eligible reaches, 23 needed fallback and 14 of those succeeded. The direct withdrawal model used fallback on 305 cues.

Even letting the annotations choose the fourth slot for each event within the same pairing limits, the ceiling with the original opening and end rules was 94 of 138. Only 121 gestures received a matching cue and only 99 got a qualifying first picture. Extending the opening to 2.5 seconds captured 85 complete gestures. Another hand action intersected 20 eligible proposals compared with nine under Reverse. Extending both ends caught 14 of the 38 five-role cases at the cost of playing back over 81 minutes, including overlaps.

**The line is an aid for choosing pictures.** The 46% setting had 254 distinct matches (3.95 per minute), 235 in the first second, and 167 extra (2.60 per minute, all inactive). It gained 12 complete sets over Reverse and lost 22 (−7.25 points, interval −15.32 to +1.61). A line at 41% kept 71 complete gestures on 366 proposals. A different position can cover different actions even with the same count. Keep the line visible and review the pictures. We used the setting from development, without picking the best test placement.

**The published model has a different strength.** It matched 323 reaches (5.03 per minute) with 103 extras (1.60 per minute). It matched 208 within a second. It captured both directions 94 times and both plus a later inspection in 58 of the 101 possible cases. It caught the preceding inspection less often. Our postprocessing of its saved outputs and the [clock check](../tools/merl/MAPPING.md) produced 9,460 usable chunks. Two recordings had longer tails outside those outputs. Excluding them gives 47 complete sets in 129 gestures from 390 suggestions. Published average precision addresses a different task.

## How sensitive is the result?

| Method | −3 frames | As selected | +3 frames | With pause of 50 | With later inspection of 101 | Both without a pause of 88 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One second | 83 | 79 | 59 | 19 | 22 | 73 |
| Training delay | 90 | 84 | 65 | 21 | 38 | 74 |
| Reverse pass | 90 | 82 | 61 | 22 | 43 | 70 |
| Published model | 66 | 51 | 35 | 24 | 58 | 66 |
| Line 46% | 80 | 72 | 60 | 23 | 42 | 61 |

The first columns move every picture together by 100 ms and hold the original match fixed. The last three ask for both hand directions and the indicated optional role on the original clock. On the four short reaches Reverse and Line 46% each caught both directions twice. The two proposed hand times can belong to different gestures. The proposed return fell inside another withdrawal once with Reverse and twice with the line. One edge proposal at 56% needed boundary repair. See the [grouped results](shelf-events.json) for all variants, including secondary paired contrasts.

## Reproduce

The [protocol](shelf-events-protocol.md) fixed the cuts before scoring. We had previously used these recordings to study other outcomes. Two complete decodes and predictions returned the same digest, `d6189c969dfc96c52c8dba72af2bbe611a7a624459587ed7d5e86144eaa2746f`. The public test `python -B -S -m scripts.events_check` checks file and protocol digests, workloads, subgroup denominators and paired tables for both studies. It cannot reconstruct choices and intervals from individual participants.

For a research replay use the [MERL preparation instructions](../tools/merl/README.md), including the 28 test videos, labels, original development sessions and trained local trigger plus [published predictions](../tools/merl/MAPPING.md). Install the pinned project dependencies with SciPy 1.16.3 and the JavaScript dependencies. Run from the root.

```text
python -m tools.shelf_events.train --prepare
python -m tools.shelf_events.predict --prepare
python -m tools.shelf_events.predict
python -m tools.shelf_events.score --publish
```

The commands compare with frozen files and refuse different outputs. All footage, model weights and individual records stay outside the package. [MERL Shopping Dataset](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) © 2016 Mitsubishi Electric Research Laboratories. Singh et al., [CVPR 2016](https://doi.org/10.1109/CVPR.2016.216).
