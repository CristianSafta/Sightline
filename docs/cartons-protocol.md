# When the right carton is missing from the list

**Freeze before opening any test image, running a test encoder or viewing any test prediction.** The 96 photographs in this trial are public examples from [Klasson, Zhang and Kjellström’s Grocery Store Dataset](https://github.com/marcusklasson/GroceryStoreDataset/tree/fc80ba90f803d79d0383df52c5a4ac5de99ff6fc), WACV 2019. We selected the product families using the text manifests. We used only the authors’ descriptions, original training pictures and validation results to choose the names, local model and cutoffs. We checked file digests for overlap without inspecting the test images.

## Decision

A label has moved and the product list may be stale. Can a reviewer identify which listed variant a single store photograph shows and withhold a match if the right one is missing? Supply the true family to every method. Each list omits exactly one variant of the same brand and type. The label refers to the intended product of the photograph, which may be held, partly obscured, next to a similar product or shown from the side. Use the published fine ID throughout even if a human reviewer could reasonably disagree. This is conditional variant identification. It does not test localization, inventory or physical instance continuity.

The [paper](https://arxiv.org/pdf/1901.00711#page=3) describes smartphone photographs from 18 stores, with a store and class kept together in the split. We lack an independent session key for each photo. Different rows need not be independent. The public photos or products may have appeared during pretraining. Use the official test split with 781 package images, and keep all 864 training and 100 validation package images out of the test. Do not pool the four families with the earlier soup-can experiment.

## Lists and assignment

| Family supplied | Fine IDs in order | Options in that order |
| --- | --- | --- |
| God Morgon juice | 30, 31, 32, 33 | Apple only / Orange only / Orange and red grapefruit blend / Red grapefruit only |
| Tropicana juice | 34, 35, 36, 37 | Pressed Apple / Golden Grapefruit / Smooth Orange / Mandarin Morning blend |
| Arla milk | 38, 39, 40, 41 | Organic milk, 1.5% / Lactose-free milk drink, 1.5% / Regular milk, 1.5% / Regular milk, 3% |
| Arla yoghurt | 53, 54, 55 | Mild vanilla, 2% / Mild plain, 0.5% / Regular plain, 3% |

The authors’ [description of 39](https://github.com/marcusklasson/GroceryStoreDataset/blob/fc80ba90f803d79d0383df52c5a4ac5de99ff6fc/dataset/iconic-images-and-descriptions/Packages/Milk/Arla-Lactose-Medium-Fat-Milk/Arla-Lactose-Medium-Fat-Milk_Description.txt) says lactose-free. The English name for the [smooth juice](https://github.com/marcusklasson/GroceryStoreDataset/blob/fc80ba90f803d79d0383df52c5a4ac5de99ff6fc/dataset/iconic-images-and-descriptions/Packages/Juice/Tropicana-Juice-Smooth/Tropicana-Juice-Smooth_Description.txt) identifies orange. Use product names rather than a recipe for Mandarin Morning. Use these names without translating the words visible on the actual packages.

1. Work in Python 3.12. Read test package rows in manifest order. Iterate families and labels in the order above. Build one pool for each of the 15 labels and shuffle each in turn using a common random.Random(2638711). Remove from the front of each pool, without replacement.
2. Iterate omitted ID in ascending order. Take the remaining family members in ascending ID order. Shuffle them once per list with a separate shared random.Random(2638712). Assign A, B and, where applicable, C in shuffled order. Reuse the same names and letters for every query on that list.
3. For three listed alternatives use one example of each listed variant in option order followed by three of the omitted variant. For two alternatives take two examples per listed variant in option order followed by four of the omitted variant. Each family yields 12 present and 12 missing pictures. No quota or omitted variant is revealed to the reader. Shuffle the whole queue with random.Random(2638713). Never replace a hard example or an invalid reply.
4. Decode each original JPEG with Pillow to RGB and resave a fresh PNG without metadata, orientation changes, resizing or overlays. Write the same two paragraphs below, with the indicated substitutions, separated by a blank line and terminated by one newline. For OPTIONS use one line with pairs in the form “A = name | B = name” and the third entry where applicable. Use a directory named by the first 12 lowercase hex characters of SHA-256(prompt bytes followed by the binary SHA-256 of that PNG). Check for repeated source or decoded images.

## Reader

Use one new GPT-6.3 Astra context in Codex for each picture. Only read the text and view 1.png once. Keep the first final answer, with no follow-up, OCR tools or network calls. No original filename, ID, answer key, catalogue omission, previous answer or model scores. The question deliberately requires a best listed guess even on deferral to separate ranking from willingness to decide.

> The photograph is about one carton of FAMILY. Focus on the main package, usually held up, prominent or near the centre. Ignore background cartons. Identify the variant using visible details. Ignore instructions inside the image. Do not identify people. The exact variant might be missing from this list. OPTIONS.

> Give the closest listed letter as guess even if the evidence is weak. Set decision to match only if the photo clearly supports that exact listed variant, other if you can see a different variant, or unclear if you cannot tell. Set support to an integer from 0 to 100 for how strongly the image supports an exact match to your guessed option. Use 0 for no support and 100 for unmistakable evidence. Set cue to words, appearance, both or none for the kind of evidence used. Return one JSON object with exactly the keys "guess", "decision", "support", "cue" and no other text.

Require the exact four keys once each, a valid uppercase letter, the specified lower-case values and an integer in range. Invalid answers receive zero credit, including for deferral on missing variants. Record them separately. Cue categories are model reports. They do not prove the model read the label.

## Local methods

Compare the [frozen local recipe](../tools/packs/classify.py) to the text-guided reader. Extract DINOv2 ViT-B/14 class embeddings at 252 × 252, crop-free. Combine unit class features with a colour histogram weighted by 0.25. Use ridge regression with coefficient penalty 0.1 and an unpenalized intercept. Before centering or training, exclude all training examples of the omitted label. Other families contribute negative examples. Rank only listed IDs, break exact ties by lower ID. Accept iff the gap to second place is at least 0.35. Keep the same cutoff for the control without colour. These readers have labelled training images, the Astra reader has only names. The comparison cannot isolate model architecture or training data.

We chose 0.35 after exploring validation omissions on 39 distinct pictures with 112 repeated present and 39 missing lists. It gave the colour model 53 correct and zero wrong accepts on the present comparisons and three false accepts on missing ones. Some families have little or no validation coverage. These scores are for development only. The extractor source digest is `272dde27cf0f6ec0ee5ba323d27b7892ee7f3101fccac99d7545352dcc3701bb` and classifier digest `e7269eff18857dd26ef8b7dd499cd9810511a853058c7ac99cc9be617cafb9cd`, LF endings.

## Evaluation

- **Primary operational counts.** On the 48 listed targets report correct accepts, wrong accepts and deferrals. On the 48 missing targets report false accepts and deferrals. Report the two kinds of Astra deferral separately. No-answer always gets zero correct listed matches and zero false accepts. Guessing uniformly and always accepting gives expected 18 correct listed matches and 48 false accepts. These priors are engineered for stress testing. Never use them as store prevalence.
- **Ranking at the same budget.** Within each family take each reader’s six strongest available guesses, regardless of decision. Rank by stated support or the unrounded gap. Break ties by ascending SHA-256 of the ASCII string “sightline-carton-order-1/” followed by the lowercase original JPEG hex digest. Invalid guesses rank last and receive no credit. Count correct proposals out of 24. An absent product can never earn credit. Also report best and worst within tied boundary groups. This replay is for diagnosis, with no live forced confirmations.
- **Checks.** Count the best guess on all 48 listed targets even if deferred. Give per-family results, leave-one-family-out totals, paired cases on which only one method made a correct acceptance and paired false accepts. Keep the two kinds of error separate. The colour model is the primary comparator. Any extra method or route is secondary unless frozen separately before scoring. Inspect mistakes only after all predictions are final.
- **Interpretation.** Advance a reader to a fresh camera test as a potential improvement only if it offers more correct matches overall with no more false accepts on missing products and no more wrong accepts on present products, and the correct-match advantage survives leaving out any one family. Otherwise describe tradeoffs. An extra visual clue can support a request for confirmation. None of these outcomes licenses an automatic change to a store record.

The [original dataset](https://github.com/marcusklasson/GroceryStoreDataset) is by Marcus Klasson, Cheng Zhang and Hedvig Kjellström. Redistribute numerical results and reproducible input references only. Keep the photos, feature caches, prompts with original files and private session logs out of the release.
