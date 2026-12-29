# Matched shopper visits

Two drinks occupy the same cooler in every opening. The upper slot A holds Berry and the lower slot B holds Apple. A shopper looks toward one drink, settles at a common pose, and either reaches or keeps the hand still. Comparing A → A and B → B with A → B and B → A preserves the multiset of opening frames **and** of reach frames. Only the within-clip pairings change. Both products finish where they started.

This is one adult rig, one camera, two scripted sightlines and two motions. A look is a target of the animation. The geometry verifies that the rendered eyes point at the intended drink. That does not establish what someone can infer from a photograph of a real person. In particular a hand overlapping a drink in this view does not establish contact. Purchases and decisions are outside the observation.

## Frame map

All frame numbers here start at zero and include both endpoints. Each film uses a 36-frame opening and a 132-frame branch at 24 Hz, 1280 × 720. The two openings have identical hand and arm geometry, stock, clothing and illumination. The pupil target is a point on the can's printed upper band, updated for eye position. A small head drift leaves the eye target locked and a blink falls in the transition. The last opening pose and first branch pose are identical at every seam.

| Film frames | Visible evidence in the full reach branches |
| --- | --- |
| 0–23 | Scripted look toward A or B. F12 is an open-eye sample. |
| 24–35 | Ease to a shared pose between the two cans. |
| 36–49 | Lift a bent arm from near the waist. |
| 50–66 | Approach the chosen drink, closing the fingers. At F55 the nearest sampled finger is still about 50 mm away. |
| 67–71 | Grip established with the can still seated. |
| 72–131 | Raised from the seat. The hand moves the can toward the aisle and back. |
| 88–115 | The back of the can has crossed the measured front plane, 46.7 mm ahead of the shelf origin. |
| 92–111 | Full withdrawal. At F100 the can is 140 mm forward and 6.5 mm above its start. |
| 132–136 | Seated, still gripped. |
| 137–167 | Open fingers and retract, ending at the original resting hand pose. |

For each selected slot the grip branch stops at the seated grip at F71, holds and retraces the approach. The approach branch stops at F55 while the hand is short of the drink. The idle branch reuses only opening poses in a short scan of A and then B. The right hand stays down throughout that scan. The extra glances make idle a hand-activity control. Compare **initial** looks only. All returns are reversals of the outbound control path and all branches have holds. This permits exact counterfactuals but is unsuitable for estimating natural dwell or motion statistics.

## Replay the evidence without Blender

Run `python -B tools/scene/customer/audit.py verify` with the Python standard library. The command checks the published record and renderer source hashes. It expands the 149 pose records in `audit.json` into 336 source frames and reconstructs the four visits and the control branches. At each film index the two pairs must contain the same unordered pair of PNG hashes. The program also reconstructs the seat, grip and clearance intervals, checks for drift across the common join and recomputes the reported visibility and movement summaries.

Run `python -B tools/scene/customer/test_audit.py` to check the published evidence and test what happens when a seam, ray, grip offset, finger gap, RGB digest or control event changes.

For each scripted sightline the verifier intersects the measured pupil and eye-bone directions with the 40 vertical faces at the can's printed band. This calculation uses the can position, orientation and dimensions independently of the original triangle intersections. The two distances to the intended point must agree with the mesh measurements to within 0.001 mm. Evidence for occlusion and body intersections comes from the original mesh queries. The replay checks those measurements and the recorded PNG digests. Reading the actual lossless images and repeating the mesh queries require the local build below.

## Interpreting individual frames

The geometric grip criterion requires the palm and all five sampled digits to be within 0.05 mm of one can. The event timeline uses these six measured surface gaps, then checks agreement with the animation command. In all 140 closed-grip source frames the largest gap stays below 0.0094 mm. In the remaining hand–can comparisons at least one gap is 0.0654 mm or more. This distinguishes full closure from the preceding frame in which a few digits can already be very close to the can. It does not give the moment of first skin contact.

The images show why the precise boundary matters. Hold the image rectangle fixed at the F67 hand box. Comparing F55 with F67 changes each RGB channel by 55.27 levels on average for A and 63.40 for B. Comparing F66 with F67 gives just 0.34 and 0.31 on the same 0–255 scale. These measurements describe the original lossless images, before video compression.

One reason to keep the approach control is that apparent overlap can decrease when the fingers close. Divide the intersection area of the hand and can bounding rectangles by the can rectangle area. At F55 these values are 65.6% for A and 54.5% for B, despite measured gaps above 50 mm. At F68 the values are 62.4% and 65.8% with both grips established in their respective films. These projected boxes enclose empty space around the fingers. They cannot establish a touch.

