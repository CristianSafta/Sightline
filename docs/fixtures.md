# Which shelf are we comparing?

**Two views agree on 44 out of 44 labels. Their equipment markings disagree.** A close visual match would let us compare the right selections on what appears to be the wrong machine.

Open **Actions → Location** and decide which view matches V09. Reveal the two markings, then choose **Large camera shift** and switch between **Before** and **After**. The diagrams show measured annotation centres. The colours are illustrative. The original photographs and sticker codes stay outside the app.

## Why this matters for Auki

Consider a report that a pack moved. We would need to know that the two images cover the same location, that the shelf plan still applies and that the particular selection is visible in both. A crop or a semantic match alone cannot settle those questions.

[Auki describes mapping barcodes to shelves in 3D](https://www.auki.com/community/news/auki-community-update-recap-jun-14-2026). [Quant documents automatic shelf image recognition and review](https://www.quantretail.com/en/kb/web/photo-documentation/shelf-image-recognition). We tested the narrower question of how far image registration and the product list get us without a location service. No Astra calls or connection to an Auki domain are involved.

## A counterexample from field photos

We examined a small set from the [HoloSelecta dataset](https://data.mendeley.com/datasets/gz39ggf35n/1). We used 12 views with similar assortments from 18 complete image and annotation pairs available to us. This is an exploratory choice made after inspecting the data. Each image has 3456 × 4608 pixels. We mapped its annotated boxes to the printed selection numbers using manually checked row and omission lists. We registered each view to the first using image features around six price rails, without feeding product centres or sticker groups to the fit. For each pair we projected the earlier view in file order into the other, then found the nearest box centre in native pixels. A correct answer needs the same selection number. Each point is scored separately.

| Glass sticker comparison | Pairs | Positions labelled in both | Correct nearest after alignment |
| --- | ---: | ---: | ---: |
| Same value | 3 | 129 | 129 |
| Different values | 42 | 1,785 | 1,785 |
| Reading unavailable | 21 | 900 | 900 |

On the three same-value pairs, only 36 of 129 were correct before alignment. A projective transform handles substantial camera movement in these examples. **Thirteen of the 42 different-value pairs also matched every shared product label.** A geometric fit and a product list can both be excellent and still leave location unresolved. All 66 comparisons reuse the same 12 images. None are independent deployment trials.

We inspected a second printed equipment marking manually in four views. It agreed with the sticker grouping. V09 and V12 differ on both. V06 and V09 match on both, yet V06 lacks an annotation at 44 where a pack is visible. An operator relying only on the boxes might flag a gap. Some product names also appear inconsistent with the visible packs. The [measurement notes](../tools/fixtures/README.md) cover those issues, including ambiguous and invalid barcode suffixes.

## Decision rule for a store pilot

1. Bind each observation to a site, a fixture, a plan version and a time. Prefer an assigned physical anchor and a pose with known uncertainty. On conflict keep the visits separate. For an unknown key ask the operator to verify the location.
2. Use registration to match positions within the confirmed location. Withhold a placement decision on an unseen or ambiguous slot. A missing annotation is an invitation to inspect the image.
3. Compare the observed pack with the active plan. Only a reviewer or an independent shelf check can close the issue. Count unnecessary checks, missed exceptions and elapsed time per confirmed correction against the existing workflow.

A sticker can move or identify a payment endpoint. We have no machine register, authoritative plan or change log. These observations establish an ambiguity and a useful check. They do not quantify identity, stock or change detection accuracy.

## Inspect and replay

[Downloadable measurements](fixtures.json) · [Implementation and replay instructions](../tools/fixtures/README.md) · [Controlled placement study](can.md)

The anonymous replay runs with `python -m scripts.fixture_check`. It recomputes all 66 comparisons from frozen measurements. A separate check using all 24 original files reproduced the measurements. The hand-assigned selection map and the four visual equipment comparisons remain inputs.

Derived from Klaus Fuchs, Tobias Grundmann, Mirella Haldimann and Elgar Fleisch (2020), [HoloSelecta Dataset v1](https://doi.org/10.17632/gz39ggf35n.1), Mendeley Data, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Transformations include anonymous labels, inferred groups, selection maps, coordinates and comparisons. See also the [authors' data paper](https://doi.org/10.1016/j.dib.2020.106280).
