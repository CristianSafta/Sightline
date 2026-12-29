# Can a short list of photos identify the right product?

**With twelve checks available, Astra proposed eleven correct labels. DINOv2 with colour proposed four.** This result is for a fixed list of unfamiliar shelf photos with a deliberate alignment error. One wrong suggestion on the Astra list scored 99/100. Keep a human check between a suggestion and a change to the shelf plan.

Open **Actions → Shelf changes → Compare products**. Choose picture 38. The original annotation identifies the centre bottle as strawberry. The offered alternatives are raspberry and vanilla. On both views Astra accepted raspberry with support 99. In the shifted view the support tied five other pictures for three places on the Bakoma list. The rating only reflects the model’s judgement.

## What the experiment measures

In [the tabletop test](recovery.md), finding one distinctive can left open whether a reader can distinguish similar variants. In [the Swedish study](cartons.md) the model knew the names and saw one package. Here every method sees **exactly the same five pictures**. The query and four reference images carry no added text or marks. There are two examples of A and two of B. A different product from the same family is missing from the choices in 24 of the 48 cases. A reader can ask for a clearer picture or say the target is neither one.

The publisher supplies the correct box. The primary test shifts that crop by about one third of its width toward a neighbour. The box centre stays inside the window. We also tested the unshifted crop on the **same** 48 targets. Product detection, real camera errors and which product a customer meant are separate questions. The [protocol](aisle-protocol.md) fixed the selection, prompt, ranking, tie breaks and metric before seeing the photos. A local model and GPT-6.3 Astra in Codex then answered each condition. No one measured the speed or accuracy of staff reviewing these suggestions.

### Review the three strongest suggestions per family

Each method ranks all twelve guesses in each of four families. The top three count even if the reader would have deferred. A wrong sibling on a list that contains the truth and a proposed label when the truth is absent are separate errors.

| Reader | Window | Correct / 12 | Wrong sibling | Absent | Possible correct across ties |
| --- | --- | ---: | ---: | ---: | ---: |
| Astra | Shifted | 11 | 0 | 1 | 10–12 |
| DINOv2 + colour | Shifted | 4 | 1 | 7 | 4 |
| DINOv2 | Shifted | 4 | 2 | 6 | 4 |
| Astra | Centred | 11 | 0 | 1 | 10–12 |
| DINOv2 + colour | Centred | 5 | 0 | 7 | 5 |
| DINOv2 | Centred | 4 | 2 | 6 | 4 |

Leaving out Bakoma, Hortex, Piątnica or Tymbark in turn gives **9 vs 2, 8 vs 3, 8 vs 3, 8 vs 4** correct shifted proposals out of nine, comparing Astra with the colour method. Even an unfavourable boundary tie leaves a lead. This meets the original rule for advancing to a new trial. The local margin can rank a clearly different product high because it resembles one candidate much more than the other. It makes a weak test of whether the right product is listed.

### What if we accept every answer the reader supports?

| Reader | Window | Accepted correctly / 24 listed | Listed deferred | Best guess correct / 24 listed | False matches / 24 absent | Absent deferred |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Astra | Shifted | 22 | 2 | 24 | 6 | 18 |
| DINOv2 + colour | Shifted | 4 | 20 | 20 | 3 | 21 |
| DINOv2 | Shifted | 4 | 20 | 20 | 3 | 21 |
| Astra | Centred | 20 | 4 | 24 | 6 | 18 |
| DINOv2 + colour | Centred | 4 | 20 | 19 | 4 | 20 |
| DINOv2 | Centred | 3 | 21 | 19 | 4 | 20 |

No method accepted an incorrect label when the correct choice was offered. Astra explicitly rejected both alternatives in 15 missing cases and was unsure in three in each condition. With the shifted crop it accepted a listed substitute twice as often as the colour method. The local decision rule is conservative. These are different operating points. The half-missing mix is a stress condition.

| Shifted group, six listed and six missing each | Astra correct / false | Colour correct / false | Plain correct / false | Top three correct, Astra / colour / plain |
| --- | ---: | ---: | ---: | ---: |
| Bakoma Twist | 6 / 4 | 1 / 0 | 1 / 0 | 2 / 2 / 2 |
| Hortex Vitaminka | 6 / 2 | 2 / 3 | 2 / 3 | 3 / 1 / 1 |
| Piątnica Skyr | 6 / 0 | 0 / 0 | 0 / 0 | 3 / 1 / 1 |
| Tymbark | 4 / 0 | 1 / 0 | 1 / 0 | 3 / 0 / 0 |

### A paired change can hide behind the same total

In 44 cases the Astra grade stayed the same. Cases **9** and **40** changed from unclear to a correct match. **25** went from unclear to a false peach match. **35** went from a false peach match to unclear. The shifted condition has two more accepted correct matches, but these are one-off responses from separate contexts. We cannot attribute a gain to shifting the crop. The colour method gained one hit and lost one, gained a false match and dropped two. Plain DINOv2 gained one hit, gained two false matches and dropped three.

| Nearest neighbour in shifted window | Listed / absent | Astra correct / false | Colour correct / false | Plain correct / false |
| --- | ---: | ---: | ---: | ---: |
| Same product | 9 / 8 | 7 / 1 | 3 / 1 | 3 / 1 |
| Other candidate | 1 / 2 | 1 / 0 | 0 / 1 | 0 / 1 |
| Outside the list | 13 / 12 | 13 / 4 | 0 / 1 | 0 / 1 |
| No overlap | 1 / 2 | 1 / 1 | 1 / 0 | 1 / 0 |

