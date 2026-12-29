# How sensitive were the product locations?

**Exploratory analysis after scoring.** The [frozen comparison](recovery-protocol.md) found that Astra placed a point inside the target mask in all 47 scorable views. Every point still lands inside when shifted by up to five pixels in either direction on both axes. Some views share almost the same target position. Keeping one example of each closely matching mask leaves **36 hits in 36 views** from four recordings.

## Replay offline

From the repository root with the Python environment active, run

```sh
python -m tools.soup.robustness
```

The [checker](../tools/soup/robustness.py) verifies the digest of the [saved results](recovery-results.json), then reads only the held-out cases. It parses the original JSON answers and unpacks the binary masks with NumPy. It uses neither saved grades nor the primary scorer. It requires no photos, network or model calls. The output includes the recording and frame numbers for every repeated group.

Both visibility flags must be true. One target-recording view failed this check. Astra also withheld on all 48 draws from the six recordings without the target, eight per recording. These negatives are defined by recording membership. A competing product may itself be out of view.

## Could a small coordinate error change the score?

- Each of the 47 points was tested at all 121 integer offsets in the square from −5 to +5 pixels on each axis, including zero and the four corners. All **5,687** point checks passed. These are perturbations of the same 47 answers.
- The nearest non-target pixel centre was at least **7 pixels** away. The median distance was **√500 ≈ 22.36 pixels**. Distances are Euclidean on the 640 × 480 grid. Pixels just beyond each image edge count as outside. These margins describe the supplied masks, whose boundaries can differ from the physical can.
- Even a single fixed coordinate chosen after inspecting every held-out mask could hit at most **12 of 47**. This upper bound comes from adding the masks pixel by pixel and taking the largest sum.

## How much repetition is there?

All 1,081 pairs of visible masks were compared in original image coordinates. Fifteen pairs involving 18 views had an intersection at least 90% as large as their union. All occurred within a recording.

| Other products in target recording | Hits / visible | Excluded | Representatives |
| --- | ---: | ---: | ---: |
| Pudding box, easy | 11 / 11 | 1 | 11 |
| Pudding box, hard | 12 / 12 | 0 | 9 |
| Mustard and potted meat | 12 / 12 | 0 | 9 |
| Cleanser and pudding box | 12 / 12 | 0 | 7 |

In recording-name and frame order, keep the first mask and retain a later mask only if its overlap with every retained mask falls below 90%. Otherwise group it with the first matching representative. Four groups contain three views each, three groups contain two views each and 29 stand alone. This rule can depend on order. Matching silhouettes can hide differences in hands, lighting or label orientation.

The 36 representatives still share a product and a lab. Treating them as independent retail trials would overstate the evidence. The prompt named the product and provided a reference. A stronger follow-up would vary the camera, include similar-looking packages and test identical cans that swap places. A point on the correct product leaves the identity of a particular can unresolved.

The masks derive from [YCBMultiTrack](https://huggingface.co/datasets/tzuyuanlin/YCBMultiTrack) by Tzu-Yuan Lin and coauthors, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See the [source and credit details](recovery-protocol.md#credit).
