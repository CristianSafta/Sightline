# Two frames caught the movement. Five answered more questions.

For a known moment when a hand moves into or out of a shelf, keep pictures on either side. In 30 selected reaches and withdrawals from the [MERL Shopping Dataset](https://www.merl.com/research/highlights/merl-shopping-dataset), GPT-6.3 Astra identified the direction 17 times from a still, 30 from two endpoints and 28 from five frames. Turn the question around and **30 of the 33 direction calls from two frames matched**. Two other hands were already inside the shelf and one person was inspecting the shelf.

The operator’s question matters. One photo already caught 42 of 45 hand interactions and raised no hand calls on the 42 other examples. Two frames helped with direction, but lost ground elsewhere. A time-stamped shelf change needs its own evidence. [Try the return controls](can.md) for an example of what the camera can miss.

## What changed on new participants?

We fixed the [follow-up design](action-test-protocol.md) after a [six-person validation pilot](actions.md). These 15 people were in the publisher’s test split. Each contributed at most one midpoint per action. We obtained 87 of 90 planned moments. Three people lacked an eligible product inspection. The overhead camera and setting were unchanged. Prior training exposure of the reader is unknown.

| Same 87 moments | Right | Wrong | Unknown | Mean class recall | Answered | Right when answered | Images | Requests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Centre still | 53 | 28 | 6 | 61.7% | 93.1% | 65.4% | 87 | 87 |
| Two endpoints | 62 | 16 | 9 | 71.7% | 89.7% | 79.5% | 174 | 87 |
| Five frames | 65 | 16 | 6 | 75.0% | 93.1% | 80.2% | 435 | 87 |
| Still first, replay | 65 | 16 | 6 | 75.0% | 93.1% | 80.2% | 171 | 129 |

Astra saw the centre, the two images at ±8 frames, or five observations spaced four frames apart at 30 fps. The window spans 0.533 seconds. Two frames omit the centre. Five add the centre and two intermediate observations. Every one of the 261 primary presentations had a separate context in Codex and one valid first answer. The replay uses the endpoints answer whenever the still identified a hand phase. We chose that rule before the test and reused 42 replies. Images and requests measure the workload. API latency, billing and automatic event selection were outside the study.

## What did motion buy?

| Reference | Eligible runs | Median frames | Tested | Still right | Two right | Five right | Replay right |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reach | 211 | 36 | 15 | 7 | 15 | 14 | 15 |
| Withdraw | 201 | 40 | 15 | 10 | 15 | 14 | 13 |
| Hand inside | 69 | 58 | 15 | 11 | 12 | 12 | 12 |
| Inspect product | 66 | 95.5 | 12 | 10 | 10 | 10 | 10 |
| Inspect shelf | 114 | 105 | 15 | 9 | 7 | 9 | 9 |
| Between labels | 19 | 351 | 15 | 6 | 3 | 6 | 6 |

All 21 unknowns in the three primary conditions occurred between labelled actions. We treated these gaps as the sixth label, Other. A gap can contain visible activity. The three conditions called a shelf inspection a product inspection five, five and four times respectively. The replay did so five times. None made the reverse error. A statement that a person examined a specific product would require additional evidence.

| Broader questions | Still | Two | Five | Replay |
| --- | ---: | ---: | ---: | ---: |
| Any hand activity found out of 45 | 42 | 44 | 43 | 42 |
| False hand calls among 42 other moments | 0 | 1 | 1 | 0 |
| Right after merging hand phases, out of 87 | 67 | 64 | 68 | 67 |
| Exact direction among 30 movements | 17 | 30 | 28 | 28 |
| Other exact labels among the remaining 57 | 36 | 32 | 37 | 37 |

### Was a pair close enough to five?

The primary estimate favours five frames by **3.45 percentage points**. The upper end of the interval exceeds the five-point margin fixed in advance. We cannot establish that two frames preserve enough of the five-frame score. Five recovered three gaps and two shelf inspections and lost one reach and one withdrawal.

| First → second | Gained | Lost | Both right | Both missed | People up / tied / down | Change in points | 95% interval |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| Two → five | 5 | 2 | 60 | 20 | 4 / 10 / 1 | +3.45 | −1.15 to +8.14 |
| Still → five | 19 | 7 | 46 | 15 | 9 / 5 / 1 | +13.79 | +4.71 to +23.26 |
| Still → two | 17 | 8 | 45 | 17 | 8 / 5 / 2 | +10.34 | +1.12 to +19.54 |
| Replay → five | 7 | 7 | 58 | 15 | 4 / 7 / 4 | 0.00 | −6.82 to +5.88 |

Intervals resampled people 20,000 times with all their observations. They describe variation across this group. The replay tied five on the total and disagreed on which examples were right. Compared with two frames throughout, it saved three images at the expense of 42 additional requests. This is weak evidence for a two-stage system if requests are the limiting resource.

## Comparison with simpler and specialist methods

A local Lucas–Kanade control was given an easier job. On just the 30 known movements, it had to name the direction. With endpoints it matched 5, missed 1 and withheld 24. On five frames it matched 12, missed 2 and withheld 16. Each abstention followed too few surviving tracks. This particular motion heuristic is a weak comparator. The [fixed-camera product tracker](can.md) shows how much easier motion can become when the target itself is known.

For the published [Singh et al. model](https://doi.org/10.1109/CVPR.2016.216), we checked the class order using only the release’s own score and detection files. [How the class mapping was established](../tools/merl/MAPPING.md). The release stores chunk scores at a different time resolution. The mapping to our source frames could vary with conversion and rounding. This is an exploratory comparison with a trained model that can use much broader context.

| Timing check | Instants | Trained model | Still | Two | Five | Replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Same chunk under all eight timing maps | 53 | 45 | 35 | 38 | 39 | 41 |
| Also exclude a recording with an unlisted tail | 49 | 42 | 33 | 35 | 36 | 38 |

The first row is the subset specified in advance. The second is an extra sensitivity check. Of 34 moments with different chunk assignments, 11 also changed the predicted action. One recording ends at least 125 source frames after the last plausible thumbnail. It contributes six moments, two of which already had different assignments. The extra length warrants caution and does not prove drift. Across all 87 moments the trained model matched 68 to 73 under the eight individual maps. The study uses a selected set of instants and measures a different quantity from the paper’s full-stream detection results.

## Limits and reproduction

We chose one run of at least 21 consecutive frames with a single label per person and class, using a fixed hash rule. Only internal gaps qualified for Other. This design excludes most gaps and feeds readers known moments near the middle of a sustained action. Two of the methods can see the future. It cannot tell us how many events a live camera would miss or how often an operator would get an unnecessary alert.

Open **Actions → Movement** to inspect the two-way error tables and comparisons. The [group counts](action-test.json) include all four confusion tables. Run `python -m scripts.action_check` to verify them. The [research instructions](../tools/merl/README.md) describe a private re-run using the publisher’s original files. Only aggregates ship with Sightline.

MERL Shopping Dataset © 2016 Mitsubishi Electric Research Laboratories. [Publisher and research terms](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt). Please cite B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
