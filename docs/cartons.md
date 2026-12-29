# When the right product is missing

**Try this decision.** A worker finds the red can in a new location. Before comparing it with the plan, how sure are we which product it is? [Finding one distinctive can](recovery.md) leaves this question open. Here, every possible answer is from the same brand and product family. Half the photos show a product that is missing from the list.

The [Grocery Store Dataset](https://github.com/marcusklasson/GroceryStoreDataset/tree/fc80ba90f803d79d0383df52c5a4ac5de99ff6fc) supplies real handheld photographs. GPT-6.3 Astra in Codex accepted the right variant in 47 of 48 listed cases and picked a listed substitute in one of 48 missing cases. On this sample it merits a fresh camera test as a **suggestion for inspection**. It can confidently select the wrong shelf label.

## The decision that would go wrong

[Photo 88, original source](https://github.com/marcusklasson/GroceryStoreDataset/blob/fc80ba90f803d79d0383df52c5a4ac5de99ff6fc/dataset/test/Packages/Milk/Arla-Ecological-Medium-Fat-Milk/Arla-Ecological-Medium-Fat-Milk_019.jpg) shows organic 1.5% milk bearing the *eko* mark. The offered answers were lactose-free 1.5%, regular 1.5% and regular 3%. Astra accepted regular 1.5% with self-rated support **97/100**. Both local visual models preferred the same listed option but withheld it. Support is an ordinal judgement. The number is not a measured probability.

[Photo 61, original source](https://github.com/marcusklasson/GroceryStoreDataset/blob/fc80ba90f803d79d0383df52c5a4ac5de99ff6fc/dataset/test/Packages/Juice/Tropicana-Mandarin-Morning/Tropicana-Mandarin-Morning_017.jpg) is blurry. Astra's best guess was correct but its answer was unclear, the only deferral on a listed product. The two local readers also had the right guess but withheld it.

## Results

| Method | Listed correct / 48 | Listed wrong | Listed deferred | False match / 48 missing | Missing deferred | Best guess / 48 listed | Top 24 correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-6.3 Astra, names | 47 | 0 | 1 | 1 | 47 | 48 | 24 |
| DINOv2 + colour, ridge | 26 | 0 | 22 | 6 | 42 | 43 | 22 |
| DINOv2, ridge | 20 | 0 | 28 | 4 | 44 | 43 | 22 |
| PP-OCRv6 Small + dictionary | 4 | 0 | 44 | 0 | 48 | 34 | 20 |

Astra called 43 missing products a different variant and four unclear. There were no invalid answers. The colour model and Astra agreed on 26 correct matches. Astra alone accepted another 21 correctly. Their false accepts were disjoint. The [paired counts](cartons-results.json) and [OCR aggregates](carton-ocr-results.json) cover every pair of methods.

**At a fixed budget the gain is smaller.** Give each method six proposals per family, including its guesses on deferrals. The difference between Astra and the colour model fell to two, both for God Morgon juice. This is a comparison of sorted queues. It assumes staff can review an entire group together and does not measure review time. Even the worst ordering of tied rows at the cutoff gives the same counts.

| Family | Astra correct / false | Colour correct / false | Plain correct / false | Text reader correct / false | Astra vs colour hits with this family removed |
| --- | ---: | ---: | ---: | ---: | ---: |
| God Morgon juice | 12 / 0 | 4 / 2 | 2 / 2 | 1 / 0 | 35 vs 22 |
| Tropicana juice | 11 / 0 | 8 / 3 | 7 / 2 | 3 / 0 | 36 vs 18 |
| Arla milk | 12 / 1 | 7 / 1 | 4 / 0 | 0 / 0 | 35 vs 19 |
| Arla yoghurt | 12 / 0 | 7 / 0 | 7 / 0 | 0 / 0 | 35 vs 19 |

Each row has 12 listed and 12 missing targets. Astra passed the [declared comparison](cartons-protocol.md) with the colour model. It had more correct matches, no more mistakes of either kind and a positive advantage after removing any family. This does not hold against the strict text reader on false accepts. Its [custom recognition and matching rules](carton-ocr-protocol.md) required all variant cues and rejected conflicting or neighbouring text. It tied on 51 of 96 best guesses. Its median elapsed time on CPU was 274 ms per photo with a 471 ms 95th percentile, excluding model setup and file reads.

## What we know about the inputs

[Klasson, Zhang and Kjellström](https://arxiv.org/pdf/1901.00711#page=3) collected phone photos in 18 stores. The [source](https://github.com/marcusklasson/GroceryStoreDataset) separates each product's store visits across the original split. We drew 96 distinct test pictures. We checked JPEG and decoded RGB digests across all 864 training, 100 validation and 781 test package photos without finding an exact duplicate. Nearby views can still be related. The underlying products and public photographs may have appeared during pretraining.

The brand, type and two or three English options were given. Each list omitted one sibling. All lists had equal numbers of listed and missing targets. Each fresh Codex reader saw one prompt and one image. We checked all 96 recorded sessions against their prompts, PNGs, model names, order of actions and first replies. The main local baseline used labelled pictures of the listed products. We refit it for each list, excluding the omitted variant and retaining training examples of other families as negatives. The threshold came from development photos, including **zero** Tropicana examples. The text reader used a bilingual dictionary informed by training photos. This compares complete approaches with different inputs and different rules for withholding. It cannot tell us which internal cue Astra used. We did not measure individual shoppers, exact barcodes, inventory, item movement or localized shelf detection.

## Reproduce

Start in the [project environment](reproduction.md). These commands replay the public reader and classification decisions, verify the pinned OCR aggregates and run the tests. They need no photos or network. A separate implementation recovered all counts and matched the local ridge predictions with maximum absolute score difference below 0.00000000000002.

```sh
python -m tools.packs.score
python -m tools.packs.ocr
python -m pytest -q tools/packs tools/carton_ocr
```

For the original study inputs, use Python 3.12, the optional local dependencies, [backbone weights](../sightline/gaze/weights.py) and a fresh checkout. The repository snapshot is pinned. The analysis reads only its package photos and metadata. The DINOv2 encoder targets the project CPU environment. Floating-point variation in a different environment can change the digests even if decisions agree.

```sh
git clone --filter=blob:none --no-checkout https://github.com/marcusklasson/GroceryStoreDataset.git .local/grocery/repo
git -C .local/grocery/repo config core.autocrlf false
git -C .local/grocery/repo sparse-checkout set dataset/train/Packages dataset/val/Packages dataset/test/Packages
git -C .local/grocery/repo checkout --detach fc80ba90f803d79d0383df52c5a4ac5de99ff6fc
python -m tools.packs.cases
python -m tools.packs.embed --split development
python -m tools.packs.embed --split test
python -m tools.packs.local
```

After staging the photos, follow the [OCR replay commands](carton-ocr-protocol.md) and run `python -m tools.packs.ocr --collect` to regenerate and compare its aggregate report. It requires the pinned decisions. Individual text lines, coordinates and session receipts are private. The public [case records](cartons-results.json) provide zero-based indices in the package portion of the official test manifest, image hashes, choices, original Astra replies, local score vectors and recalculated grades. The per-case screenshot files stay outside the bundle. The replay checks stored decisions and cannot authenticate the original service or promise the same answers on a rerun.
