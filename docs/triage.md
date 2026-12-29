# What if a reviewer can check just one reach?

**Astra kept 50 useful suggestions in 73 reviews. Ranking by motion alone kept 37 at the same cost in reviews.** One correctly timed gesture was lost when we filtered. The larger problem came before the filter. The camera saw 268 eligible gestures. Only 51 had both phases at the requested times in the strongest suggestion in their clip.

Open **Shopper → Evidence → Find motion → Filter with Astra**. Start on **Strongest**, then choose **Astra says yes**. A person would have 58 fewer sets of pictures to review. Of these, 57 missed the exact timing rule and one met it. **Rank by motion** keeps the same number using only the local scores. The app replays this test with recorded answers. It does not automatically reject a local visit.

A strong movement could be a shopper taking an item out, replacing it, or just passing the display. To test what the motion score buys, we put the [browser picker](edge-browser.md) through **18 more staged recordings** from the same ceiling camera. We left the labels closed until the pictures and independent readings were fixed.

## What counts

- Split 78,948 frames into 166 short clips. Preserve every decoded picture. There were no proposals on 35 clips, one on 64, and multiple proposals on 67. A reviewer offered the strongest in each clip would see 131 sets of pictures.
- Count a hit when the second picture lands inside a labelled reach and the fourth inside **its own withdrawal**, at least two frames from each boundary. Count each gesture at most once. Keep gestures that cross a cut and gestures from clips with no suggestions in the denominator. Here an earlier inspection is optional. The [previous test](shelf-events.md) required one.
- For each strongest selection, ask three independent questions. Do pictures 2 and 4 show both hand phases? What is the shopper doing at the end, given the last picture? What about the very same picture with the four earlier views? Score both ending readings whether or not the hand check passed.
- The ceiling camera cannot tell us the exact row of a first look. Examining a product at the end cannot establish when or where it was picked up. These labels measure visible actions and their timing.

The 18 people contributed their second recordings. Other sessions with these people were already used in development or earlier tests. We used Chrome 159.0.8154.113 and a fixed line 46% down the frame. The [plan](triage-protocol.md) fixed the cases, prompts, answer rules and counts before looking at the new sessions. One reader gets five pictures to check the hand, one gets the last picture alone, and one gets all five to classify the ending. All 393 separate GPT-6.3 Astra sessions in Codex passed the input and reply checks. There were 1,441 picture views, including repeats across assignments. All readings were fixed before opening these action labels.

## Choosing one suggestion

There were 311 labelled reaches. Of the 268 with a qualifying withdrawal, 226 fell entirely within a clip and 99 had a linked earlier inspection. None of the clips failed to decode. The table includes every clip and gesture. A hit requires a single gesture to occupy both requested slots. Extra reviews are proposals without a new hit. A miss here can still contain an action worth seeing.

| Keep | Reviews | Hits | Extra | Hits per review | Of 268 | With opening | Anywhere | Inclusive |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All suggestions | 226 | 85 | 141 | 37.6% | 31.7% | 27 | 109 | 92 |
| First | 131 | 43 | 88 | 32.8% | 16.0% | 11 | 58 | 49 |
| Strongest | 131 | 51 | 80 | 38.9% | 19.0% | 16 | 65 | 55 |
| Last | 131 | 53 | 78 | 40.5% | 19.8% | 21 | 69 | 57 |
| Best with labels | 131 | 66 | 65 | 50.4% | 24.6% | 20 | 76 | 69 |
| Astra says yes | 73 | 50 | 23 | 68.5% | 18.7% | 16 | 59 | 53 |
| Rank by motion | 73 | 37 | 36 | 50.7% | 13.8% | 13 | 45 | 39 |

**With opening** requires picture 1 inside a linked preceding shelf inspection. **Anywhere** accepts both hand phases anywhere in pictures 2–5. **Inclusive** keeps the two slots but drops the safety margin at the action boundaries. No exact hit was duplicated. The automatic picker shortened an outer window on 24 proposals.

First and strongest chose the same set in 90 of 131 clips. They agreed in 26 of the 67 clips with multiple choices. In that subset, first caught 20 gestures, strongest 28 and last 30. Taking all 162 proposals in those clips caught 62. Choosing one with perfect knowledge of the labels could get 43. The last proposal edges out strongest here. The planned comparison is strongest against first. The data do not establish a universal best order.

## What the filter kept

The local selector ranks by the smaller of the two opposing motion peaks. A fresh Astra reader checked the hand positions in each of the 131 strongest proposals. It had to report movement toward the shelf at picture 2 and withdrawal from that reach at picture 4. We kept only yes answers.

| Reply | Sets | Useful | Extra |
| --- | ---: | ---: | ---: |
| yes | 73 | 50 | 23 |
| no | 46 | 1 | 45 |
| unknown | 12 | 0 | 12 |
| invalid | 0 | 0 | 0 |

This met both criteria set in advance. The filter kept **50 of 51 hits (98.0%)**, above the required 90%. It beat the highest 73 local motion scores by 13 hits. The two methods shared 36 hits. Astra alone kept 14. Motion alone kept one. The 73-set allowance was known only after seeing how many yes replies there were. We fixed that ranked comparison across resamples. This makes it a matched diagnostic, with no live threshold implied.