Only **three** shifted windows touch a different listed candidate. In picture **20** the colour method already preferred orange over blackcurrant in the centred view. The shift brought the error onto its shortlist. Cases **3, 5, 8 and 38** account for all four missing strawberry or raspberry Bakoma examples. All four fooled Astra in both conditions. Case 35 is just 30 pixels wide and one Hortex reference, source 17989, is heavily obscured. All stayed in the study.

The source mixes in-store and staged views. We found no exact duplicates among 72 source images or 120 distinct crops. **Picture 11 shares a shelf arrangement with both strawberry references** (sources 22211, 22137 and 22410). The photos are public, their pretraining history is unknown and related setups can recur. A follow-up should split entire stores or staged setups, include more rival neighbours, compare against a direct package scan, record false confirmations and time a reviewer. Keep a sample of deferred cases to measure missed work.

## Does another local encoder close the gap?

**SigLIP 2 Large proposed six correct labels, two wrong siblings and four absent products in the shifted twelve.** A researcher who had only the protocol picked this [follow-up](aisle-encoder-protocol.md), motivated by [Tomar et al.](https://arxiv.org/html/2612.20326v1#S4.T1). We had already seen the original results. This comparison reuses all 48 photos. It assesses one off-the-shelf configuration. A retailer could train a better model with more examples of each product.

Six of its twelve shifted proposals overlapped with Astra's, including picture 38. With the same order of family omissions as above, Astra had 9, 8, 8 and 8 correct against 4, 5, 4 and 5. The Astra preference survived all boundary ties and each individual omission. Its best guesses disagreed with SigLIP on five listed and eleven absent items. The comparisons reuse the strict local acceptance rule. On shifted views SigLIP guessed 19 of 24 listed items correctly but accepted only one of those, plus four missing items. On centred views it guessed 18, accepted two correct and five missing, with five correct, one wrong sibling and six absent proposals in the top twelve.

The [score file](aisle-encoder-results.json) replays offline with `python -m tools.aisle.encoder`. To regenerate it, use the local dependencies, ONNX Runtime 1.32.0 and `python -m tools.aisle.encoder --download --local`. This fetches a verified 633 MB image encoder. A four-thread CPU session took 5.31 seconds to start and warm up, 205.82 seconds to load, verify and encode the 120 images and 0.0014 seconds to compute similarities. CPU or runtime differences can change the final score digest.

## Inspect the evidence

[Case records and reader replies](aisle-results.json) use zero-based row indices. The app shows index plus one. Each record links back to the publisher's image and annotation IDs. The [gallery manifest](aisle-media.json) pins all 72 pictures. Files 01–48 include narrow horizontal context for inspecting the alignment. Only the window was supplied to the reader. Files 49–72 are the references. The original and shifted grades, every family and neighbour breakdown, and paired transitions are recorded for both conditions.

The saved 96 first replies came from separate Codex sessions using GPT-6.3 Astra, one prompt and five images each. We checked all 96 inputs, roles, model names, ordered views and single replies against local receipts. Every reply parsed. The 480 supplied PNGs totalled 8,164,325 bytes with repetition. These checks cannot authenticate the service externally. The published replay contains no private session logs.

The original DINOv2 CPU run with four threads took 8.85 seconds to load, 34.03 to load and encode 120 pictures, 0.26 to form features and 0.006 for all 96 comparisons with both local variants. The second run from the packaged pictures reproduced the entire stored local score file byte for byte. An independent grader checked the quotas, comparisons and source selections. We did not measure comparable end-to-end Codex latency, API cost or the speed of a live workflow.

### Replay without the 11.42 GB source ZIP

From the [project environment](reproduction.md), use Python 3.12 and the locked Pillow version. The first three commands are offline. They check the pinned reports, rebuild the 96 anonymous requests inside `.local/aisle/replay` and run tests. They make no model calls.

```sh
python -m tools.aisle.score
python -m tools.aisle.replay
python -m pytest -q tools/aisle
```

With the optional local dependencies and [backbone weights](../sightline/gaze/weights.py) installed, run `python -m tools.aisle.replay --local`. This compares local scores and choices with the original. Numerical differences between CPU environments are possible. A fresh model reading is a new observation.

For a complete source check, `python -m tools.aisle.cases` selectively retrieves the archive directory, annotations and the 72 selected JPEGs (22,296,030 image bytes). It checks ranges, file integrity and exact selection. Then `python -m tools.aisle.gallery` rebuilds the comparison photos. The script checks that every PNG supplied to a reader can be recovered exactly.

## Credit

Images and category annotations from [SKUs on shelves PL, release 1.0, ShelfWise by FORM](https://huggingface.co/datasets/shelfwise-by-form/SKUs_on_shelves_PL/tree/38c0bf53dcc6cd7c0ea18559596eec0daea38fc5), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Co-financed from European Funds under [Recognition of store products using image analysis](https://shelfwise.ai/en/european-union/). We cropped and stripped metadata, used lossless WebP and added comparison overlays in the app. The displaced boxes, predictions and analysis are ours. No endorsement implied.
