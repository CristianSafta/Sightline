# What the two methods could tell about a shelf

**Start with the bay. Treat individual cells as estimates that need checking.** On the same 395 photographs, Astra in Codex correctly distinguished the marked bay from everything outside it 351 times (88.9%). Gaze-LLE did so 316 times (80.0%). Among 226 targets inside the bay, even the stronger method missed the exact cell 96 times.

## Planned comparison

The [protocol](paired-protocol.md) used 512 GOO-Real photographs of 30 participants, two fixed cameras and one six-cell grid. Both methods received an annotated head location. The Codex readers saw a resized image with the grid drawn on it. Gaze-LLE predicted a point that the software mapped to the grid. The comparison covers both workflows, including their different inputs.

| Photographs both answered | Astra correct | Gaze-LLE correct | Difference in percentage points (95% interval) |
| --- | ---: | ---: | ---: |
| Pilot | 34/45 | 30/45 | +8.9 (−5.1 to +24.4) |
| Remaining photographs | 245/350 | 209/350 | +10.3 (+4.5 to +16.0) |
| All, including off-bay targets | 279/395 (70.6%) | 239/395 (60.5%) | +10.1 (+4.4 to +15.9) |
| Only targets inside the bay | 130/226 (57.5%) | 104/226 (46.0%) | +11.5 (+3.6 to +19.7) |

Astra answered 511/512 photographs. Gaze-LLE answered 396/512. Across all 317 on-bay targets, including withheld answers, they delivered 183 and 104 correct cells respectively. A second Codex reader agreed with the first on 51/60 pilot images. Only first readings enter the comparison.

After the pilot, we specified an offline fallback for evaluation. It kept each local answer and used Astra for the other 116 photographs. It added 73 correct answers and 43 errors, including six more false shelf assignments. The result was 312/512 correct. No live routing costs or latency were measured.

## Exploratory checks

**Where counts shift.** Each row below accounts for all 512 photographs. Astra assigned 312 looks to the bay, close to the 317 references. That total hides an undercount of 32 on the left and an overcount of 33 in the middle.

| Source | Left | Middle | Right | Off bay | Unknown |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference | 110 | 140 | 67 | 195 | 0 |
| Astra | 78 | 173 | 61 | 199 | 1 |
| Gaze-LLE | 125 | 82 | 9 | 180 | 116 |
| Local with Astra fallback | 140 | 131 | 35 | 206 | 0 |

Among shared answers, Gaze-LLE identified more exact cells on the left (52 vs 41 of 88). Astra identified more in the middle (66 vs 44 of 102) and on the right (23 vs 8 of 36). Gaze-LLE withheld 31 of the 67 right-column targets.

**False shelf assignments.** Astra assigned a cell on 26/195 off-bay photographs and Gaze-LLE on 34/195. The difference of −4.1 percentage points has a 95% interval from −11.6 to +3.8. The direction reversed across cameras. Astra and Gaze-LLE made 8 and 21 such errors on camera 0 (104 references), then 18 and 13 on camera 1 (91 references).

**Using agreement as a filter.** Accepting only identical answers kept 245/512 photographs (47.9% coverage). Of these, 201 were right (82.0%), including 130 correct off-bay calls. Only 100 agreements named a cell, and 71 matched the target. This filter would deliver a correct cell for just 71/317 on-bay targets.

## Limits and reproduction

Intervals use 10,000 paired participant resamples. The follow-up uses the same participants as the pilot. Exploratory intervals are unadjusted for multiple comparisons. The study uses instructed targets in one staged store. It cannot establish fixation, viewing duration, transfer to other stores or native video API accuracy. The Astra attribution comes from Codex session metadata, without an API receipt.

With the [local benchmark](benchmark.md) cache in place, run `python -m scripts.diagnostics` to rebuild the [counts, intervals and confusion matrices](diagnostics.json) from the frozen first readings. Matrix rows are reference labels and columns are predictions. The JSON expresses rates and differences as fractions. The script checks the source order and frozen decisions without loading photographs.
