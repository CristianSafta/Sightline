# How often does one head selection keep working?

**One head selection produced a good box on only 4.0% of second-half frames.** Across 42 Retail Gaze sessions, Sightline returned a box for 1,117 of 3,880 annotated images after the initial selection. Of those boxes, 818 overlapped the reference head by more than 0.5 intersection over union (IoU). That is **73.2% of returns and 21.1% of all opportunities**. The tracker withheld 2,763 boxes. Another 299 fell short of the overlap requirement.

| Sequence portion | Returned / scored | Coverage | Mean IoU on returns | Hits / returns | Hits / all |
| --- | ---: | ---: | ---: | ---: | ---: |
| First half | 854 / 1,945 | 43.9% | 0.711 | 740 / 854 (86.7%) | 38.0% |
| Second half | 263 / 1,935 | 13.6% | 0.346 | 78 / 263 (29.7%) | 4.0% |
| Overall | 1,117 / 3,880 | 28.8% | 0.625 | 818 / 1,117 (73.2%) | 21.1% |

**Does moving the box help?** Leaving the initial rectangle in place would pass on just 612 of the same 1,117 frames (54.8%). Tracking improves overlap when it returns a box. Across all 3,880 frames, always returning the initial rectangle would yield more hits (1,006 or 25.9%) along with 2,874 poor boxes. A shelf report should distinguish a withheld estimate from a returned box that has drifted away from the shopper.

The [aggregate report](retail-sequences.json) gives counts and intervals. Images from the same volunteer are related. Resampling the 11 volunteers with replacement 2,000 times, retaining all their sessions, gave a 95% percentile interval of **15.2–26.6%** for the overall hit fraction. This is a rough description of variation within a small study. It cannot predict performance in another store.

## What the test measures

1. Give the [unchanged tracker](../sightline/gaze/tracking.py) the first annotated box in each session. Use the same RGB-to-grayscale conversion as the local provider. Pass 10 fps to the tracker, which makes 15 consecutive misses exhaust its retry budget. This parameter follows the constructed video cadence. The JPEGs supply order only, so these results cannot establish elapsed time or dwell.
2. Advance once on every subsequent JPEG, even through gaps in annotation. Never correct or restart the tracker. Use later head annotations for scoring only. Exclude the seed, frames without references and all images before the seed from the denominator.
3. Compute IoU as the area shared by the predicted and annotated rectangles divided by their union. A hit requires **IoU > 0.5**. A missing estimate contributes to the denominator of hits per opportunity, and is omitted when measuring the quality of returned boxes.
4. Split each session at the midpoint in JPEG order between the first and last annotated frames. The exact midpoint belongs to the first half. Positions include unlabelled gaps. Pool frames across sessions for each result, so longer labelled sequences have greater weight.

The [dataset description](https://huggingface.co/datasets/Voxel51/retail_gaze/blob/08301f87f969d66676b2473ad1f7537513dee2fa/README.md) describes masked volunteers walking along stocked shelves and following scripted targets. The tracker assumes roughly constant head size and a stationary camera. These sequences stress that assumption. A manually supplied starting box avoids an initial detection problem. We used all labelled sessions across the supplied frame splits, with no fitting or tracker changes. This measures box overlap only. It provides no estimates of gaze, fixation, attention duration or performance on continuous camera footage.

## Source and alignment checks

The [authors’ release](https://github.com/PrimeshShamilka/RetailGazeDataset) documents 3,922 annotated images. We used original JPEGs from [Kaggle version 1](https://www.kaggle.com/datasets/dulanim/retailgaze/versions/1), listed as CC0 in the [dataset metadata](https://www.kaggle.com/api/v1/datasets/view/dulanim/retailgaze), and [pinned Voxel51 JSON metadata](https://huggingface.co/datasets/Voxel51/retail_gaze/tree/08301f87f969d66676b2473ad1f7537513dee2fa). The report records the input hashes, frozen tracker hash and runtime versions.

- The archive has 5,110 JPEGs across 46 folders. Four folders containing 452 images lack any annotation, so there is no box to seed. All 42 remaining sessions have a seed and at least one later label. Their 4,658 JPEGs have distinct file hashes.
- Every folder's numeric filenames start at zero and advance by four. All images have 640 × 480 dimensions and require no orientation change. We matched the one-based JSON frame numbers to this numeric order, including unlabelled frames. All 3,922 names matched the original records exactly once. All head boxes had positive area and lay inside the frame.
- We converted the JSON upper-left coordinates, width and height to pixel corners and compared each corner to the original annotation within 0.0000001 pixels. We then normalized the original corners by 640 horizontally and 480 vertically. These checks establish consistency across releases. They cannot independently verify a human annotation.
- Of 4,658 images, 173 precede the first label and 42 provide seeds. The remaining 4,443 advances include 3,880 scored images, 374 images in annotation gaps across 27 sessions and 189 after the last label.

**Why use the original JPEGs?** The [converted videos](https://huggingface.co/datasets/Voxel51/retail_gaze/tree/08301f87f969d66676b2473ad1f7537513dee2fa/data) decoded to 4,618 frames. Forty of 42 videos were one frame short, leaving 33 annotated positions beyond the decoded lengths. For each shortened clip we compared all possible single omissions from its JPEG sequence. We minimized total absolute pixel error between the two sequences using 80 × 60 grayscale thumbnails. In all 40 cases, dropping the final JPEG uniquely minimized the error. The tracking benchmark retains all original frames.

## Reproduce

From the project root in PowerShell, use the project's locked Python environment. The preparation step downloads approximately 784 MB and needs about 1.6 GB of local storage including the extracted JPEGs.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
.\.venv\Scripts\python.exe scripts/retail_sequences.py --prepare
.\.venv\Scripts\python.exe scripts/retail_sequences.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_retail_sequences.py
```

The [script](../scripts/retail_sequences.py) verifies the source checksums and reads the original serialized annotations with a primitive-only opcode reader. It never executes dataset code. The default report is `.local/retail/retail-sequences.json`. Use `--output docs/retail-sequences.json` to regenerate the public aggregates. Preparation fetches public data. Evaluation runs locally on one OpenCV thread, with no model calls or uploads.

To reproduce the separate frame-count and alignment check, run `.\.venv\Scripts\python.exe scripts/retail_sequences.py --audit-videos` after preparation. This optional check downloads about 45 MB and prints aggregate counts.

For a separate blind study, `sessions()` reads a private head-only index. Each frame exposes a local key, an ordinal, the optional normalized head corners and `rgb()`. Freeze predictions before calling `targets()`, which returns normalized image coordinates keyed by labelled frames only. The tracking test never calls it. Keep source images, identifying keys, head boxes, trajectories and matched rows under the ignored `.local/` directory. The published [reader choices](sequence-choices.json) contain ordered zone decisions without names or source keys. Anyone who has the same dataset and sampling code can align these decisions to the source.
