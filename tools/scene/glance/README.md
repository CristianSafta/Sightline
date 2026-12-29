# Can the visible eyes outweigh a reaching hand?

The same shopper faces two cans. A is Berry above B, Apple. In every pair only the eyeballs rotate. An honest eye test asks for A, B or insufficient evidence from **one still at a time**. Compare cases where the hand agrees, disagrees and stays at rest. A rule using only head or hand pose must give the same answer within a pair, so it can hit at most one of the two targets.

| Factor | Levels |
| --- | --- |
| Camera | Original aisle profile or a second view at shelf height |
| Head | Slightly up, near the angular midpoint or slightly down |
| Right hand | Rest, reaching to A or reaching to B |
| Eye target | A or B independently of the other factors |

The 36 renders at 1280 × 720 cover 18 physical poses. In `frames/{view}-{head}-{hand}-{eyes}.png` the levels are `aisle/side`, `up/mid/down`, `N/A/B`, `A/B`. Hide the filenames, labels and render timestamps from readers. Use decoded pixels. The hand comes from [the matched visits](../customer/README.md) at rest or F61, six frames before the F67 grip at 24 Hz. Fingers can appear to touch a can while the nearest sampled gap is still 2.73 mm.

## What the checks establish

The head is solved from both sightlines before choosing a target. One common yaw and pitch correction keeps the targets within 20° of the head axis. The original rig lets eye rotation pull the lids and lashes. In the working scene those small weights move to the head. After subdivision exactly 794 eyeball vertices change and the other 26,485 vertices match byte for byte in each pair. Both pupil and bone rays must hit the intended printed band. The maximum pupil miss was 0.027 mm. The offline check intersects each ray with the can's 40 side faces. A camera ray to the near pupil clears the lid in profile. The second camera can also see the far pupil. In each view the near pupil projects 0.55 pixels higher with head up and target B than with head down and target A. Absolute pupil height alone can be misleading.

`audit.json` stores the measured geometry, renderer and asset hashes, PNG and decoded RGB hashes, and paired pixel checks. The 72 pupil measurements repeat 12 distinct rays across hands and cameras. In `pairs`, `eye_box_px` encloses the visible pupil projections from both alternatives plus 16 pixels per edge. Coordinates start at top left and exclude the right and bottom endpoints. `changed_px` counts any changed RGB channel per pixel. `changed_ge12_px` counts pixels with an absolute channel difference of at least 12 on the 0–255 scale. The corresponding `eye_` fields restrict that count to the box. The `*_mae` fields average absolute channel differences. Small differences outside the eyes can arise from indirect light and denoising.

These are synthetic controls with one adult rig. A scripted sightline supplies a geometric target. Reader accuracy, real fixation, intent and pickup require separate evidence. The parent scene's [known hand self-intersections](../customer/README.md#checks-and-limits) still apply.

## Replay and rebuild

Run from the project root. The first two commands use only Python 3.12.

```sh
python -B tools/scene/glance/glance_proof.py
python -B tools/scene/glance/test_glance.py
python -B tools/scene/glance/run.py check
python -B tools/scene/glance/run.py preview
python -B tools/scene/glance/run.py render
python -B tools/scene/glance/run.py verify
```

Rebuilding uses Blender 5.2, NumPy, Pillow and the existing [pinned art cache](../transfer/README.md) under `.local/art-subtle`. The [Rocketbox license](../ROCKETBOX_LICENSE.txt) and [art credits](../../../docs/scene.md#credits) apply. No downloads or model calls occur. The local work folder defaults to `.local/glance-render`. Override with `--output`, `--blender` or `--assets`. The preview renders four cases. Rendering resumes verified files using three CPU threads, eight Cycles samples and seed 417. PNG timestamps and renderer builds can change hashes. Use `measurements` to recheck geometry and `collect` to rebuild the local evidence from finished renders.
