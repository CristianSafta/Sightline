# Pupil calibration for the paired shelf films

The [paired shelf study](scene.md) uses the same animated shopper with two stock layouts. The [revision builder](../tools/scene/revision.py) stages the calibrated pair under `.local/v2/demo/`. The camera, lighting, products, stock rotation, hand movement, blinks, gaze schedule and first-frame head selection stay fixed. Both films use one new set of 480 foreground frames.

## Why recalibrate

The original rig check uses a common forward direction for each eye in the rest pose. The line from the eye joint through the centre of the textured pupil is offset by about six degrees on this mesh. In the original films the nominal eye directions hit the intended region on every held frame. A separate [measurement through the deformed pupil mesh](../tools/scene/subtle_original.py) found the following differences.

| Original held frames | Both pupil rays inside | One outside | Both outside | Largest miss |
| --- | --- | --- | --- | --- |
| Shelf | 321 of 336 | 15 | 0 | 16.78 mm |
| Phone screen | 0 of 36 | 29 | 7 | 21.52 mm |

All 15 shelf misses occur on the shopper’s right eye during A3, frames 17–31 inclusive. Two fall on analysis midpoints, 0.75 and 1.25 seconds. On the phone, one pupil ray misses at each of the three midpoints. The average of the two intersection points lies within the intended rectangle on every held frame. This average cannot establish that both pupils point there.

## What changed

The [revised rig](../tools/scene/revision_rig.py) first poses the original shopper. It records the two nominal world-space directions, including the original fixation offsets. It then rotates each eye joint so that its own calibrated pupil axis points in that direction. Calibration uses vertices 2391 and 2886 on the pinned, subdivided adult mesh. The audit reads the actual deformed vertices back from Blender at every frame.

The shelf check uses the same plane at the front rail as the app’s camera calibration. The phone check transforms each ray into the moving handset’s coordinates and intersects its 69 × 143 mm screen. Each hold keeps its original target, with 108 transition frames excluded from target scoring.

| Check on the revised animation | Shelf | Phone |
| --- | --- | --- |
| Pupil rays hitting their intended region | 672 of 672 | 72 of 72 |
| Smallest clearance to an edge | 71.26 mm | 17.69 mm |
| Largest distance from the original nominal intersection | 0.082 mm | 0.028 mm |
| Largest gaze angle from head forward | 5.93° | 17.14° |

Across the full animation, the largest angle from head forward is 22.07° during a transition. The largest shift of a projected head box coordinate at frame zero and the 40 analysis midpoints is 0.043 pixels or less. The builder keeps the original selection and copies each matching schedule and clean shelf byte for byte.

## How much of the correction is visible

For each stock layout, we composited the old and new foregrounds over the same shelf before video compression. At each of the 40 half-second midpoints we counted pixels in the projected head box where any colour channel changed by more than 20 on a 0–255 scale. Both layouts gave the same result. Only **19 of 40** midpoints had any pixels over that threshold, with a maximum of ten pixels in one frame. Outside the head box the largest channel change was two.

The threshold describes the size of the image change. It does not establish whether a viewer can detect it. After independent video compression, we compared the original and corrected films for each stock layout at all 40 midpoints. Across both layouts the largest mean absolute channel differences were 1.483 in the head box, 0.970 in a torso crop and 0.613 in a shelf crop on the same 0–255 scale.

These checks establish agreement inside the scene. They do not measure what a camera can recover through a blink, hair or a turned head. Small changes to the render or video compression can affect a model. Treat the two revisions as different inputs and keep previous measurements attached to the original video hashes.

## Check the calibrated release

The two calibrated video files have the following SHA-256 digests.

| Stock layout | SHA-256 |
| --- | --- |
| Original | `60f3b8553808f54b883f3cdd1ac4a59f711e0e2a6fcd6579b3cd32b6e12335cd` |
| Rotated | `559cf89fa728d8e15569d180970b100abab9526b550a3d8320ce819fedd6a1af` |

With the calibrated files installed in `demo/` and `demo/rotation/`, run these commands to check the geometry and verify the shipped files without rendering new frames.

```shell
uv run --no-project --script tools/scene/revision.py --check-rig
uv run --no-sync python tools/scene/revision_verify.py --published
```

## Rebuild a separate pair

Run from the repository root with Blender 5.2 and uv. The [original scene credits and asset sources](scene.md#credits) apply to this pair. The builder checks the original cached assets and their digests before reuse. A clean build fetches missing assets and can render the shelf plates in its own cache.

```shell
uv run --no-project --script tools/scene/revision.py --preview
uv run --no-project --script tools/scene/revision.py --resume --threads 4
uv run --no-sync python tools/scene/revision_verify.py
```

The optional preview renders four poses, including two during phone use. The full build reuses completed frames with matching rendering sources in `.local/art-v2/`. The [verifier](../tools/scene/revision_verify.py) checks the staged media against the local build hashes, labels, timestamps and shelf registration. Rebuilt video hashes can vary across machines. The audit, hash manifest and verification reports stay in the same private cache as `audit.json`, `hashes.json`, `verification.json` and `published_verification.json`.

## Compare with the earlier films

The calibrated build and its checks work without the earlier movies. For a comparison, pass `--original-demo` followed by a directory containing the earlier `scene.mp4`, `scene.json` and `empty.webp` and their three counterparts under `rotation/`. The builder and verifier both accept this option. They automatically use `.local/art-v2/original/` when present. Without a separate archive, the build takes its unchanged labels and clean views from `demo/` and skips the old-versus-new movie comparison.

For the comparison before compression, add `--original-frames` followed by the directory of uncompressed original foreground frames to the verifier command. This directory must contain the original `0000.png` through `0479.png` renders. On the build machine the path was `.local/art/frames/`.

To repeat the original-pupil diagnostic, stage the [steady-head assets](subtle.md#reproduce-the-checks) with `subtle.py --check-rig`, then run the following command with Blender on the system path.

```shell
blender -b -t 1 --factory-startup --disable-autoexec --python-exit-code 1 -P tools/scene/subtle_original.py
```

The diagnostic writes `.local/art-subtle/original_audit.json`. Neither builder changes the two master films in `demo/` and `demo/rotation/`.
