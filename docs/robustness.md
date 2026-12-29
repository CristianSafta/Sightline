# How much do the conclusions depend on who answered?

**Astra's overall exact accuracy stayed higher when each participant counted equally. The outside-bay finding is less certain.** Seven people contributed to the Retail Gaze detector comparison outside the bay. One accounted for six of the eleven extra false shelf calls from Astra.

We chose these descriptive checks after seeing the [GOO-Real photographs](findings.md) and [Retail Gaze sequences](transfer-results.md). They use published counts from the same studies. The original comparisons stand. All differences below subtract the local workflow from Astra in Codex.

## One vote per answer or per person

The original comparison pools the samples both methods answered. A person with ten shared answers carries ten times the weight of someone with one. The second calculation finds each person's difference in exact accuracy and averages those differences equally over people with at least one shared answer in that row. This changes the question from performance on a typical shared sample to performance for a typical contributing participant.

| Shared answers | People | Samples | Pooled difference | Equal weight per person (95% interval) | Pooled range after omitting one person |
| --- | ---: | ---: | ---: | ---: | ---: |
| GOO-Real, all | 30 | 395 | +10.1 | +9.1 (+3.3 to +14.9) | +8.5 to +11.2 |
| GOO-Real, on bay | 30 | 226 | +11.5 | +9.2 (−3.4 to +21.1) | +9.9 to +13.2 |
| Retail Gaze, optical flow | 9 | 117 | +7.7 | +4.3 (−8.9 to +16.8) | 0.0 to +16.7 |
| Retail Gaze, detector | 11 | 402 | +13.2 | +19.8 (+8.3 to +33.8) | +10.7 to +16.6 |
| Detector, on bay | 11 | 351 | +18.2 | +24.4 (+11.6 to +38.8) | +15.7 to +22.9 |
| Detector, outside bay | 7 | 51 | −21.6 | −19.5 (−32.9 to −4.5) | −26.7 to −13.2 |

Differences are in percentage points. The intervals use the middle 95% of 10,000 bootstrap means from resampling contributing people with replacement. The last column drops each contributor once and reports the smallest and largest remaining pooled differences. On GOO-Real's on-bay targets, the equal-person interval includes zero. Neither weighting addresses selection from abstention or variation across stores.

## Seven people supplied the outside comparison

The detector workflow got more outside calls right for five people, Astra for one, with one tie. Removing the largest contributor's 13 answers leaves **23 correct for Astra and 28 for the detector on 38 shared answers**. The direction holds, but the gap falls from eleven calls to five.

As a check on the small sample, imagine swapping the two methods' scores independently for each person. This assumes the method labels are exchangeable within each person under a hypothesis of no difference. The tie has no effect. Of the 64 swap patterns for the other six, eight produce a gap of at least eleven hits in either direction. The methods were never randomly assigned. Treat the reversal as a reason to collect more outside targets.

## What could the 93 missing labels change?

Suppose all 672 sampled moments could be assigned one valid reference cell or an outside label. Keep predictions and abstentions fixed. On the 93 unlabelled samples, Astra answered 87 and the detector answered 34. At least 28 and at most 34 were shared. These limits follow from the [prediction totals](sequence-diagnostics.json) alone.

- **Exact hits across all opportunities** could total 320–407 for Astra and 173–207 for the detector. The lower limits count the observed hits. The upper limits assume every answer on an unlabelled sample was correct.
- **Exact accuracy on shared answers** currently favours Astra by 53 hits on 402 samples. Even if 34 additional shared answers all favoured the detector, Astra would retain 19 extra hits on 436 samples (+4.4 points). The opposite extreme gives +20.0 points.
- **Outside targets on shared answers** could range from 30 more correct calls for the detector to four more for Astra. A new outside target can favour Astra only when Astra called outside and the detector called a cell. At most 15 such pairs are possible. The opposite pairing can occur at most 19 times.
- **False shelf calls across all opportunities** would still be higher for Astra. The observed excess is 29 calls. Among unlabelled samples the detector assigned 15 cells and Astra assigned 32. The resulting excess is bounded by 14 and 61 calls. This count includes cases where the other method abstained.

These are conservative arithmetic bounds. They assign no missing labels and describe no sampling uncertainty. Some frames may lack a meaningful target altogether.

## Did the shelf totals improve consistently?

Across the 41 sessions with labels, Astra's mean absolute error in cell shares was lower than the detector's in 30, equal in three and higher in eight. Replacing optical flow with the detector reduced the error in 20 sessions, left it unchanged in eleven and increased it in ten. Each comparison uses the same six cells and denominator within a session. Several sessions came from the same participant.

Run `python -m scripts.robustness` from the project root with NumPy installed to check the [saved results](robustness.json). The [calculation](../scripts/robustness.py) reads [grouped counts](paired-counts.json) and aggregate study reports. The JSON records rates as fractions. No photographs, inference or network access are needed.
