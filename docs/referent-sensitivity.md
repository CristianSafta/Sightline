# Which answers changed in the photographs?

**All three gains with examples came from resolving uncertainty.** Close gave 69 definite answers. Examples kept all 69 and correctly answered the three remaining questions. The target in each was the object farther right in the image, labelled A twice and B once. All three came from the narrowest front view across two settings.

These checks are exploratory. We chose them after seeing the [registered results](referent.json). They use the same 72 photographs of one actor and add no independent trials.

## Order the answers by image position

For each eye pair, read the answer for the left target first, then the right target, holding the head instruction fixed. For a head pair, change the head instruction from left to right while holding the eye target fixed. L and R refer to the two objects in the image. U means unresolved. Each presentation contributes 36 pairs per column.

| Presentation | Eye pairs | Head pairs |
| --- | --- | --- |
| Photo | 30 LR, 4 LL, 2 RR | 17 LL, 15 RR, 3 LR, 1 RL |
| Close | 33 LR, 3 LU | 18 LL, 16 RR, 1 UU, 1 RU |
| Examples | 36 LR | 18 LL, 18 RR |

## Could a coarse direction explain the choices?

In every oblique view, both objects projected to the same side of the annotated face center. A left or right direction alone cannot distinguish those objects. In the front view the objects straddled the center. This split coincides exactly with camera view.

| Eye pairs solved | Pairs | Photo | Close | Examples |
| --- | ---: | ---: | ---: | ---: |
| Both objects on one side | 24 | 20 | 24 | 24 |
| Objects on opposite sides | 12 | 10 | 9 | 12 |
| Face box center shifted at most 2 px | 21 | 17 | 19 | 21 |
| Face box center shifted over 2 px | 15 | 13 | 14 | 15 |

The last two rows regroup the same pairs by Euclidean distance between annotated box centers in the 448 × 448 originals. Shifts reached 22.77 px. Annotation differences can contribute, and even coincident centers can hide pose changes. The 2 px threshold was chosen after inspection.

Each setting used one square crop for all six pictures. The nominal 8 px margin came from adding 16 px to the longer enclosing dimension. Integer placement left a margin below 8 px in eight of 18 settings. The smallest was 7.352 px. Every annotated box fit.

## Could simple image matching solve the pairs?

For each query, choose the natural example with the lower mean absolute grayscale pixel difference. Count ties as unresolved. We tried the original fixed crop, a bicubic 8 × 8 thumbnail and the outer border alone (one quarter of the crop width, rounded down).

All three versions answered 72/72, matched the eye target 35 times and the head instruction 55 times. They solved **0/36 eye pairs** and followed both changing head instructions in 20/36 head pairs. This rules out these particular matching rules as explanations for the observed answers. Other visual cues remain possible.

## Reproduce the counts

Place `train-00000-of-00001.parquet` and `stimuli_1766691418.csv` from the [pinned sources](referent-protocol.md#reference-and-sampling) in one directory. From the project root with the `bench` dependencies installed, run

```sh
python -m tools.referent.sensitivity --source /path/to/stimuli
```

The [script](../tools/referent/sensitivity.py) checks source hashes, rebuilds the sample and scores the saved answers. It compares [aggregate counts](referent-sensitivity.json) with the checked-in file. It makes no model calls and saves no images.