Depth is ambiguous too. At F100 each can's back surface is more than 16 mm beyond the front plane in 3D. Its projected box centre still lies inside the original shelf opening in both cases. The clear spot where the can sat and the movement of hand and can together are visible cues. The millimetre measurement comes from the scene geometry.

The opening comparison controls the rig's hand position. Small lighting and rendering differences remain between the two head poses. On the 0–255 scale, the mean absolute difference per RGB channel across corresponding F0–23 images ranges from 0.28 to 0.30 in the projected hand box, and from 31.46 to 32.19 across the two head boxes. These are image diagnostics. They do not show which cues a model uses. For the matched and crossed pairs, each entire opening image is reused exactly once per pair.

## Build locally

Use the same Blender 5.2 and Python 3.12 setup as the [transfer rig](../transfer/README.md), with NumPy and Pillow in the Python environment. The [Rocketbox license](../ROCKETBOX_LICENSE.txt) and [art credits](../../../docs/scene.md#credits) apply. This generator imports the pinned transfer geometry and controls without changing the underlying scene tools or the 28 verified assets. By default the art cache is `.local/art-subtle` and all output is under `.local/customer-render`. There is no network fetch. The render requires several hundred megabytes on disk.

```sh
python -B tools/scene/customer/test_customer.py
python -B tools/scene/customer/run.py check
python -B tools/scene/customer/run.py render
python -B tools/scene/customer/run.py verify
```

For a fresh render, `python -B tools/scene/customer/audit.py compare-rgb` checks the decoded RGB bytes of all 336 frames against the published digests. Different Blender builds can still produce different pixels. With the original local output, `python -B tools/scene/customer/audit.py compare` re-derives the published evidence byte for byte, including the original PNG hashes.

Use the filename index to locate a frame. Blender metadata can include the render date and the constant scene frame number 001. Use decoded RGB when preparing a model input. Each pose carries both a complete PNG hash (`sha256`) and a hash of its decoded 8-bit RGB data in row-major order (`rgb_sha256`), excluding all headers.

Use `--assets`, `--output` and `--blender` to override paths. The optional `preview` stage writes a few key shots. The `measurements` stage verifies existing geometry without Blender. The `render` stage can resume an interrupted run, validating scene settings and each completed PNG against the local manifest. Choose a fresh output directory after changing the scene. Cycles uses six samples per pixel, the same fixed seed for every pose and Open Image Denoise. A frame with identical deformed geometry is reused byte for byte. No image warping or interpolated video frames enter the animation. Other machines and Blender builds can produce different bytes.

- The two openings run from `frames/lookA/0000.png` through `0035.png` and `frames/lookB/0000.png` through `0035.png`.
- `frames/reachA/` and `frames/reachB/` each contain 132 source frames. `tails.json` maps each branch name to its ordered list of 132 relative paths. Append that list to the chosen opening frames. `events.json` uses the timeline of the **combined** film.
- `geometry.json` includes the camera matrix, image-space opening corners and a record keyed by source file. Each record holds eye rays, head and hand boxes, targets, two can positions, body intersections, marker visibility and contact measurements.
- `manifest.json` records the render settings, asset hashes, source hashes, geometry digest and lossless file hashes. `verification.json` summarizes the completed geometry and PNG checks.

## Checks and limits

At all scripted target poses both pupil and eye-bone rays must reach the drink within 0.15 mm, without an intervening hand, other can or shelf. The camera also has to see the right pupil in each of the opening's 24 target frames. A first nod reached a grazing case where a ray test could not confirm the pupil in F11 and F12. Before production the animation was changed to settle on the confirmed F10 pose through F13. All geometry was measured again. The near waist position and lifting arc were also adjusted before production to prevent a sleeve intersecting itself.

The audit checks link-length drift, inverse kinematics, anatomically bounded joint angles, grip attachment, six sampled hand regions, both drink meshes, fixture contact, 2D frame bounds, projected visibility at four-pixel spacing and nine marker points per label. The source mesh has intrinsic overlap within each hand and at each thumb base. These four pairs are disclosed and exempted from the sleeve-intersection test. The hand is attached kinematically and checked at discrete poses. There is no force simulation or guarantee about unsampled instants. A wordmark band passing a visibility check need not be legible to a reader.
