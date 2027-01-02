# How Sightline estimates gaze on this device

The local report answers one question. **Where in this picture does the selected model predict a target?** A point may fall on a shelf, a product in the shopper's hand or another visible object. The model can rely on head orientation and the scene even when the eyes are obscured. A bright spot alone cannot establish eye contact, attention duration or a product choice.

The local report leaves interaction fields empty because this model has no output for those tasks. The local process receives no Astra responses, product names, hand labels or reference gaze points. When available, the report keeps the head rectangle with the sample. The detector builds no identity record across visits.

## Choose a local model

In **Analyze**, choose a video and select **Gaze-LLE** or **PaGE** under **Local gaze**. Either can run alongside Astra. In the saved examples A and B you can switch between all three readings at the same moment. For a new recording, **Analyze again** creates another report without overwriting the first.

Gaze-LLE is the original local baseline. PaGE Small+ uses a DINOv3 scene encoder and a second encoder for the head crop. It processes the scene at 512 × 512 and the crop at 256 × 256. Both use the same Tinylens head boxes and acceptance rules. The threshold is a shared heuristic, with no retuning on the evaluation data.

Install PaGE with `uv run --frozen --inexact --extra page -m sightline.gaze.page --install`. For a compatible Intel GPU use the following command instead.

```sh
uv run --frozen --inexact --extra page --extra intel -m sightline.gaze.page --install --intel-gpu
```

