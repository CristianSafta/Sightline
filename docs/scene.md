# Chilled drinks · synthetic camera study

The [20-second film](../demo/scene.mp4) shows one animated adult scanning a refrigerated bay, checking a shopping list on a phone and returning to the shelf. The aim is to make every interval inspectable without using customer footage. The film ships with a [clean view](../demo/empty.webp) and a [reference schedule](../demo/scene.json).

The distributed pair uses the [pupil-calibrated animation](revision.md). The [test plan](render-protocol.md) records the choice to replace the first render before reading the new films. [Geometry checks and projected head boxes](render-checks.json) accompany the [original answers](render-baseline.json).

This is a development example. The labels describe where the animation directed the shopper’s eyes. Real shoppers may move their eyes independently of their heads, occlude products or look at an object between the camera and the shelf. Use held-out footage for claims about shopper accuracy.

## What to inspect

| Time | Scripted action | Why it matters |
| --- | --- | --- |
| 0–2 s | Looks at raspberry | Start of a clean hold, with a blink near the end |
| 2.5–5 s, 12–14.5 s | Looks at blood orange twice | The interface should sum both visits to 5 s in the reference |
| 9.5–11 s | Checks the phone | The phone is in front of the shelf. Its top edge overlaps the marked bay in the camera image, so a 2D estimate can land inside the bay |
| 15–16 s | Looks at green apple | The face is turned away, with fewer visible cues |
| 18–20 s | Returns to almond milk | The final hold runs to the exact end of the clip |

The 1.44 m × 0.76 m display spans four physical shelves. Each zone groups two shelves of the same flavour or milk type. Coordinates run from the upper left to the lower right of the **camera image**. In the 3D source, positive x points toward screen left and positive y points out into the aisle.

| Reference time in seconds | Left | Centre | Right |
| --- | --- | --- | --- |
| Top | A1 · Green apple · 1 | A2 · Blood orange · 5 | A3 · Raspberry · 2 |
| Bottom | B1 · Oat milk · 1 | B2 · Almond milk · 3.5 | B3 · Coconut milk · 1.5 |

The reference contains 14 s on the bay, 1.5 s off the bay and 4.5 s in transition. At half-second resolution there are 40 samples. The scripted `unknown` intervals cover changes of target. Short blinks during a hold do not change the intended target. Reference labels live outside the video and are excluded from estimator inputs.

## Paired sensitivity check

The [second film](../demo/rotation/scene.mp4) uses the **same 480 foreground renders**. Its [empty shelf](../demo/rotation/empty.webp) shifts every product group and corresponding price tag one column left, wrapping from the first column to the last. Shelf geometry, lighting settings, stock depth, neighbouring stock, shopper motion and camera stay fixed. The [second schedule](../demo/rotation/scene.json) retains the original target zones and updates only the title and product mapping.

| Zone | Original | Rotated stock |
| --- | --- | --- |
| Bay | [![Apple, orange and raspberry above oat, almond and coconut milk](../demo/empty.webp)](../demo/scene.mp4) | [![Orange, raspberry and apple above almond, coconut and oat milk](../demo/rotation/empty.webp)](../demo/rotation/scene.mp4) |
| A1 | Green apple | Blood orange |
| A2 | Blood orange | Raspberry |
| A3 | Raspberry | Green apple |
| B1 | Oat milk | Almond milk |
| B2 | Almond milk | Coconut milk |
| B3 | Coconut milk | Oat milk |

Look at 3 s in both films. The intended target remains A2 as its contents change from blood orange to raspberry. If an estimator changes its answer from A2 to A1, its answer has followed the orange drinks. Compare identical time windows and count transitions into and out of `unknown` separately. Agreement on an incorrect zone is possible, so also score each film against the script.

This is one paired example. The new packaging can slightly change reflected light, and the two videos are encoded separately. Repeated inference on the **same** film is useful for checking how much a model varies even without the shelf change. A difference between the films alone cannot establish why the prediction changed or how a real shopper would respond to moving a product.

We checked the decoded films at all 40 midpoints. For each pair we averaged the absolute difference between corresponding colour channels on a 0–255 scale. The largest mean difference in a fixed crop around the shopper was **1.28**. The smallest mean difference in a crop of the marked bay was **31.48**. The [verifier](../tools/scene/verify.py) defines both crops and checks that each group moved to the expected cell.

## How it was made

The scene uses a fixed perspective camera and a three-dimensional articulated shopper. The torso, head and eyes follow the target with different delays. The phone moves with the hand. The shelf fixtures, original packaging, product geometry, prices, lighting and camera are generated in [the scene tools](../tools/scene/). Blender Cycles renders the stationary bay once and the moving shopper at 24 frames per second. FFmpeg composites both views and encodes a silent 1280 × 720 H.264 file.

We considered a profile view and a higher angle behind the shopper. The first angle made depth harder to judge. We selected the higher view for screen readability and included the phone to make the off-shelf interval visible. We checked early poses with the local gaze model while exploring the camera angles, so this clip should stay out of blind evaluation sets.

