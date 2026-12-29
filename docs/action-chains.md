# What follows a shelf inspection?

A reach followed **358 of 463 shelf inspections (77.3%)** in the staged training recordings. Reverse the question and just **358 of 1,023 reaches (35.0%)** had that preceding inspection. To measure what follows a look, sample inspections independently. Starting a camera review only when a hand moves omits the looks without a reach.

We counted reference intervals from 60 overhead recordings of 20 people, three takes each. The publisher defines shelf inspection as looking at the shelf without reaching or touching. These labels supply neither an eye coordinate nor a product identifier. They cannot tell us whether a hand reached for the item someone had looked at, where a held item came from or whether it went back. These counts describe staged action order. They measure neither Astra accuracy nor rates among retail customers.

## Timing changes the answer

Within each recording, sort by start frame, end frame and numeric class. Require consecutive labels in order from shelf inspection to reach, optionally hand inside, withdrawal, then inspection of a held product or the shelf. At every step subtract the previous inclusive end from the next start. A difference of one means consecutive frames. Zero means a shared boundary. Never skip an intervening label.

| Allowed difference | Inspections followed by reach | Then held product | Then shelf | Other or incomplete path |
| --- | ---: | ---: | ---: | ---: |
| 1–5 | 286 | 71 | 36 | 179 |
| 1–15 | 350 | 107 | 65 | 178 |
| **1–30** | **358** | **111** | **70** | **177** |
| 1–60 | 361 | 115 | 74 | 172 |
| 0–30 | 401 | 175 | 103 | 123 |

Allowing shared boundaries admits 43 more initial pairs and changes later steps too. The held-product count rises from **111 of 358** to **175 of 401**. Freeze that rule before evaluating a model.

## Reproduce

Run `python -m scripts.chains_check` to verify the [published counts](action-chains.json). For an independent recount use the [research environment](../tools/merl/README.md), the original labels ZIP alone and `python -m tools.merl.chains`. No videos are needed.

[MERL Shopping Dataset](https://www.merl.com/research/highlights/merl-shopping-dataset) © 2016 Mitsubishi Electric Research Laboratories. B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
