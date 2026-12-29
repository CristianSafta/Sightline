# Which machine is this?

V09 and V12 agree on all 44 numbered selections with XML boxes. All 44 centres land closest to the corresponding selection after registration. Yet the two views have **different markings** on the glass and on the chassis. V06 matches both markings on V09 and lacks one of its annotations. Selection 44 visibly contains a pack in both views.

This is a check on what an image match can establish. A reviewer still needs to confirm the fixture before treating a new view as a revisit. These files contain no verified machine register, placement plan or confirmed change events.

## Reproduce the comparisons

Run from the repository root in the project environment.

```sh
python -m scripts.fixture_check
python -m scripts.fixture_check --emit
python -m scripts.fixture_check --originals PATH_TO_PAIRS
```

- The first command checks the two local input files and recomputes the [public report](../../docs/fixtures.json) from anonymous measurements. It needs NumPy and no source photos.
- `--emit` prints the regenerated JSON to standard output without reading the published report. Whitespace may differ.
- `--originals` also rebuilds the measurements. Supply a local directory containing the **twelve exact JPEG/XML pairs** named in [manifest.json](manifest.json), with lowercase `.jpg` and `.xml` extensions. Use originals you are entitled to access through the [authors' dataset links](https://github.com/tobiagru/ObjectDetectionGroceryProducts#holoselecta). Only product photographs and annotations are needed. Leave out participant data. The program reads only the named files, verifies SHA-256 of each whole file before processing, and makes no network requests. Re-encoding or editing XML changes its file digest.

The full run reproduced the frozen measurements with Python 3.12.14, NumPy 2.5.5 and opencv-python-headless 4.14.0 on Windows. OpenCV feature matching, fitting and decoding may vary across builds. The original-file check requires an exact match and reports disagreement. The public replay uses frozen fits to avoid that dependency.

## What was derived

This exploratory slice follows the twelve filenames in manifest order, V01 through V12. The authors supplied product boxes and names. We assigned numbered selections, inspected markings and chose six shelf rails after seeing these views. These manual judgments remain inputs to both checks. [reproduce.py](reproduce.py) rebuilds [measurements.json](measurements.json), and [report.py](report.py) computes the comparisons.

**Selection map.** We transcribed the 53 printed selection numbers by row, counting the double offer at 13 once. Seven selections have no XML box in this slice. The manifest records these under `never_annotated` and additional omissions per view under `also_unannotated`. We inspected the views and their geometry to establish these masks. An unannotated position has unknown contents. The left advertisement, glare, coils and rear-facing packs complicate visual inspection. For example, a pack is visible at 22 in V01 and V12 even though 22 has no annotation in any view.

**Centres and labels.** For each view, sort boxes by vertical centre, take the expected count in each row after omissions, then sort that row left to right. Assign the retained numbers in the printed order. Each `boxes2` entry holds `[xmin + xmax, ymin + ymax, label]` in that order. Divide the first two values by two with no one-pixel correction. The origin is top left, x increases rightward, y downward. The report gives fractions of the native 3456 × 4608 dimensions.

Full XML names receive P aliases in first-appearance order. The text after the last underscore receives S aliases the same way. The 524 boxes have 45 distinct full names but only 40 suffixes. Two suffixes on 24 boxes fail the GTIN check digit. Four suffixes map to multiple full names, affecting 80 boxes in total. We compare complete XML labels. Agreement can still reflect a repeated annotation error. At 21 in V06, V07 and V09 the visible flavour wording appears to disagree with the XML.

**Fixture evidence.** A local decoder tries up to four hand-tuned search windows relative to the box at 24. It compares readings for equality in memory and discards them. No decoded strings, links or digests of readings are retained. Letters A through G mark equal readings in first-appearance order. Null means unreadable in V05 and V10. Readability here depends on the exploratory window choices. A sticker may identify a payment endpoint, move, or be shared.

We also compared a separate printed chassis marking by eye on four views. V06 and V09 agreed (M1). V07 (M2) and V12 (M3) each differed from both M1 and each other. Elsewhere null means unchecked. This was a second visible cue in the same photographs, with no blinded adjudication or independent machine registry.

**Registration.** V01 is the common geometric reference. In the manifest each rail is `[x1, y1, x2, y2, vertical half-width]` at display width 2752. Multiply all five values by 3456 / 2752. Detect SIFT on half-resolution greyscale images and double keypoint coordinates. Restrict reference keypoint centres to these six bands, then match to the entire candidate view using FLANN and a distance ratio below 0.78. Descriptor regions can extend beyond a band. Fit a homography with a 15-native-pixel RANSAC threshold and require inliers on every rail. The fit uses no product coordinates or sticker groups. Only point coordinates are transformed.

## Read the report

[Schema version 1](../../docs/fixtures.json) covers each of the 66 unordered pairs once, in ascending view order. For each jointly annotated number, project its first-view centre using `H(second) × inverse(H(first))`. In `projected`, each entry gives `[selection, x fraction, y fraction]` in the second view.

- `shared` counts jointly annotated numbers. `only_first` and `only_second` list one-sided annotations. `different_labels` lists unequal full names among shared numbers.
- `raw_nearest` and `projected_nearest` count which first-view centres are closest to the matching selection among **all** second-view centres, using Euclidean distance in native pixels. Each query is independent. A target can be selected more than once. The corresponding `*_misses` arrays list incorrect matches by first-view number.
- Each median measures error to the assigned counterpart, regardless of which centre was nearest. Compute at native precision before rounding to 0.1 pixel. Displayed projections are rounded to six decimals, introducing up to 0.0029 pixel of additional error.
- `by_sticker` separates 3 equal, 42 different and 21 unresolved pairs. All 129 shared selections in the equal group and all 1,785 in the different group align after registration. Thirteen different-marking pairs also match on every shared label. Pairs reuse images and selections. These counts describe this sample and cannot estimate field performance, product detection accuracy or change detection accuracy.

## Attribution

Derived from Klaus Fuchs, Tobias Grundmann, Mirella Haldimann and Elgar Fleisch (2020), [HoloSelecta Dataset, version 1](https://data.mendeley.com/datasets/gz39ggf35n/1), Mendeley Data, [doi:10.17632/gz39ggf35n.1](https://doi.org/10.17632/gz39ggf35n.1), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The derived files retain anonymous label equivalences, selection maps, point measurements, inferred groups and pair statistics. Original photos, XML, product names and machine markings are omitted.

See the authors' [data paper](https://doi.org/10.1016/j.dib.2020.106280) for the collection procedure and [related study](https://doi.org/10.1016/j.future.2020.07.014) for the original research context.