A reviewer would see 73 sets instead of 131, a 44.3% reduction. Getting that list cost 131 five-picture checks by Astra, or 655 picture views. Human time, provider cost and waiting time were not measured. The result supports a prioritized review queue for a further test. For a census, 50 of 268 eligible gestures is poor coverage. Even checking all proposals would have captured 85 using these two cues.

## Does earlier context clarify the last picture?

A separate reader got the same last picture with the earlier four. Of 131 endings, six had no clear reference action under our boundary rule. Both readings of the other 125 had a valid, decisive answer. Each cell below is **last picture only / all five**. Rows are the reference, columns the reply. Inside means the hand remains in the shelf.

| Reference | Count | Product | Shelf | Reach | Inside | Withdraw | Other | Unclear | Invalid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| product | 39 | 37 / 36 | 1 / 0 | 0 / 0 | 0 / 0 | 1 / 3 | 0 / 0 | 0 / 0 | 0 / 0 |
| shelf | 38 | 17 / 12 | 19 / 19 | 0 / 0 | 0 / 0 | 0 / 4 | 2 / 3 | 0 / 0 | 0 / 0 |
| reach | 8 | 1 / 0 | 2 / 1 | 2 / 6 | 2 / 0 | 1 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |
| inside | 7 | 0 / 0 | 0 / 0 | 2 / 0 | 3 / 3 | 2 / 4 | 0 / 0 | 0 / 0 | 0 / 0 |
| withdraw | 9 | 5 / 3 | 0 / 1 | 2 / 0 | 1 / 1 | 1 / 4 | 0 / 0 | 0 / 0 | 0 / 0 |
| other | 24 | 5 / 3 | 3 / 2 | 0 / 0 | 0 / 0 | 1 / 2 | 15 / 17 | 0 / 0 | 0 / 0 |

Adding context increased correct classifications from **77 to 85 of 125**. False reports of a product inspection fell from 28 to 18. Correct product calls also fell from 37 to 36 of 39. In the narrower 77 cases where the reference was a product or shelf inspection, the number correct went from 56 to 55. Twelve shelf inspections still drew a product answer with context. The earlier [handpicked comparison](after.md) used different times, instructions and a different outcome. More views did not consistently help with the inspection distinction here.

## Paired comparisons

For the first two comparisons a unit is one of 268 gestures. For the other two it is one of 125 or 77 scorable final pictures. A gain is a hit unique to the first method named. The last two columns are percentage points. We resampled all clips for each person together, 20,000 times. Every draw had a nonzero denominator.

| Comparison | Gained | Lost | Both | Neither | Difference | 95% interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Strongest minus first | 20 | 12 | 31 | 205 | +3.0 | 0.0 to +6.3 |
| Astra minus motion rank | 14 | 1 | 36 | 217 | +4.9 | +2.0 to +8.2 |
| Five minus one, all clear endings | 15 | 7 | 70 | 33 | +6.4 | −0.8 to +13.0 |
| Five minus one, product or shelf | 4 | 5 | 51 | 17 | −1.3 | −9.3 to +6.0 |

The different denominators matter. Changing from motion ranking to Astra adds **13 hits per 73 reviews**, or **4.9 percentage points across all eligible gestures**. Both say something useful about review effort. Neither tells us how many different shoppers, items or purchases there were. A new camera and different people need their own test.

## How we checked it

Run `python -B -S -m scripts.triage_check` in the project root with Python 3.12. This verifies the [published counts](triage.json), equal review budgets, paired differences, failure accounting and decision rule without the recordings. It cannot check the labels, recreate private replies or resample the individual records.

To reconstruct the inputs with permission for research, follow the [MERL setup](../tools/merl/README.md) in a clean workspace. Use the second recordings for participants 9 through 26 and the publisher's annotations. The [source manifest](../tools/triage/inputs.json) fixes the files. The project needs an environment with OpenCV and SciPy for this step. Use the Chrome build recorded in the report. The app's scanner, the timing of actual decoded frames and the strength of the weaker peak all matter.

```text
python -m tools.triage.cut --prepare
node tools/triage/browser.mjs --prepare
python -m tools.triage.prepare --seal
python -m tools.triage.prepare --prepare
python -m tools.triage.prepare --verify
python -m tools.triage.publish --source-only
```

After remuxing, every decoded frame must match the original. The browser step saves a receipt per clip. The two packet passes each decode the original streams, check each numbered image and compare the randomized order. The last command checks the stored digests without any private responses or annotation lookup. Different Chrome builds or decoder clocks may produce a different selection. Preserve such runs separately.

The private scoring checks use `python -m tools.triage.publish --check` and `python -m tools.triage.recount`. The latter builds a separate table of active frames, matches the suggestions and weights each person's contributions. Neither check can establish that the action labels themselves are correct. Reader replies, transcripts, original movies, frames and per-clip material stay out of the release.

[Plan](triage-protocol.md) · [Grouped data](triage.json) · [MERL Shopping Dataset](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) © 2016 Mitsubishi Electric Research Laboratories. B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [CVPR 2016](https://doi.org/10.1109/CVPR.2016.216).
