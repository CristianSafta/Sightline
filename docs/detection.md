# Recovering from missed tracks

The original optical-flow tracker withheld 2,763 of 3,880 scored frames in the [Retail Gaze check](retail-sequences.md). The app lost the head early enough to make many later estimates impossible. Extending a stale box would create observations without evidence. A better candidate is to refresh the location from the current pixels and withhold it where the match is unclear.

## Candidate fixed before measuring its results

Use [Tinylens head-detector-base](https://huggingface.co/tinylens/head-detector-base/tree/811125ada0248e2fd2951efa7814a37c62c42072) on every frame. The model card identifies D-FINE with Open Images head annotations and an Apache-2.0 licence. The FP32 graph is verified by hash and runs locally in ONNX Runtime on two CPU threads. Use its documented RGB preprocessing at 640 × 640 and threshold of 0.4. Reject degenerate boxes and suppress near duplicates. Keep only positions for association. There is no face recognition or appearance matching.

Start with the same annotated box as the original tracker. For subsequent frames, choose a candidate near the extrapolated center with a plausible change in scale. Treat missing or ambiguous candidates as unknown. Stop trying to recover after roughly 0.8 seconds on the constructed clock. The [implementation](../sightline/gaze/detector.py) fixes all gates and the displacement update. This cannot guarantee that two crossing shoppers will never be confused.

Replay the same 42 sessions. Use intersection over union strictly above 0.5, scored over the same labelled frames after initialization. Count withholding separately. The diagnostic “any box” asks if any candidate met the overlap criterion, ignoring whether the tracker selected it. It uses the reference to evaluate the detector and cannot be used as a tracker. Compare the resulting downstream gaze decisions at the same fixed sample indices as the [sequence study](sequence-protocol.md).

This is an engineering follow-up motivated by a problem already observed on this dataset. The measurements describe the change on that dataset. A prospective test in new scenes is needed before making a deployment decision.

## Measured result

On 3,880 labelled frames after each starting box, the detector produced at least one candidate meeting the overlap test on 2,772 frames. Spatial association chose a matching box on 2,748. It returned a poorer match on 957 and withheld on 175. This yielded **70.8% hits across all frames**, compared with 21.1% for optical flow and 25.9% for a static first box. Of the 3,705 boxes returned by the detector path, 74.2% met the criterion. A tighter box can fail overlap without missing the correct head. The data cannot isolate identity switches from other localization errors.

The original tracker worked especially poorly late in a sequence. The new version returned matching boxes in 1,371 of 1,935 second-half opportunities, up from 78. The [original and updated gaze results](transfer-results.md) quantify how much translated into correct target assignments. The comparison used CPU detection and Intel GPU gaze inference.

## Runtime check

The optional Intel path compiles the same ONNX graph with OpenVINO at FP16. The setup self-test checks that an empty frame produces no candidates. We then ran both detector backends over all 4,658 original images in the 42 sessions and replayed the same association rule from identical seeds.

| Diagnostic | CPU · ONNX Runtime FP32 | Intel Arc 140V · OpenVINO FP16 |
| --- | ---: | ---: |
| Median detection time per image | 286.7 ms | 25.9 ms |
| 95th percentile | 450.6 ms | 40.7 ms |
| Matching boxes on scored frames | 2,748/3,880 | 2,748/3,880 |
| Correct target assignments | 173/579 | 173/579 |

Times include resizing, inference and box filtering. They exclude loading, graph compilation, JPEG decoding, tracking and gaze inference. Competing work included 3D rendering, with different levels of contention over time. These figures describe the runs on this laptop.

Agreement was imperfect. In 4,443 post-initialization frames, both tracks returned a box on 4,145 and only one returned a box on 71. Paired returned boxes had median IoU 0.997. Gaze-LLE on the same Intel GPU gave the same final decision including abstention on 663/672 samples. All nine differing samples lacked a reference. Pin the execution path within a comparison.

[CPU detections](detector-results.json) · [Intel comparison](detector-intel.json) · [Model setup](gaze.md) · [Reproduction](reproduction.md)
