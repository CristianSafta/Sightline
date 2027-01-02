# How fine a shelf grid can the local model support?

Given a retail image and the shopper's annotated head box, can a model assign the indicated product to the right part of a marked shelf? The original study measured [Gaze-LLE](gaze.md). We added a matched PaGE run and the archived Astra responses on those same 512 photographs. This measures agreement with instructed targets. It cannot establish video tracking performance, attention duration, purchase intent or actual eye fixation.

## Comparing all three models

In **Experiments → Explore the benchmark**, the three-way comparison starts with the 375 photographs that all three methods answered. Choose **Astra vs Gaze-LLE** to recover the original 395-photo comparison. The filters change the denominator because the models withheld different answers.

| Method | Answers across 512 | Exact hits on 375 shared answers | Exact hits across 512 | False shelf assignments among 195 outside targets |
| --- | ---: | ---: | ---: | ---: |
| Astra · Codex | 511 | 263 (70.1%) | 352 | 26 |
| Gaze-LLE | 396 | 223 (59.5%) | 239 | 34 |
| PaGE ViT-S+ Distill | 484 | 230 (61.3%) | 274 | 45 |

**PaGE answered more often than Gaze-LLE.** It delivered 35 additional correct answers overall, along with 11 additional false shelf assignments. On the 376 images both local models answered, PaGE had seven more exact hits. The 95% interval for PaGE minus Gaze-LLE spans −1.9 to +5.8 percentage points. This study cannot establish an exact-cell winner between the two local models.

We also measured the distance from each local model's raw heatmap peak to the instructed target, including every withheld prediction. On axes normalized to 0–1, mean Euclidean distance fell from 0.168 for Gaze-LLE to 0.152 for PaGE. A closer point can still cross a shelf boundary. Astra returned categories in this study, so it has no matching point-distance score.

### Reproducing the PaGE comparison

After [reproducing the original GOO-Real run](reproduction.md) and installing PaGE, run `python -m scripts.page_retail` with `SIGHTLINE_DEVICE=cpu`. The [scorer](../scripts/page_retail.py) verifies the source shards, ordered annotations and archived decisions. PaGE receives only the original RGB image and head box, the same inputs as Gaze-LLE. Astra's recorded inputs had the head and shelf grid marked on the image.

Both local models use the existing 0.5 in-frame and 0.14 combined evidence thresholds. A peak on the head also withholds the prediction. The score scales can differ between models. We kept the rule fixed throughout. The [aggregate results](page-retail.json) include the 60-photo pilot, 452-photo follow-up, grid confusion counts, model-specific answer counts and paired differences from 10,000 participant resamples. Per-image data stay under `.local/bench`. The PaGE run used PyTorch FP32 on four CPU threads. Timing was collected under a different system load from the original run.

## Original Gaze-LLE findings

**The local estimator is more useful for distinguishing bays than identifying a precise shelf cell.** On 512 held-out images it returned 396 answers (77.3% coverage). Of those answers, 317 correctly identified whether the target was on the marked bay. With six zones, just 104 of 227 answered on-bay photographs landed in the exact zone. That leaves considerable room for improvement before using the estimates for merchandising decisions.

| Grid, rows × columns | Correct including off-bay | 95% interval | Head-box control | Correct on answered on-bay images |
| --- | ---: | ---: | ---: | ---: |
| 1 × 1 | 80.1% | 73.1–86.4% | 65.7% | 182 / 227 (80.2%) |
| 1 × 3 | 63.9% | 56.3–71.5% | 42.4% | 118 / 227 (52.0%) |
| 2 × 1 | 72.2% | 63.8–80.7% | 51.0% | 151 / 227 (66.5%) |
| 2 × 3 | 60.4% | 52.4–68.7% | 38.4% | 104 / 227 (45.8%) |
| 4 × 4 | 47.7% | 40.5–55.6% | 38.4% | 54 / 227 (23.8%) |

The 2 × 3 result illustrates why coverage and class balance matter. [The matrix and complete report](gaze-results.json) contain 239 exact hits among 396 answers. Of these, 135 hits were off-bay. A rule that always says off-bay would get 169 of those 396 cases right (42.7%), beating the head-box control on this grid. Among all 317 on-bay references, including withheld estimates, the system delivered only 104 correct cells (32.8%).

- **Missed evidence.** Among 116 abstentions, 60 had low in-frame scores, 38 placed the target on the person's head and 18 fell below the remaining strength threshold. The model withheld 90 of 317 on-bay targets and 26 of 195 off-bay targets.
- **False attribution.** The model assigned a shelf cell to 34 of 195 off-bay targets (17.4%). A customer looking at a neighboring bay can still inflate the displayed totals.
- **Spatial bias.** In the rightmost column of the 2 × 3 grid, 31 of 67 targets were withheld and only 8 of the 36 remaining ones got the exact cell right. A low tally there can reflect camera and model limitations. Independent labels are needed before interpreting the difference as behavior.
- **Threshold tradeoff.** Raising the evidence cutoff from 0.14 to 0.40 improved exact accuracy among answers from 60.4% to 67.7%, while coverage fell from 77.3% to 30.3%. Raising it to 0.50 reduced both. The score does not guarantee accuracy.

