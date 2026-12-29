# Chilled drinks · Steady head

In the [ten-second film](../demo/subtle/scene.mp4), the shopper looks down from blood orange to almond milk, across to coconut milk, up to raspberry and back to blood orange. A ray pointed straight ahead from the head stays in **B3** throughout. Both eyes move to each new target.

This makes a specific failure easy to spot. Assigning every hold to B3 gets all eight seconds on the bay correct, but only four of the sixteen held half-second windows in the right cell. Compare **which windows** were correct as well as the totals. A system could also assign two seconds to every visited product in the wrong order.

## Reading the film

The [clean view](../demo/subtle/empty.webp) is identical to the [original](scene.md). The camera and stock stay fixed. The shopper stands closer to the fixture and farther along the aisle so the nearer eye is visible in profile. The four products sit in adjacent cells, with the two bottles directly above the two cartons.

| Hold in seconds | Cell | Product | What changed |
| --- | --- | --- | --- |
| 0–1 | A2 | Blood orange | Starting point |
| 1.5–3.5 | B2 | Almond milk | Lower row |
| 4–6 | B3 | Coconut milk | Right column |
| 6.5–8.5 | A3 | Raspberry | Upper row |
| 9–10 | A2 | Blood orange | Return to the starting bottle |

Each product gets two seconds. The four half-second gaps are labelled `unknown`, including two blinks. These gaps allow time to switch and settle. The eye rotation occupies only part of each gap. There is no scripted look away from the bay. The [timecodes](../demo/subtle/scene.json) are separate from the silent film.

## What the geometry establishes

The [animation](../tools/scene/subtle_rig.py) uses independent controls for head motion and gaze. The head and torso follow small breathing and balance movements. Each eye rotates from its own position towards a fixed point on the front of a bottle or carton. The rig has slightly different rest directions for the two eyes. We calibrate each using the line from its eye joint through the centre of its textured pupil on the subdivided mesh.

We ran the following checks on the 24 fps animation.

| Check | Result |
| --- | --- |
| Eye-joint axes and deformed pupil directions | Both hit the intended cell on all 192 held frames |
| First product surface hit by each deformed pupil ray | All 384 rays hit the intended package within 0.081 mm of the planned 3D point |
| Closest hit to a cell boundary on the calibrated shelf plane | 81.8 mm inside the cell |
| Largest angle between head-forward directions over all 240 frames | 1.07° |
| Largest angle from head forward to either pupil ray | 15.36° |
| Head-only direction from the midpoint of the eyes | Inside B3 throughout, at least 85.5 mm from its nearest boundary |

The horizontal changes are particularly hard to see. At 1280 × 720, the projected centre of the nearer pupil moves only **0.62 pixels** between the two milk types and **0.46 pixels** between the fruit drinks. The two vertical shifts measure 1.91 and 1.36 pixels. We projected the pupil relative to its own eye joint and compared mean offsets by cell across the held midpoints. These are geometric estimates before compression and occlusion.

The source geometry is much more precise than a viewer can recover from the video. One eye is partly hidden, and the rig, lighting and products are shared with the original example. A simulated fixation cannot establish a shopper’s attention or intent. This is a stress test for relying on head direction, with one actor and one camera.

## Reproduce the checks

From the repository root, the first command reads the shipped video and labels using the installed app environment. The optional second command stages the same pinned assets as the [original build](scene.md#rebuild-the-assets) in `.local/art-subtle/` and measures the rig in Blender 5.2. The last command projects the two measured pupil rays at each of the sixteen held midpoints through the app’s grid.

```shell
uv run --no-sync python tools/scene/subtle_verify.py
uv run --no-project --script tools/scene/subtle.py --check-rig
uv run --no-sync python tools/scene/subtle_verify.py --rig
```

To make four stills, replace `--check-rig` with `--preview`. To build the film, use `--resume`. The build can reuse finished foreground renders from the same source revision. Use `--threads 3` to limit Blender’s CPU usage and `--blender` to supply its executable path. If the original uncompressed shelf render is unavailable, the build renders the original fixture in its private cache. As with the [paired examples](scene.md#credits), the adult mesh and textures derive from Microsoft Rocketbox under the [included MIT license](../tools/scene/ROCKETBOX_LICENSE.txt).