Restart after setup. The [installer](../sightline/gaze/page.py) verifies pinned hashes for the [implementation](https://huggingface.co/Octopus1/PaGE/tree/7147c67c440a110f050eb1017de50c7a1925c496), configuration, license files and [self-contained weights](https://huggingface.co/Octopus1/page-vitsplus/tree/6f4a84a99d7be270bb1c72282e3c87d79cb744b1). Inference uses local files. CPU uses PyTorch FP32. In Intel GPU mode a verified [OpenVINO graph](../sightline/gaze/page_intel.py) uses FP16 with the head position as a separate input. Without this graph, PaGE runs on CPU. Set `SIGHTLINE_PAGE_CPU=1` to force CPU for PaGE only. The report records the device used.

**Check the public films.** With PaGE and the detector installed, run `python -m scripts.encounter_page --public-only` to reproduce films A and B without the private archives. Both sides are parsed with the current reading schema so an absent optional field and its default compare equally. Sample values and scores still have to match. This mode cannot write results.

**Check the full study.** Run `python -m scripts.encounter_page` with the original development inputs and Intel detector installed. It compares the CPU readings for films A and B and aggregate counts for the four real clips with [the recorded results](encounter-page.json). On this Intel Arc 140V, the GPU reproduced all 24 film sample decisions and cell positions and the same counts for all four recordings. Individual heatmap values can differ in FP16.

## From video to heatmap

1. Sightline makes a silent 12 fps copy. **12 samples** uses the same requested times as Astra, including the first and last frames. Native video can return a nearby confirmed frame up to 125 ms away. **Every frame** checks each frame of the local copy, up to 540 in 45 seconds. This can catch brief glances between samples. Each local prediction still uses a single image.
2. Tinylens detects the head on each sampled image. No marking is required. Multiple candidate heads make the sample unclear. If a detection is missing, optical flow from the immediately preceding and following frames must agree on the head box. The app never fills in a missing gaze point from another time.
3. Very small, severely cropped or low-detail head regions are withheld. Both models receive a full RGB picture and a box identifying the head. PaGE also receives a crop of that box. Each produces a 64 × 64 target map and an in-frame score.
4. A peak on the head is unclear. An in-frame score below 0.5 yields an offscreen estimate. A peak response multiplied by the in-frame score below 0.14 is too weak to plot. These thresholds are heuristics. The remaining samples contribute their winning cell centers, normalized to the picture width and height.
5. A separate OpenCV check matches widely distributed scene features with the first usable image. Two estimated shifts above 4% of the image dimensions set the local report’s `camera_moved` flag. Six stable matches and no shifts can give a stable result. If three samples in a row fail to align after the first usable image, a cut may have occurred and the check withholds a stable rating. Insufficient or conflicting evidence leaves motion unknown.
6. When either model flags movement, the [report viewer](../ui/encounters/camera.ts) compares 12 evenly spaced frames locally. It shows a warning only when at least two later frames have a similar displacement across six or more widely distributed patches relative to the opening frame. The displacement must exceed 4% of the frame. The viewer leaves saved readings unchanged. The heatmap stays available in screen coordinates. The optional QR shelf projection still uses the original, more conservative flag.

Use one shopper and a fixed camera. The detector can miss people, mistake an object for a head or switch subjects between samples. Similar packaging, moving foreground objects and low texture can also fool the camera check. A cut, a rapid pan or a zoom may leave too few matching patches for a warning. Check individual frames if the view changes.

Each plotted point has weight 12 divided by the number of scheduled checks, including offscreen and unclear frames. For a 12-second clip, 12 points at the same spot in **Every frame** produce the same intensity as one point there in **12 samples**. This keeps the color scale comparable between runs. The report saves the setting along with the results.

## What we checked

We ran the automatic Gaze-LLE pipeline on the four short camera recordings below using OpenVINO FP16 and the Intel GPU. Each row totals 12 samples. **These counts describe coverage.** The clips were selected for development and cannot establish general accuracy.

| Recording | Plotted | Offscreen estimate | Unclear | Background shift flagged |
| --- | ---: | ---: | ---: | --- |
| Snack shelf | 9 | 0 | 3 | No |
| Library shelves | 4 | 5 | 3 | Yes |
| Supermarket pointing gesture | 8 | 0 | 4 | No |
| Clothing display | 7 | 4 | 1 | No |

Only the supermarket example had scripted target coordinates. On the eight plotted frames the median distance to that target was **60.6 pixels** in a 640 × 480 image, ranging from 15.4 to 130.9 pixels. Four frames produced multiple candidate heads and stayed unplotted. These are related moments from a single 1.5-second gesture. The reference describes an instruction given to the participant. Actual eye movements were unmeasured.

For a controlled check, we also ran all [14 rendered shelf visits](../tools/scene/customer/README.md). The two openings each have a known target on a drink. On both openings the in-frame classifier favored offscreen at 0.000 and 0.667 seconds, so those points are absent from the heatmap. Each opening was reused across seven endings. Later points close to a moving hand cannot recover that missed opening. This failure is one reason to inspect individual samples before interpreting a full-clip heatmap.

We repeated the four recordings and the upper-look, lower-reach animation using CPU FP32. All 60 sample states matched the Intel GPU run, and the same cell won for each of the 34 plotted samples. Agreement between these two implementations does not validate the predicted targets.

## Reproduce the local check

Install the [local model and head detector](gaze.md#run-it). With those weights present, use the project Python environment and run this from the repository root. Replace the example path to test another clip you have permission to analyze.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from sightline.encounters.local import analyze
from sightline.encounters.models import sample_times
from sightline.media import normalize

with TemporaryDirectory() as folder:
    movie = Path(folder) / "silent.mp4"
    with Path("demo/customer/visit-A-reachB.mp4").open("rb") as source:
        clip = normalize(source, movie)
    result = analyze(movie, sample_times(clip.duration_ms), lambda *args: None)
    result.checked(clip.duration_ms, "local")
    for sample in result.gaze:
        print(sample.ms, sample.state, sample.x, sample.y)
```

The [offline tests](../tests/test_encounter_local.py) use generated textures, real video decoding, real optical flow and deterministic model substitutes. They require no weights or network. The implementation is in [local.py](../sightline/encounters/local.py) and [motion.py](../sightline/encounters/motion.py).

## Repeat the four saved runs

With both local models installed, run the following from the project root in the developer environment.

```sh
python -B -m scripts.verify_encounter_local --require-match
```

This [integration check](../scripts/verify_encounter_local.py) opens a temporary library, downloads each original from the in-process example route and submits it through the real upload endpoint. It checks the silent MP4 against the input fingerprint in the [published readings](../demo/encounters/video-study.json). Each job uses only Gaze-LLE. Sending the same start request twice must return the same report. The check restarts the app, compares the stored reports in full, requests part of each movie, then deletes the temporary reports and verifies that their unshared videos are gone. It uses no API key and leaves your History untouched.

On the reference Intel GPU with OpenVINO FP16, all four model inputs matched byte for byte. All 48 samples matched the saved records, including head boxes, abstentions and coordinates. The four runs plotted **7, 7, 4 and 4** targets out of 12 respectively. This measures repeatability on one machine. It does not establish that the predicted targets were correct.

To inspect differences across encoders or devices, omit `--require-match`. To check uploads without downloading model weights, add `--media-only`. A digest difference means the encoded files differ. A matching digest still allows small prediction changes across inference backends.

## Automatic local model on supermarket sequences

**How much of the heatmap can we trust?** On 421 labeled pictures, Sightline placed 224 points. Of these, **99 landed within 80 pixels of the assigned target**. That is 44.2% of the points drawn and 23.5% of the labeled moments. A constant guess at the center of the picture hit 34 times on the same 224 frames. A plotted point is useful evidence about a region. Check the original frame before naming a product.

### Results on the Intel GPU

The upload and local analysis ran end to end without manual setup for each scene. The [published counts](encounter-retail.json) come from OpenVINO FP16. All 42 sequences had some usable labels. Of 504 samples, 83 had no reference and were excluded. The 421 labeled moments break down into 224 plotted, 159 unclear and 38 offscreen estimates. Each assigned target was in the image.

| Estimate | Within 40 px | Within 80 px | Within 120 px | Median error |
| --- | ---: | ---: | ---: | ---: |
| Local model on all 421 labeled moments | 45 | 99 | 165 | — |
| Image center on all 421 | 20 | 80 | 170 | 141.9 px |
| Local model on just the 224 plotted moments | 45 | 99 | 165 | 88.0 px |
| Image center on the same 224 | 8 | 34 | 89 | 139.2 px |

The local model was closer than the center on 165 of the 224 plotted moments. Withholding a point has a cost. At the widest tolerance, the center guess matched five more targets overall because it always answered. We cannot assign a pixel distance to a missing point. The participant interval for the primary 99/421 result spans **14.1% to 33.3%**.

The report kept a head box at 289 labeled moments. It met the overlap criterion at 211 of 421 labeled moments and 158 of 224 plotted moments. A box can miss the reference because it is misplaced, covers a different amount of the head or follows another person. This check cannot determine which explanation applies.

**Does the moment matter?** After seeing the primary results we ran an exploratory comparison. We held each predicted point fixed and compared it with the assigned targets at every other labeled, plotted moment in its own sequence. Each point had equal weight. On 221 points across the 34 eligible sequences, the 80-pixel match rate was **43.9% at the original moment** (97/221) and **20.9% using the other moments**. The difference was 23.0 percentage points with a participant interval of +14.0 to +30.9. Head turns, body motion and visible objects can all explain some of this signal.

### CPU replication

The default CPU model and the Intel GPU version agreed on whether to plot a point, mark it unclear or flag it offscreen for **503 of 504 samples**. This check includes the 83 images without a reference. Both placed points on 241 frames. On 239 of those, they chose the same coordinates. The largest difference was 25 pixels.

On the 421 labeled moments, the CPU plotted 223 points and the GPU plotted 224. Both placed 99 within 80 pixels of the assigned target. Their agreement shows that this result was reproducible across the two backends on this computer. They can still agree on an incorrect answer.

### Evaluation plan

We wanted to know how often an unassisted upload places a point near a known target in a real store. This exploratory check reuses [Retail Gaze](retail-sequences.md), including people seen in earlier project studies. The reference is a target the participant was instructed to look at. Their actual eye position was never measured.

We fixed this procedure before scoring the current video pipeline.

1. Use all 42 indexed sessions from 11 volunteers. Preserve all 4,658 original JPEGs in their original order, including gaps in the annotations. Make one silent 640 × 480 H.264 clip per session, one JPEG per 12 fps tick. This artificial clock preserves indices. It cannot support claims about timing or dwell.
2. Submit each clip to the app’s normal upload endpoint in a disposable library. Request Gaze-LLE alone and leave its thresholds unchanged. Supply no head location, shelf calibration, gaze target or shop-specific hints. Keep the 12 samples per clip including the endpoints. Do not replace missing readings or change the sampling times to hit annotations.
3. Verify the normalized frame count, clock and ordering against the source before scoring. Save the predictions privately before opening the target annotations. Score samples with a known target. Count unlabeled opportunities separately, including any session with no sampled target. An offscreen or unclear estimate receives no credit on a labeled opportunity.
4. The primary measure is the number of plotted points within 80 pixels of the target divided by all labeled opportunities. This descriptive tolerance is 10% of the frame diagonal. Also show the same fraction among plotted estimates, median pixel distance and sensitivity at 40 and 120 pixels. Compare a constant image-center guess on the identical plotted subset and on all labeled opportunities.
5. Check whether the detected head overlaps the annotated one by more than 0.5 intersection over union, both on all labeled samples and among plotted estimates. Resample participants as clusters 2,000 times with seed 2026 for a descriptive 95% interval on the primary measure. Keep every person's sessions together. With 11 people these bounds are approximate.

This check evaluates automatic head selection and target placement on the same inputs. It does not compare Astra, predict a sale or measure a real-time eye tracker. The separate [moving shopper study](transfer-results.md) used a different sample schedule, supplied an initial box and scored shelf cells.

### Reproduce the supermarket check

Review the [dataset and preparation instructions](retail-sequences.md#reproduce) before obtaining the footage. After preparing the private cache and installing the models, run the two steps separately in the developer environment.

```sh
python -B -m scripts.encounter_retail predict
python -B -m scripts.encounter_retail score
python -B -m scripts.encounter_retail predict --cpu
python -B -m scripts.encounter_retail score --cpu
python -B -m scripts.encounter_retail compare
```

The [runner](../scripts/encounter_retail.py) sends each movie to an in-process test server. It starts Gaze-LLE with the standard report settings and verifies the frame clock against the original JPEGs. It checks the mean absolute RGB difference at every tick. The worst frame averaged 5.325 levels out of 255 after two encodes. MP4 duration rounding of one millisecond is allowed only when the sample times agree. Only the scoring step opens the reference targets. The private predictions stay in `.local/retail/automatic`. Adding `--cpu` to both commands selects CPU replication and keeps the results in a separate folder.
