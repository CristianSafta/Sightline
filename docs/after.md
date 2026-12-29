# After the hand comes back

**Four pictures helped distinguish two kinds of inspection.** With a single still, GPT-6.3 Astra got both examples right in 6 of 20 recordings. With the preceding 1.5 seconds of context it managed 10. That gain came from recognizing more inspections of a held object. The reader still mistook four shelf inspections for in-hand inspection in each condition.

In one overhead recording a person might inspect a product in hand, then look over the shelf on another occasion. We chose one of each per eligible recording. The clock came from the original annotations. The last picture was taken one second after the person finished withdrawing the hand. Both methods saw exactly that picture. The context condition also saw three earlier pictures at half-second intervals.

## What changed

| Correct answers | One photograph | Four in order |
| --- | ---: | ---: |
| Product inspection | 15 / 20 | 20 / 20 |
| Shelf inspection | 10 / 20 | 10 / 20 |
| Both in the same recording | 6 / 20 | 10 / 20 |
| Both, first recordings | 2 / 9 | 4 / 9 |
| Both, later recordings | 4 / 11 | 6 / 11 |

Five pairs were correct both ways, five only with context, one only with a still and nine neither way. Getting both right on a pair requires distinguishing the two activities in the same setting. Always saying “product” wins half the individual decisions and zero pairs. All 80 independent sessions gave usable initial replies. The two conditions needed 40 and 160 picture views respectively.

Across 11 people, the change in pair success was +20 percentage points. Resampling whole people 20,000 times gave a descriptive 95% interval of 0 to +40 points. For individual decisions the gain was +12.5 points, interval +3.1 to +21.4. We found no change in false product counts in this sample. This small resampling exercise cannot certify that risk across cameras.

The publisher’s trained model also sees future frames. Only six pairs had an unambiguous alignment under all eight [candidate clocks](../tools/merl/MAPPING.md). The trained model and still reader each got four of those pairs right, the context reader five. This subset is too small to rank the models.

## What we can say

Context passed the [specified rule](after-protocol.md) for showing earlier views to a reviewer. Seeing a held item leaves both its origin and eventual destination open. Someone could have carried it into view. The study starts at known withdrawal times, balances the two classes and reuses a camera and participants from earlier work. A store would also need independent event detection and false alerts measured during quiet periods.

[Aggregates](after.json) include the 405 withdrawals screened across the 28 test recordings, 8 recordings lacking a qualifying pair, errors and score denominators. Run `python -m scripts.after_check` for public arithmetic checks. See the [research instructions](../tools/merl/README.md) for source-level replication.

[MERL Shopping Dataset](https://www.merl.com/research/highlights/merl-shopping-dataset) © 2016 Mitsubishi Electric Research Laboratories. [Singh, Marks, Jones, Tuzel and Shao, CVPR 2016](https://doi.org/10.1109/CVPR.2016.216). Only aggregate results are distributed.
