# Can Astra tell a reach from a withdrawal?

This is the validation pilot. See the [87-moment follow-up on 15 different people](action-test.md) for the fixed test of one, two and five frames.

**A short sequence helped most with movement direction.** On 36 selected instants from six people, Astra identified the labelled activity 14 times from a still and 26 times from five frames. The additional frames recovered twelve correct answers. Eight of those gains were reaches or withdrawals. All fourteen answers that were right from the still were also right with the sequence.

A practical consequence is to retain a small amount of ordered visual context when the question involves movement. A single photo can support a statement about a visible object. It does not establish how the object got there.

**When is one picture enough?** In an exploratory regrouping after the trial, we merged reach, withdraw and hand inside into a single hand-at-shelf class. A still caught 17 of 18 such moments with one false call among the other 18. Five frames caught 18 of 18 with no false calls. Overall four-class accuracy rose only from 26/36 to 29/36. Nine of the original twelve gains disappear once hand direction and phase no longer matter. Test a cheap first pass for hand activity, then spend additional frames on resolving the movement.

## Same moments, different evidence

| Reference action | One photo correct | Five frames correct |
| --- | ---: | ---: |
| Hand approaching the shelf | 1 / 6 | 4 / 6 |
| Hand withdrawing | 1 / 6 | 6 / 6 |
| Hand remaining in the shelf | 3 / 6 | 5 / 6 |
| Inspecting an item held away from the shelf | 6 / 6 | 6 / 6 |
| Inspecting the shelf | 2 / 6 | 3 / 6 |
| Between labelled actions | 1 / 6 | 2 / 6 |
| **All** | **14 / 36** | **26 / 36** |

| Outcome | One photo | Five frames |
| --- | ---: | ---: |
| Correct over all moments | 38.9% | 72.2% |
| Answered | 32 / 36 | 33 / 36 |
| Correct among answered | 14 / 32 (43.8%) | 26 / 33 (78.8%) |
| Wrong | 18 | 7 |
| Unknown | 4 | 3 |

There are six examples of each label, so accuracy over all moments also equals the unweighted mean recall across the six classes. The number correct increased for each participant, by one to three out of six. These are **six participants**, each contributing repeated observations. The balanced sample says nothing about the proportion of shoppers doing each activity in a store.

## The result that matters for a shelf operator

Astra recognised all six examples labelled as inspecting a product in hand, even from the still. Yet it assigned that same label to **three of the six shelf inspections**. Five frames repeated those same three mistakes. Of nine calls of product inspection, six matched the reference. Turning that label into a pickup count would make two mistakes. The model can confuse the two kinds of inspection, and even a perfectly identified held item has no known source slot.

The hand-direction result is more promising. On the twelve directional moments, the still was right twice. Eight stills were labelled as a hand remaining in the shelf. Five frames were right ten times. In the two missed approaches the hand was again classified as remaining in the shelf. None of the twelve ordered responses swapped toward and away directly.

### Could a pose alone explain the improvement?

We sent each of the twelve directional windows to another fresh reader in reverse order, keeping the centre image, prompt and all five PNG files identical. Withdrawing is the expected direction for a reversed reach, and vice versa. This is a counterfactual about apparent motion. A reversed return is not evidence of a real pickup.

| Correct on the twelve selected movements | Original order | Reverse order | Both orders for the same moment |
| --- | ---: | ---: | ---: |
| Astra, six classes plus unknown | 10 | 10 | 8 |
| Lucas–Kanade image motion, two directions plus unknown | 6 | 6 | 6 |

Five pairs were correct under both methods. Astra alone succeeded on three, the tracker alone on one and neither on three. The tracker knows in advance that the input is directional, while Astra has six possible classes. The tracker withheld on four originals and five reversals. These tiny numbers compare two specific procedures. They cannot establish superiority to a trained action detector. Endpoints alone might explain the gain. The original footage can contain codec artifacts, and separate model calls can disagree even on an unchanged input.

## Inspect the errors

Each cell counts one reference moment. Rows are reference labels and columns are Astra responses. **Other** is a visible action outside the five classes. **?** is insufficient evidence. A reference of Other means an internal time gap in the annotations, which may include unclear behaviour.

### One photo

| Reference | In | Out | Inside | Item | Shelf | Other | ? |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reach in | 1 | 0 | 4 | 0 | 1 | 0 | 0 |
| Withdraw | 1 | 1 | 4 | 0 | 0 | 0 | 0 |
| Inside | 0 | 3 | 3 | 0 | 0 | 0 | 0 |
| Item | 0 | 0 | 0 | 6 | 0 | 0 | 0 |
| Shelf | 0 | 0 | 0 | 3 | 2 | 1 | 0 |
| Other | 1 | 0 | 0 | 0 | 0 | 1 | 4 |

### Five frames

| Reference | In | Out | Inside | Item | Shelf | Other | ? |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Reach in | 4 | 0 | 2 | 0 | 0 | 0 | 0 |
| Withdraw | 0 | 6 | 0 | 0 | 0 | 0 | 0 |
| Inside | 1 | 0 | 5 | 0 | 0 | 0 | 0 |
| Item | 0 | 0 | 0 | 6 | 0 | 0 | 0 |
| Shelf | 0 | 0 | 0 | 3 | 3 | 0 | 0 |
| Other | 0 | 0 | 0 | 0 | 1 | 2 | 3 |

## How the trial ran

We used the [MERL Shopping Dataset](https://www.merl.com/research/highlights/merl-shopping-dataset) by [Singh, Marks, Jones, Tuzel and Shao, CVPR 2016](https://doi.org/10.1109/CVPR.2016.216). The [released split and research terms](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) apply. The original overhead recordings are 30 fps. The separate published baseline predictions refer to a 15 fps frame list.

We fixed the [protocol, prompts and motion baseline](action-protocol.md) before reading the sampled frames. The first session from each of the six validation participants supplied one clean run per class. Each presented instant was the middle of a run at least 21 frames long. All 36 strata qualified. The sequence uses offsets of −8, −4, 0, +4 and +8 frames. This spans 0.533 seconds and gives the reader future information.

There were **84 independent GPT-6.3 Astra contexts in Codex**, one for each still, each ordered sequence and the twelve reversals. These are 84 presentations of 36 moments. We verified image paths, order, model metadata and a single final response for each request. All responses used the offered vocabulary. There were no paid API calls. [Aggregate results](action-pilot.json) contain no original footage or identities. The model may have seen related material during training.

The 21-frame minimum admitted 65 of 80 single-class reach runs, 62 of 78 withdrawals and 21 of 29 runs with a hand inside. Only 11 of 174 internal gaps in the annotations survived that rule. Five of the six selected gaps lasted at least 292 frames. All unknowns fell in this unusual background sample.

This is a selected-instant classification study on a single staged view. It cannot measure detection in an untrimmed feed or identify the item, contact point, sale or shopper intent. The next test compares endpoints with the full sequence on the original held-out participants. In a store pilot, score false alerts per hour on uninterrupted video and use a later shelf view to verify any proposed change.
