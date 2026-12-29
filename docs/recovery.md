# When the tracker loses a product

A can turns, a hand covers the label and the original print stops matching. **Could we locate the product in a fresh picture?** In this experiment GPT-6.3 Astra pointed to the right can in **47 of 47** scorable test views and withheld on **48 of 48** draws from recordings without it. Four recordings supply all the positives. They show one distinctive red and cream can in the same lab. Some frames repeat nearly the same view. This result supports testing a second inspection on a shelf. It cannot establish that a particular can came back.

Open **Actions → Shelf changes → Find a real can**. In picture 39, choose **DINOv2**, then **Mask**. The reader selected a rectangular tin. **Astra** and **Colour** found the soup can to its right. Try **OWLv2**. The detector picked the soup from a description and the wrong tin from a photo. In picture 22 the label has turned away. Astra and both detector modes located the product. Picture 27 has no soup can. The print and colour readers still proposed a location.

## What failed before the test

On the development recording, the [browser tracker](../ui/productTrack.ts) followed a 32 × 22 pixel print selected once in the first image. We reduced every RGB image to 320 × 240 before calling the same tracker with Node. Its only 163 reports, frames 0 through 162, repeated the original position (332, 317). All were on the can. The largest displacement of the can’s reference origin in this interval was 0.37 mm by the publisher’s pose estimate.

Both object visibility flags were true in 1,228 of 1,420 frames, including **1,065 after the last report**. The can may be showing a different side. To check the original detail separately, we back-projected its centre at a median depth of 838 mm and moved the point with the measured rigid pose relative to the first frame. In 644 images, both flags were true, the projected point’s 5 × 5 neighbourhood was inside the mask and the median of at least five valid depths there was within 12 mm of its expected depth. The tracker reported in only 163 of those images, all within half a source pixel of the projection. There were 481 plausible views of the point without a report. A consistent depth alone cannot establish that the print was readable. [Measurements](recovery-motion.json) · [projection code](../tools/soup/evidence.py)

## Held-out views

We fixed the [sampling and scoring rules](recovery-protocol.md) before reading the ten other recordings. We drew one RGB image per time bin, 12 in each of four recordings with the product, eight in each of six without it. An empty table also counts when drawn from a recording without the target. One of the 48 target-scene images failed the visibility check. Only the constant point produced a location there. We excluded that picture from both denominators and counted it when simulating requests.

| Method | On target / 47 | Misplaced | Withheld on visible target | False claims / 48 | Correct / submitted locations¹ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Always point at the original place | 11 | 36 | 0 | 48 | 11 / 95 |
| Largest matching colour region | 36 | 4 | 7 | 13 | 36 / 53 |
| DINOv2 print match | 37 | 9 | 1 | 41 | 37 / 87 |
| GPT-6.3 Astra in Codex | 47 | 0 | 0 | 0 | 47 / 47 |

¹ Among scorable pictures only. Both paired comparisons against the appearance readers had zero local-only successes. The two local readers together lacked a correct location on six of the 47 targets. No reader returned an invalid answer.

| Recording with soup | Visible | Colour hits | DINOv2 hits | Astra hits |
| --- | ---: | ---: | ---: | ---: |
| Pudding box, easy | 11 | 8 | 11 | 11 |
| Pudding box, hard | 12 | 10 | 10 | 12 |
| Mustard and rectangular tin | 12 | 8 | 4 | 12 |
| Cleanser and pudding box | 12 | 10 | 12 | 12 |

Eight of the nine misplaced DINOv2 points came from the third recording. The [full results](recovery-results.json) give the scene, frame, per-reader score, point, grade, raw Astra reply and every paired and per-recording count. The saved mask is a 640 × 480 binary array packed by row, most significant bit first, compressed with zlib and encoded as Base64. Scoring uses one pixel on the product’s supplied mask. It gives no credit for nearby guesses. The masks themselves can be imperfect.

**Information matters.** Every fresh Codex reader saw the full reference, the label coordinates, the category “tomato soup” and one full query. The [local methods](../tools/soup/finder.py) use a region from the same initial image. Colour finds a point deep inside a connected region. DINOv2 computes whole-image features, pools the initial label and seeks a matching detail on a 32 × 24 grid. Neither local reader uses the product name. Both cutoffs were chosen on development pictures. The comparison measures these complete methods. It cannot tell us whether Astra needed the reference, whether a different detector would match it or whether any model saw this public object in pretraining.

The 16 separate development queries include 14 scorable appearances. DINOv2 and Astra found 14, colour found 12. Two failed the flags, including a sliver on which Astra still placed a point. These queries stay out of the held-out result.

## Would the product name help a local detector?