## Rebuild the assets

The bundled demo works without Blender. Rebuilding requires Blender 5.2, uv and network access for the initial assets. Use a **separate working copy**. The sequence below makes the original development pair, replacing the movies in that copy. Then follow [the revision guide](revision.md) to build and check the calibrated pair in a separate folder.

```shell
uv run --no-project --script tools/scene/build.py --check-rig
uv run --no-project --script tools/scene/build.py --preview
uv run --no-project --script tools/scene/build.py --resume
```

The first command traces the forward direction of both animated eye bones. Each ray must hit the intended zone on the display plane or the moving screen in the phone’s own coordinate system. This checks the geometry of 336 shelf frames and 36 phone frames. It skips 108 transition frames. The check does not estimate what a viewer can see through closed eyelids or from behind the shopper.

For a separate tracking check, the same command projects the posed head mesh at all 40 analysis midpoints, including transitions. It writes `.local/art/head_truth.json` with a source frame number, time in milliseconds and normalized head rectangle per sample. These extra boxes stay outside the demo folder. The tracker starts from the frame-zero rectangle alone.

The preview renders four stills to `.local/art/`. The last command regenerates the media and reference files in `demo/` and `demo/rotation/`.

If Blender is outside the system path, pass `--blender` followed by its executable path. The default thread limit is four. Select a lower limit with `--threads 2`. Full rendering can take an hour or more on a laptop. With `--resume`, completed frames from the same script revision are reused. Render timing and encoded bytes can vary by hardware and software version.

Once the app environment is installed, run `uv run --no-sync python tools/scene/verify.py` to decode both films, check frame timestamps and confirm that scripted target points land in the correct zones through the app’s perspective transform. The verifier checks the package colour in each region against its expected match, then compares the shopper and shelf regions at all 40 paired midpoints. These pixel checks help catch an accidental camera shift, mismatched renders or a duplicated shelf.

After regenerating a film, update its bundled run manifest before using it in the app. See [the input and review commands](reproduction.md) for both workflows. A previously saved analysis belongs to the exact film that produced it.

## Checking the head track

Run `uv run --no-sync python -m scripts.render_check` to compare the saved boxes against the calibrated head projections. It needs no model weights. The reference covers mesh vertices weighted more than 50% to the head, jaw, nose or eye bones, with the same small margin used in the frame-zero box. It includes hidden vertices.

For the earlier animation the optional `--tracking` and `--detector` switches in `tools/scene/verify.py` rerun tracking using the original rig projections in `.local/art/`. The table below uses the projections from the **calibrated** rig in [render-checks.json](render-checks.json) and the tracks actually saved with the distributed films. Each starts with the same frame-zero rectangle and uses every intervening frame.

Intersection over union (IoU) divides the overlap area of the tracked and projected rectangles by their combined area. A perfect match scores 1. The verifier reports mean IoU across all samples, assigning zero to a missing track. It also reports IoU for returned boxes and the distance between their centres and the projected centres in the 1280 × 720 image.

| Optical flow | Tracked | Mean IoU | Lowest IoU | Median centre error | Largest centre error |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 40/40 | 0.828 | 0.625 | 9.5 px | 25.1 px |
| Rotated stock | 40/40 | 0.828 | 0.625 | 9.1 px | 30.6 px |

With the optional detector on the Intel GPU, all 40 samples returned a box in both films. Mean IoU was 0.831 and 0.828. Minimum IoU was 0.661 and 0.667. Median centre errors were 7.3 and 7.7 px, with maxima of 34.1 and 33.5 px. These results use the original first-frame selection and the same projected reference at each midpoint.

The rig rectangles include hair. Optical flow keeps the initial box dimensions, while a detector may consistently fit a tighter box. The two can agree on the shopper and differ on where the head ends. These checks measure agreement with this rig’s box definition and cannot establish how accurately a method infers gaze.

## Credits

The adult rig and materials derive from [Microsoft Rocketbox, Female Adult 11](https://github.com/microsoft/Microsoft-Rocketbox/tree/0943055db6ec570bcef9f2c8b41c9e5467c808f9/Assets/Avatars/Adults/Female_Adult_11), copyright 2020 Microsoft. The [MIT license](../tools/scene/ROCKETBOX_LICENSE.txt) is included. The source project is described in [Gonzalez-Franco et al., 2020](https://doi.org/10.3389/frvir.2020.561558). The animation, body poses and scene are original to this demo.

The product artwork uses [Anton](https://github.com/google/fonts/tree/main/ofl/anton), [Barlow Condensed](https://github.com/google/fonts/tree/main/ofl/barlowcondensed) and [DM Serif Display](https://github.com/google/fonts/tree/main/ofl/dmserifdisplay). The build fetches the font files and avatar assets at pinned revisions and verifies their checksums. Only the rendered artwork is bundled.