The recorded run used PyTorch 2.16.0 CPU with three threads on an Intel Core Ultra 7 256V. Median inference took 2,359 ms per image and the 95th percentile took 9,028 ms. Other work, including 3D rendering, ran concurrently and the process priority changed during the run. These are observed timings under contention. Use a dedicated machine and a representative workload for capacity planning.

## Protocol

The [GOO paper](https://arxiv.org/abs/2105.10793) describes a mock grocery setting in which volunteers were asked to look at specific items. We used the [authors' data release](https://github.com/upeee/GOO-GAZE2021) through a [pinned GOO-Real snapshot](https://huggingface.co/datasets/markytools/goorealv3/tree/ac7a9a5369490e6a7106797c4de25967b176a978). The local benchmark publishes aggregates. Images, source annotations and raw local predictions stay out of version control. The separate paired study includes ordered Astra choices without names or source filenames. Its deterministic sampling procedure allows anyone with the dataset to reconstruct the alignment.

| Use | Rows | Participants | Source |
| --- | ---: | ---: | --- |
| Mark the shelf, check the estimator and fit a simple control | 569 | 30 | Shard 0, `oneshot` |
| Evaluate the frozen procedure | 512 | 30 | Shard 3, every `testdense` record |

Shard numbers are zero-based. This is a subset of the public release. The script checks for overlap in participant numbers and aborts if it finds any. The first 96 development photos served as a pilot. We fixed the layout, thresholds and control before scoring held-out photos. The volunteers differ between the two groups. Both groups share camera setups and a staged store, so this experiment cannot establish performance in a different store.

1. **Mark the shelf.** In each of the two camera views, mark four corners of the right-hand bay using development photos only. Reuse that quadrilateral for every test image from the same camera. A homography rectifies it into a unit square. The grid denotes equal fractions of that plane. Its boundaries may cut across products or physical shelf boards. The lower-right corner in camera 0 is clipped at the image boundary.
2. **Prepare the reference.** The [annotation format](https://github.com/upeee/GOO-GAZE2021/blob/master/dataset/gooreal-download.txt) uses 640 × 480 coordinates for 1920 × 1080 photographs. Normalize x and y separately by 640 and 480. Project the annotated target into the same grid as predictions. A target outside the quadrilateral counts as `off`, including products on the neighboring bay.
3. **Estimate the target.** Give Gaze-LLE the RGB image and last annotated box, which marks the head. Target coordinates, product boxes, grid labels and participant IDs never enter inference. Using manual head annotations removes tracking errors from this test and makes it an easier task than raw video.
4. **Allow abstention.** A peak within the head, an in-frame score below 0.5, or a peak response times in-frame score below 0.14 yields `unknown`. Hold the rule constant across all layouts. The sweep varies the product-of-scores cutoff while keeping the other two checks fixed. A zero cutoff still permits abstention. Scores are uncalibrated.
5. **Compare against geometry alone.** For each image, find the 15 nearest development examples from the same camera using only head-box center, width and height. Standardize those four values using the camera's development data. Assign the most frequent reference zone among the neighbors. A tie favors the label seen first in distance order. Compare this control on exactly the cases the model answered. The control has access to shelf-specific labels during setup.
6. **Account for repeats.** Sample whole participants with replacement 2,000 times using seed 2026. Take the 2.5th and 97.5th percentiles of the resulting accuracy values. These approximate 95% intervals reflect participant variation within the selected scenes. They do not account for different stores or uncertain instructions.

## Reading the results

| Metric | Calculation |
| --- | --- |
| Coverage | Answered photographs divided by all photographs. Both a zone and `off` are answers. |
| Accuracy | Exact hits divided by answers, including correctly identified `off` cases. |
| On-bay accuracy | Exact hits on answered photos whose reference is on the marked bay, divided by those answered on-bay examples. An incorrect `off` prediction counts as a miss. |
| False shelf attribution | An assigned zone when the reference is outside the bay, divided by **all** off-bay references, including abstentions. |
| Warm inference latency | Time from a decoded RGB array and head box through preprocessing, network and peak extraction. Excludes image decoding, model load, warm-up, optical flow and database writes. |

The report includes confusion counts with reference labels down rows and predictions across columns. The final column is `unknown`. The final row stays empty because each reference here has an annotated product. The same model output can be reassigned to each grid without rerunning inference.

## Reproduce

From the project root, run the following commands. The benchmark downloads two checksum-verified Parquet shards totaling about 984 MB in addition to the 359 MB of model weights. It uses the CPU provider directly, independent of the interactive server's device setting.

```sh
uv run --extra local --group bench scripts/setup_gaze.py
uv run --extra local --group bench scripts/benchmark_gaze.py --threads 3
```

Results go to `.local/bench/gaze-results.json`. Use `--output docs/gaze-results.json` to replace the checked-in report after review. The held-out sweep and participant resampling use the same labels for each grid. Any new thresholds selected after reading this report would need a fresh evaluation set.

## Sources

- Henri Tomas et al., [GOO, a dataset for gaze object prediction in retail environments](https://arxiv.org/abs/2105.10793), CVPR Workshops 2021. [Data record](https://doi.org/10.5281/zenodo.5795240).
- Fiona Ryan et al., [Gaze-LLE, gaze target estimation via large-scale learned encoders](https://arxiv.org/abs/2412.09586), CVPR 2025. [Model implementation and credits](gaze.md).
