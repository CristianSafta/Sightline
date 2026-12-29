# Does Astra recover the order of shelf looks?

The row is a better starting point than an individual product. On 370 pairs of labelled on-display samples, GPT-6.3 Astra got **both rows right on 265**. It got both cells right on 124. Each “cell” is a region of a two-by-three grid, potentially containing many products.

We reused the [earlier readings](transfer-results.md) on [Retail Gaze](https://www.kaggle.com/datasets/dulanim/retailgaze/versions/1) from [Senarath et al.](https://doi.org/10.1109/DASA54658.2022.9765224). This is a secondary analysis, with no new model decisions. The 11 participants were following instructions. The 42 camera sequences have 16 retained pictures each. Their 630 neighboring pairs overlap. 505 have both reference points, 370 have both inside the marked display, and 225 of those change cell. A change of row occurs in 146 pairs.

| Both targets must match in order | Astra | Local tracker + Gaze-LLE |
| --- | ---: | ---: |
| Two shelf answers supplied | 340 / 370 | 198 / 370 |
| Correct rows | 265 / 370 | 146 / 370 |
| Correct cells | 124 / 370 | 46 / 370 |
| Correct row switches | 91 / 146 | 37 / 146 |
| Correct cell switches | 76 / 225 | 14 / 225 |
| Correct row pair when both methods name two cells | 150 / 184 | 137 / 184 |
| Correct cell pair on that same subset | 70 / 184 | 41 / 184 |

A large part of the raw gap comes from how often each reader names two shelf targets. On shared answers the row difference shrinks to 7.1 percentage points. A descriptive 95% interval from 20,000 resamples of whole participants spans −0.9 to +17.2 points. This sample cannot settle the row ranking.

## Hold the heatmap fixed

Within each sequence, redistribute the reader’s shelf cell labels randomly among the positions where it named a shelf cell. Keep every off-display and withheld position fixed. This preserves the original six counts exactly, including all predictions on positions without a reference. Under a uniform shuffle without replacement, the chance of naming a particular ordered change from cell a to b equals the count of a times the count of b divided by n(n−1), where n is that sequence’s number of shelf answers. If either answer lies outside the eligible positions, the chance is zero.

Summed over the 225 labelled cell changes, this gives a mean of **9.98 correct ordered switches** for Astra after shuffling, compared with 76 observed. For the local method the mean is 6.17 compared with 14 observed. The interactive shuffle illustrates this distinction. It is a control for lost order, with no comparison against a trained temporal model.

## How the result can mislead

- Asking only whether the cell changed gives Astra 226 correct decisions out of 370. Always guessing change gives 225.
- Of Astra’s 308 claimed cell changes, 34 lack at least one reference, 38 involve a reference outside the display, 72 are unchanged in the labels, and 164 coincide with an actual change. Only 76 name both cells correctly.
- A change followed by a return to the same cell occurred in 34 labelled triples. Astra got all three cells right five times. The local method did so zero times. This is weak evidence for tracking repeated looks at the same product.
- Of 145 pairs with the same cell at both endpoints, 50 contain a different target in the intervening labels. Another 2 have incomplete intervening evidence. Elapsed viewing time cannot be established from these positions.

Open **Shopper → Evidence** to select individual pairs. [Sequence data](attention-order.json) use digits 1–6 for A1–A3 and B1–B3, x for outside, ? for withheld and a dash for missing references. The extra field `between` uses ! for an intervening change, = for consistent labels, ? for missing evidence and a dot for inapplicable pairs. No source images, participant identities or original timestamps are included.

Run `python -m scripts.attention_order` to check every public count against the traces and earlier raw Astra choices. The optional `--from-cache` path reconstructs target, intervening label and local predictions from the [private evaluation cache](reproduction.md) and recomputes person-level intervals.
