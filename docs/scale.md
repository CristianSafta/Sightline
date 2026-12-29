# Can the QR cards catch a wrong shelf size?

An operator enters a shelf five percent too large. All four points still project to within **0.15 pixels RMS**, but the [camera estimate](spatial.md) shifts from 0.26 cm to 16.73 cm away from its true position. Four points can pin down the outline without settling its physical size. The square of black ink on each card offers a second length to check.

## Try it in 30 seconds

Open **Explore 8 photos → Auki calibration → Scan four QR cards**. The offline file opens on the eight photos. Compare **Measured shelf** with **Preview +5%**. Each printed field measures 126 mm. Chrome reads 125.7 mm along both axes at the measured shelf size. At the larger size the same pixels imply 131.9 mm horizontally and 132.0 mm vertically. Expand **All four cards** to see local differences.

![Auki QR Lab finds four markers and compares the apparent size of each QR square with the measured print](images/ink-scale.png)

## With your own camera

1. Print [the four cards](../demo/registration/Sightline-cards.pdf). Measure the side of the actual **21-module ink square** from its outer edges. Exclude the white border. Check that the four squares are the same size. The design is 126 mm on a 174 mm card. Printer scaling can change both.
2. Mount the centres on the corners of one flat rectangle and measure its width and height **between centres**. Photograph all four cards at once. Keep the camera fixed while you take them down.
3. Start a **Photo survey** and select **Use QR cards**. Load the setup picture. Expand **Check shelf dimensions against the cards** and enter the two shelf measurements in metres and the ink measurement in millimetres.
4. If the sizes disagree, remeasure and inspect the four edges, camera and mounting. The check shows the discrepancy without changing the marks. Only **Apply four corners** transfers the proposed grid. Replacing the photo clears the measurements. The scanner runs in the tab.

## Controlled experiment

The [plan](scale-protocol.md) fixed the views, controls and scoring before measuring the edges. All pictures come from one synthetic aisle. We projected the four diagonal intersections to the corners of a 1,440 × 760 mm rectangle, mapped all 16 detected vertices through that transform, then estimated each square's extent along each shelf axis from the two pairs of opposite edges. Combining their horizontal or vertical components by Euclidean length keeps the result invariant to in-plane rotation of an ideal square. Each axis uses the median of the four cards. The computation needs no camera intrinsics or true rendered positions.

| View | Width error | Height error | Largest absolute edge error | Width and height errors with +5% dimensions |
| --- | ---: | ---: | ---: | ---: |
| [Front](../tools/scene/scale/front.png) | +0.16% | −0.55% | 2.70% | +5.17%, +4.42% |
| [Left](../tools/scene/scale/left.png) | −0.33% | −0.21% | 1.11% | +4.66%, +4.78% |
| [High](../tools/scene/scale/high.png) | −0.31% | −0.22% | 0.71% | +4.68%, +4.77% |

All three new views decoded. On every changed axis the discrepancy landed closer to the intended ±5% than to zero, including width-only and height-only changes. Every unchanged axis stayed inside ±2.5%. The midpoint is an experimental scoring rule. A field tolerance would need measurements from real installations.

The [previous scan study](markers.md) contributes one more viewpoint. Nine of twelve size and compression variants decoded, with the same pattern on every accepted view. The three 480-pixel variants and all six missing or duplicate controls yielded no measurement. Changing the entered size rescales the same rectified coordinates by construction. These comparisons are paired arithmetic on four camera views.

## Three ways to fool the check

| Control at the front camera | Result | What to check |
| --- | --- | --- |
| [Printer at 95%](../tools/scene/scale/small.png) | With the design size, errors were −5.38% and −5.05%. Entering an oversized shelf as well left only **−0.65% and −0.31%**. | Measure the print. With the correct 119.7 mm and shelf, errors were −0.40% and −0.06%. |
| [Only top left at 90%](../tools/scene/scale/one-small.png) | Overall errors of +0.14% and −0.69% hid a **10.76%** individual edge error. | Inspect each card as well as the median. |
| [Top right 40 mm forward](../tools/scene/scale/raised.png) | Overall errors were −0.25% and −0.23%. The worst edge was only 1.34%, less than the flush reference. | Check the plane physically. Even the full edge table can miss a mounting error. |

The measured print size is an independent physical observation. The detected centres and vertices come from the same scanner. Lens distortion, a tilted card, low resolution or camera movement can all undermine the result. This cannot certify a pose, register a moving camera or validate a gaze estimate.

## Reproduce

From the [source checkout](../README.md#run-locally), use the locked environment and installed Node dependencies.

```sh
uv run --no-sync python -m scripts.markers --trials
uv run --no-sync python -m tools.scene.scale_views
node scripts/scale-study.mjs
uv run --no-sync python -m scripts.scale_check
```

The first two commands prepare the 18 earlier inputs and six [archived controls](../tools/scene/scale_views.py). The third runs the same QR Lab WebAssembly scanner and [measurement code](../ui/qrScale.ts) as the app and checks the [frozen record](card-scale.json). The fourth independently fits a projective map with OpenCV and local affine maps with least squares, checking agreement to 0.001 mm or 0.001 percentage point. It also works directly on the record. OpenCV and Chrome can differ slightly when turning a colour picture into scanner input. The end-to-end tests separately check the browser on all six new images. [Blender setup](../tools/scene/scale_render.py) records the exact controlled scene changes.
