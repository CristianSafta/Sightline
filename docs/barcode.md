# When is an independent shelf check worth doing?

**Open Actions → Shelf changes → Compare products → Four wrong answers.** In picture 14 the pack is 53 pixels wide. The publisher calls it a banana blend. Only raspberry and peach are offered. Astra, DINOv2, DINOv2 with colour and SigLIP 2 all pick peach. All four accept the shifted view. This is the sole case of unanimous acceptance of the same answer among Astra’s 28 accepted matches on these shifted crops. The three local readers withhold their answers when the window is centred. Two share a backbone. Agreement is hardly four independent votes.

[Cactus](https://www.getcactus.ai/) already uses scans and staff tasks. [Auki describes the cost of checking every product](https://www.auki.com/community/news/auki-community-update-recap-sep-5-2026). The interesting decision is how to spend a few independent checks when an attractive suggestion might be wrong.

## Which mistakes survive?

Two different uses of twelve reviews appear on this screen.

* The [original shortlist](aisle.md) takes the **strongest three guesses per family**, including guesses the reader would withhold. Astra’s shifted list contains eleven correct choices. One high-scoring mistake survives.
* The **spot check** takes the lowest support scores among the matches Astra **accepted**, across all families. Each check reveals a publisher label. At twelve checks on the shifted crops, it finds four of six wrong matches. The two it would still trust are pictures 8 and 38, both scored 99/100. These scores are not calibrated probabilities.

| Replay | Accepted | Wrong | Found in 6 checks | Found in 12 | Expected in 12 random checks | Found by checking every split vote |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Shifted shelf | 28 | 6 | 1 | 4 | 2.57 | 3 in 10 |
| Centred shelf | 26 | 6 | 2 | 4 | 2.77 | 3 in 8 |
| [Phone cartons](cartons.md) | 48 | 1 | 0 | 1 | 0.25 | 0 in 7 |

A split vote means at least one local visual reader picked a different best guess, even if it later deferred. The phone study has two local visual readers and a different prompt. The two shelf rows reuse the same 48 windows. These three rows cannot be pooled. The simulation makes no new model calls. The labels provide a reference for scoring. **No barcode was verified for those shelf or carton pictures.**

The [calculation](../ui/scanBudgetData.ts) is exploratory. Equal scores go in picture order. At 16 shifted checks there are two places for twelve guesses tied at 99. The observed order finds five errors, but any total from four to six is possible. Random expectation is checks × errors / accepted. At 12 shifted checks a uniform draw without replacement finds four or more roughly 19% of the time. This small replay cannot establish a reliable ranking advantage.

[Selective classification](https://proceedings.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html) trades error against coverage. [Traub et al.](https://arxiv.org/abs/2407.01032) motivate counting failures left undetected across cutoffs. A real audit should reserve a random sample across apparent agreements, disagreements and withheld proposals. Preserve selection probabilities if estimating a population rate. [Kossen et al.](https://proceedings.mlr.press/v139/kossen21a.html) explain the bias of evaluating on selectively inspected cases. Do not infer an aisle-wide error rate from a list chosen for review.

## Try a separate package check

**Check a pack → Read sample label → Confirm digits.** A simulated cooler visit supplies the picture. The new plan for this exercise assigns Orange to B. Its label reader decodes an actual generated EAN-13 image representing Berry. Select **Check again**, read the other label, and confirm. Two different readings in one slot now require review. The second does not erase the first or complete the [separate visit exercise](inspection.md).

The example uses two invented codes in the [GS1 952 demonstration namespace](https://ref.gs1.org/guidelines/digital-signatures/#page=76). They have meaning only inside this example. The two modes reject each other’s codes.

**Your shelf** works without model credentials. Enter the fixture, active plan revision and up to 16 slots with one approved item each. Optionally load a Counts JSON from a photo survey and keep the relevant slots. Only the chosen zone labels and counts carry forward, plus a proposed fixture name when present. Enter the current mapping independently. Lock the plan. Save the blank list as JSON to take it to the shelf, or check immediately. Confirm the fixture, slot and revision before each reading.

1. Photograph one barcode at close range with the entire pattern visible. Alternatively use a keyboard scanner or type the digits. Check the decoded string against the pack before confirming. The local [ZXing reader](https://github.com/Sec-ant/zxing-wasm) accepts still JPEG, PNG and WebP. File limits are 16 MiB, 26 megapixels and 8192 pixels per side. A phone may use its camera picker. Desktop browsers may present a file chooser instead.
2. Use UPC-A or EAN-13 with a valid [check digit](https://www.gs1uk.org/sites/default/files/how_to_calculate_your_check_digit.pdf#page=3). A leading zero preserves UPC-A equivalence. Keep unknowns open. No decode or conflicting candidates require another input. A matching code supports the product type only. A wrong slot, moved label, old revision or an overlooked second barcode remains possible. The software cannot establish physical location or product authenticity.
3. **Save JSON** before leaving. Open it in either build. The plan is fixed for this list. Confirmed readings append in device time order, up to 96. The app replays each outcome, rejects inconsistent edits and flags imported history as unverified. This is a consistency check, without authentication or trusted time. Anyone could build a consistent file. Start a new list if the plan changes. The application neither updates a store system nor attributes an earlier look to the pack checked now.

The work stays in this tab until the user downloads a file. Both builds discard barcode pictures, file names and camera metadata. The static site fetches the reader module from its own origin on first scan. Survey counts, store names, dates and product codes may still be sensitive. Use non-personal identifiers and handle downloads accordingly.

## A separate test on 430 real photos

The [protocol](barcode-protocol.md) froze the reader and scoring before decoding. Across 427 labelled photos, the six-pass reader recovered **65** additional exact matches. It lost one previous hit because two candidate codes appeared. None of the remaining single readings disagreed with the supplied digits. The other 206 labelled photos produced no code. Manual entry matters.

| Camera group | Labels | Different codes | One pass | Six passes | Gained / lost | Mean hit rate by code, one → six |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dataset 1 | 214 | 36 | 141 | 188 | 48 / 1 | 60.1% → 79.7% |
| Dataset 2 | 213 | 27 | 15 | 32 | 17 / 0 | 3.3% → 5.9% |
| Both | 427 | 52 | 156 | 220 | 65 / 1 | 37.8% → 50.6% |

Three additional photos had empty reference files. One returned a unique code after six passes, while two remained unread. None was scored. The first pass already allows quarter turns. The others vary angles, scale and thresholding. The test does not isolate which change helped. The archive groups devices with and without autofocus. They also differ in hardware, resolution and framing. One code appears 38 times. The group results are neither independent store trials nor a causal estimate of autofocus performance.

The first archive file-count check caught 85 uppercase JPEG extensions. It stopped before a single call to the reader. After correcting that filter, the first complete run processed all 430 images in Chromium 159.0.8154.113. [Anonymous decisions](barcode-readings.json) and [recomputed results](barcode-results.json) preserve the split, anonymous code group and both outcomes. They cannot independently validate how the original reference digits were collected. The result measures this reader on old phone pictures. It says nothing about cashier-grade reliability, robot placement or the accuracy of Astra.

In the [development tests](../ui/packReader.test.ts) and separate generated stress cases we also tested damaged images and ambiguous codes. Some clear codes could be read while a tiny second code in the same picture was missed. This is why even a single read requires an explicit digit check.

### Reproduce

Run the first two commands with the [project environment](reproduction.md) for offline scoring. To repeat the browser trial, save the [publisher ZIP](https://artelab.dista.uninsubria.it/downloads/datasets/barcode/medium_barcode_1d/medium_barcode_1d.zip) in a private scratch directory. The last two commands use a fresh output path. JPEG decoders and canvas resampling can differ by browser. A changed decision fails the comparison.

```sh
python -m tools.barcodes.score
python -m pytest -q tools/barcodes
node tools/barcodes/run.mjs medium_barcode_1d.zip rerun.json
python -m tools.barcodes.score --rerun rerun.json
```

**Credit.** [ArteLab Medium Barcode 1D Collection](https://artelab.dista.uninsubria.it/downloads/datasets/barcode/medium_barcode_1d/medium_barcode_1d.html), Università degli Studi dell’Insubria, [dataset terms](https://artelab.dista.uninsubria.it/downloads.html), [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Alessandro Zamberletti, Ignazio Gallo, Moreno Carullo and Elisabetta Binaghi, [Neural Image Restoration For Decoding 1-D Barcodes Using Common Camera Phones](https://artelab.dista.uninsubria.it/res/research/articles/2011/2011_zamberletti_cvicta.pdf), 2011. We replaced codes with group numbers and derived the reader results. The original archive, pictures and digits are excluded. [Scanner software notices](../tools/packs/ZXING_NOTICE.txt).
