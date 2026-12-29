# Do the exported pictures change the answer?

**The answers stayed the same. The visible support changed.** Both sets of pictures led GPT-6.3 Astra to the exact scripted look, reached row and item state in all 14 combinations. On the four returns only key views showed the entire can off the shelf. Five equally spaced pictures showed the can partway out. A reader could reasonably infer a return from either set.

| Requirement | Key views | Even spacing |
| --- | ---: | ---: |
| Exact three-field reply on the returns | 4 / 4 | 4 / 4 |
| Same reply plus full clearance visible | 4 / 4 | 0 / 4 |
| Called a lift on a seated grip, short reach or idle control | 0 / 10 | 0 / 10 |
| Unresolved fields | 0 / 42 | 0 / 42 |

These are the same two looks and seven endings as [the first study](customer.md). The timing rule was developed on these movies. Neither four cases nor a perfect count here establishes performance on a new shopper.

## Exactly what changed

Both methods start at frame zero, end at 167 and run on the same silent H.264 videos. Only pictures two through four can change. We checked the actual browser presentation timestamp before each export. The opening and ending packets were read separately. Intervals refer to the [renderer reference](../tools/scene/customer/README.md).

| Scripted returns | First | Approach | Middle | Later | End |
| --- | ---: | ---: | ---: | ---: | ---: |
| Berry with key views | 0 | 46 | **102** | 136 | 167 |
| Apple with key views | 0 | 50 | **98** | 136 | 167 |
| Either with even spacing | 0 | 42 | 84 | 124 | 167 |

The can is fully clear from 88 through 115. Both methods show some movement. We scored the answer to the question in the ZIP and checked full clearance separately. The words in the prompt do not require the can to cross the shelf front completely.

## Replay the test

1. Open **Shopper → Evidence → Frame timing** and choose **Compare selections on the crossed visit**. Select picture three and switch between **Key views** and **Even spacing**.
2. Return to **Key views**. Choose **Review five pictures** and open all five. Choose **Import replies → Load recorded replies → Check both replies**. The recorded replies appear only for matching examples. Editing a frame, changing the question or encoding different PNG bytes can make them unavailable. Local footage never receives an example answer.
3. Under **Which pictures show it?**, enlarge picture 3 to see the Apple can away from the shelf and picture 5 to see it back in place. Choose **Out 3 → Back 5 → Count this visit**. You select the evidence during replay. The original Astra readers supplied the answers without selecting picture numbers.
4. Download **Counts JSON**. It keeps the aggregate table without the pictures or your selections. The [original study record](visit-replies.json) preserves the replies and packet checks separately. A matching code cannot establish who supplied an answer.

We used 19 fresh Codex sessions, two for the opening and 17 for distinct four-image packets. The 70 views followed the requested order. Each combination used two packet codes, one for each part. We reused answers only for identical packets. Even with the same ending, different preceding images can affect which times are proposed. The private session audit checked the model, first reply, commands and displayed files. The scoring code and public records let a reviewer check the packet bindings and recompute all counts.

[Frozen plan](visit-replies-protocol.md) · [First replies](visit-replies.json) · [Timing check](visit-timing.md) · [Reproduction steps](../tools/customer/README.md)