We added [OWLv2](https://huggingface.co/google/owlv2-base-patch16-ensemble) after seeing the first experiment. We [fixed the two settings](owl-protocol.md) before running this detector. Both use the same scene encoder. One accepts the best point for a description at a score of 0.10 or higher. The other uses a 56 × 89 picture of the whole can and a cutoff of 0.90. Scores have different scales.

| Input to OWLv2 | Located / 47 | Misplaced | Withheld on visible | False claims / 48 |
| --- | ---: | ---: | ---: | ---: |
| “red and cream tomato soup can” | 40 | 3 | 4 | 16 |
| Whole can image | 39 | 8 | 0 | 33 |

All 16 text-mode false proposals came from three recordings containing a rectangular tin. The count identifies the recordings. We did not label which object each mistaken point landed on. Both modes withheld on the uncertain picture. On three CPU threads, evaluating the two modes together took 10.09 seconds at the median and 11.38 seconds at the 95th percentile, after setup. There is no matched Astra timing here.

At these settings the name was more useful. The preference depends on the cost of a false claim. Searching cutoffs **after seeing the outcomes**, with zero proposals on recordings without the can, the image mode could locate up to 23 cans with two misplaced points and the text mode 11 with none. Also ruling out misplaced points lowered the image maximum to 20. These are [upper bounds on this dataset](../tests/test_clip_reader.py). Astra had both a reference and the product name. This comparison cannot assign its advantage to either cue. The [carton experiment](cartons.md) tests how names fare among similar variants.

## Should a second reader check only the gaps?

| Replay rule | Second calls / 96 | Located / 47 | Misplaced | Withheld on visible target | False claims / 48 |
| --- | ---: | ---: | ---: | ---: | ---: |
| DINOv2 first, ask Astra on abstentions | 9 | 38 | 9 | 0 | 41 |
| Check DINOv2 proposals with Astra, keep the local point within 32 px | 87 | 34 | 0 | 13 | 0 |
| Colour first, ask DINOv2 on abstentions | 43 | 37 | 9 | 1 | 41 |
| Colour first, ask Astra on abstentions | 43 | 43 | 4 | 0 | 13 |

The first rule preserved every bad proposal. The second gave up three correct DINOv2 locations. The [two colour-first comparisons](recovery-routing.md) sent exactly the same pictures to the second reader. These are simulations over saved independent answers. They measure neither deployed latency nor cost.

**Exploratory check.** After scoring, raising the similarity threshold from 0.40 to 0.75 left 24 correct locations and no false proposals. Asking Astra on the other 72 pictures would have kept the complete Astra result here. Try the slider under the results table. This threshold needs a test on new products and cameras. The [independent mask audit](recovery-audit.md) also tests five-pixel perturbations and repeated views. A greedy overlap filter retains 36 positives, all correctly located. These still come from four recordings.

## Reproduce

With the standard [project environment](reproduction.md), replay the saved answers, verify the 113 previews and recompute the post hoc checks without any downloads or model calls.

```sh
python -m tools.soup.score
python -c "from tools.soup.gallery import verify; print(verify())"
python -m tools.soup.diagnostic
python -m tools.soup.robustness
python -m tools.owl.replay
python -m pytest -q tools/soup tests/test_soup_robustness.py
```

To compare against the **original inputs**, run the following in order in a fresh working copy. The downloader reads only the required sections of the pinned archive, about 0.85 GB plus local extractions. Each accessed ZIP member is checked against the directory. This does not verify the entire archive.

```sh
python -m tools.soup.source solo
python -m tools.soup.cases solo
python -m tools.soup.cases held
python -m tools.soup.cases truth
python -m tools.soup.source_check
python -m tools.soup.evidence
python -m tools.soup.diagnostic --source
```

The final two commands need Node 24. To repeat local inference, install the project’s optional local dependencies and [verified DINOv2 weights](../sightline/gaze/weights.py). The following check tolerates score differences up to 0.00001 and requires identical locations. Different CPU kernels could move borderline cases. All intermediate files stay under `.local/ycb`.

```sh
python -m tools.soup.score --local solo
python -m tools.soup.score --local held
python -m tools.soup.source_check --local
```

The recorded Astra run used one new context per query, one prompt read, two ordered image views and the first final reply. We matched these paths, commands, replies and model names to 112 local session records. We omit session identifiers and private logs. The replay checks the saved evidence. It cannot independently attest the hosted service or guarantee a repeat answer. Nothing here requires a paid API key.

## Source and changes

Tzu-Yuan Lin, Ho Jae Lee, Kevin Doherty, Yonghyeon Lee and Sangbae Kim, [Point2Pose](https://point2pose.github.io/), [YCBMultiTrack real split](https://huggingface.co/datasets/tzuyuanlin/YCBMultiTrack/tree/a2c55bf57fbbe7820275a0c34af4b88276448580), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [preview manifest](recovery-media.json) maps all 113 images to source frame numbers and digests. Inference used original PNGs. The public previews omit the top 96 rows and use WebP quality 82. The app overlays saved points and masks separately. The interval and mask summaries derive from the original annotations.
