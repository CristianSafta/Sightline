# Can two equal target counts look different?

This is a retrospective control using the original [GOO-Real benchmark](paired-protocol.md). The assignment rule below was fixed after counting eligible pairs, before examining any new group differences. It uses the same existing choices and introduces no new readers.

- Within each camera, group the 512 images by participant and correct zone, including outside. Check for byte-identical or pixel-identical photos. Reject a repeated image and investigate the source before making the two groups.
- Process groups in sorted camera, participant, target order. Within each group, shuffle indices from the original verified shard order with one NumPy generator seeded 260126. Split consecutive pairs, assigning the first to A and the second to B. Leave out a last unmatched image in each group.
- Use the same pairs for the first Astra benchmark read and original Gaze-LLE estimates. This supplies 74 pairs for camera 0 and 95 pairs for camera 1. Both members of each pair have the same reference zone, camera and participant. The assigned face boxes, exact target points and pictures can differ.
- Compare the change in each cell's share of **all** photographs, including outside and unknown estimates in the denominator. Record the largest absolute change among the six shelf zones per method and camera. Show any ties. Retain both views and both methods, regardless of the result.
- For a descriptive check, swap the two photos within each pair at random 10,000 times. Use independently seeded draws for each method and camera. Report the median and 95th percentile of the largest apparent cell change and count strict reversals, ties and matching leaders. With no shelf assignment the leader is undefined. Publish transition counts for each pair of predictions to support rechecking with no photos. Use sorted prediction-pair groupings and the same seeds across implementations for replay.

The reference mix is exactly matched by construction. The labels A and B carry no dates. There was no intervention or measured change in product placement. The swaps explore sensitivity to the choice of pictures for this one fixed set of pairs. They do not establish how many cases to collect, what another site will show, or whether an observed change in a saved survey is significant.

## Observed splits

All 512 files were distinct by file digest and decoded pixels. The procedure used 338 photos in 169 pairs, leaving 174 unmatched. The first camera contributed 27 participants and the second 30. A participant can appear in both views. In each row, the target column gives the on-bay count **in each group**. The largest cell gap excludes the counts outside the bay and unknown.

| View | Method | Photos in each group | On-bay targets | Assigned to bay A → B | Largest cell gap | Median / 95th percentile of largest cell gap | Different unique leaders / ties in 10,000 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | Astra in Codex | 74 | 29 | 33 → 31 | 3 | 3 / 5 | 1,110 / 2,043 |
| 0 | Gaze-LLE | 74 | 29 | 38 → 27 | 5 | 4 / 8 | 1,387 / 1,331 |
| 1 | Astra in Codex | 95 | 57 | 64 → 50 | 5 | 5 / 9 | 332 / 316 |
| 1 | Gaze-LLE | 95 | 57 | 32 → 30 | 5 | 5 / 8 | 3,641 / 3,134 |

## How unusual was the whole-bay gap?

We added this diagnostic after observing the original splits. A pair with two shelf assignments adds one to each side. A pair with neither adds zero. Only pairs with a shelf assignment on one side can change the difference. If there are n such pairs and k of their shelf calls land in group A, the absolute difference is |2k − n|. Under independent fair swaps, exactly “n choose k” of the 2ⁿ assignments give that k. Count assignments for each absolute gap to get the full distribution.

| View | Method | Pairs that can change the gap | Original absolute gap | At least that large, exact | At least that large, simulated |
| --- | --- | ---: | ---: | ---: | ---: |
| 0 | Astra in Codex | 6 | 2 | 68.75% | 6,839/10,000 |
| 0 | Gaze-LLE | 23 | 11 | 3.47% | 348/10,000 |
| 1 | Astra in Codex | 20 | 14 | 0.26% | 26/10,000 |
| 1 | Gaze-LLE | 34 | 2 | 86.42% | 8,695/10,000 |

The featured 14-photo gap is unusually large. Only 2,702 of 1,048,576 assignments reach it. Choosing an example after seeing all four gaps makes this a retrospective illustration. It is unsuitable as a significance test, a threshold for a store or an estimate of typical drift.

In **Photos → Compare surveys**, switch between cameras and models, use **Reshuffle pairs** to cycle through the first ten draws, and expand **Exact distribution and method**. Swapping retains the pairwise total for each decision and the full target mix. The aggregate [transition counts](comparison-control.json) and [verifier](../scripts/comparison_control.py) cover every displayed draw.
