# Do five pictures show both the reach and the withdrawal?

**For a reach and withdrawal, trim close to the gesture and start with even spacing.** It showed both directions in 128 of 138 tightly clipped gestures. Adding two more seconds on each side cut that to 11 of the same 138. Pooled over all four edits, even spacing covered 302 of 552 windows, the most of the three selectors. None of the three methods reliably survived changes in how a clip was cut.

We simulated a reviewer trimming one gesture using its annotated start and end. Three selectors each proposed five pictures without access to those annotations. Picture 1 is reserved for the shopper’s apparent first look. We scored whether pictures 2–5 included **both directions of the same hand activity**. Each marked frame had to be at least two frames inside the reference boundary and free of overlapping annotations. A picture of a different reach in the same clip cannot count.

## Changing where a clip starts and stops

We shifted the edit around each of 138 annotated gestures in overhead MERL Shopping footage. Short means 0.5 seconds of extra footage and long means 2.5 seconds. Each gesture contributes all four edits, giving 552 windows from 28 recordings of 15 people. The grid column is the best possible count with any five of the same decoded samples, chosen with the help of annotations.

| Lead-in and tail | Even spacing | Motion | Appearance | Grid |
| --- | ---: | ---: | ---: | ---: |
| Short and short | 128 / 138 | 53 / 138 | 71 / 138 | 138 / 138 |
| Short and long | 73 / 138 | 41 / 138 | 53 / 138 | 138 / 138 |
| Long and short | 90 / 138 | 16 / 138 | 5 / 138 | 138 / 138 |
| Long and long | 11 / 138 | 14 / 138 | 13 / 138 | 138 / 138 |
| **All edits pooled** | 302 / 552 | 124 / 552 | 142 / 552 | 552 / 552 |
| Gestures covered in all four edits | 0 / 138 | 6 / 138 | 4 / 138 | 138 / 138 |
| No neighbouring gesture | 223 / 362 | 96 / 362 | 114 / 362 | 362 / 362 |
| Overlaps another gesture | 79 / 190 | 28 / 190 | 28 / 190 | 190 / 190 |

A neighbour is a separate reach, withdrawal or hand-in-shelf interval intersecting the clip. This split is descriptive. Long edits can both introduce a neighbour and make the target a smaller part of the clip. No windows needed clipping at recording boundaries. Two generated low-motion warnings. We kept every selected window, including fallback selections.

## What else had a chance to be seen?

| Required annotations | Even spacing | Motion | Appearance | Grid |
| --- | ---: | ---: | ---: | ---: |
| Reach | 355 / 552 | 351 / 552 | 313 / 552 | 552 / 552 |
| Withdrawal | 408 / 552 | 223 / 552 | 239 / 552 | 552 / 552 |
| Prior shelf inspection in picture 1 | 464 / 552 | 409 / 552 | 464 / 552 | 552 / 552 |
| Prior inspection and both directions | 268 / 552 | 92 / 552 | 137 / 552 | 552 / 552 |
| Both directions and a hand in the shelf | 47 / 200 | 20 / 200 | 16 / 200 | 200 / 200 |
| Both directions and a following inspection | 210 / 404 | 94 / 404 | 107 / 404 | 404 / 404 |

The last two rows include only gestures with that additional annotation. A short clip can miss the next inspection entirely. Each grid count is a separate maximum. Shelf inspection gives no eye coordinate, and a reach followed by withdrawal gives no proof that the shopper picked up anything or put it back.

In the tightly trimmed windows even spacing also showed the preceding shelf inspection in all 138 cases. The extra hand-in-shelf view appeared alongside both directions in only 36 of the 50 gestures with that phase. Keeping both directions does not guarantee an informative middle picture.

The [motion method](moment-selection.md) chooses times using movement in the scene. The [appearance method](visit-timing.md) keeps views representative of nearby moments. A sustained pose can be useful in a scripted demonstration, yet miss the motion scored here. Inspect the proposed pictures, move a slider to recover missing evidence and keep the answer unresolved if the necessary view is absent.

## Matched edits

| First method versus second | Both | First only | Second only | Neither | Change in percentage points (95% interval) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Appearance versus even | 109 | 33 | 193 | 217 | -29.0 (-35.3 to -22.3) |
| Appearance versus motion | 58 | 84 | 66 | 344 | +3.3 (-2.7 to +10.0) |
| Motion versus even | 88 | 36 | 214 | 214 | -32.2 (-36.8 to -27.3) |

We resampled whole people 20,000 times, retaining all their clips and methods together. The intervals describe variation across participants in one staged setting. Four edits of one gesture are dependent. These figures measure available evidence for a reader, separate from model accuracy or automatic detection of untrimmed visits.

## Reproduce

The [frozen procedure](visit-windows-protocol.md) uses the 28 publisher test recordings. We started with 425 reach annotations. We excluded 239 without an immediately preceding shelf inspection, another 10 without the specified withdrawal and 37 with an overlap or long gap. Of 139 linked gestures, one exceeded the length budget. Other studies in the project used these recordings for different questions.

- Run `python -m scripts.windows_check` to verify the [aggregate tables and digests](visit-windows.json). Run `python -m pytest -q tests/test_visit_windows.py` for synthetic timing and accounting checks.
- For a full private replay, follow the [research setup](../tools/merl/README.md), install locked Node dependencies using `pnpm install --frozen-lockfile` and provide the original labels and all publisher test MP4s under `.local/merl`. Run `python -m tools.merl.windows`. One OpenCV decoder passes 320 × 237 RGBA pictures at approximately 12 Hz and relative times to the app’s selector functions in Node. Browser decoding may differ. Individual records remain under `.local/merl/windows`. Keep them private.

[MERL Shopping Dataset](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) © 2016 Mitsubishi Electric Research Laboratories. B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
