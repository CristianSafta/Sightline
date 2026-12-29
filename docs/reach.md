# A correct row can hide a 144-pixel shift

Open **Actions → Look & reach**. Leave the head and eyes on Upper. Switch the hand between At rest and Upper, then Lower. The cyan line follows the scripted eye ray to the shelf plane. The orange ring marks a fingertip. Only the local model returns the blue point. Astra returns a row.

In the first pair, the local point moved from (650, 163.125) to (510, 196.875) in a 1280 × 720 image. That is a shift of 144.01 px. The second estimate is 3.62 px from the projected fingertip. Both points still score as A1. The local estimate went back to the original coordinates when the hand extended to B1. On the other head pose, only the matching reach received a point.

| Scripted gaze | Hand | Local gaze | Astra gaze only | Astra joint gaze | Joint hand | Joint contact |
|---|---|---|---|---|---|---|
| A1 | Rest | A1 | A1 | A1 | Rest | Clear |
| A1 | A1 | A1 | A1 | A1 | A1 | Unknown |
| A1 | B1 | A1 | A1 | A1 | B1 | Unknown |
| B1 | Rest | Unknown | B1 | B1 | Rest | Clear |
| B1 | A1 | Unknown | B1 | B1 | A1 | Unknown |
| B1 | B1 | B1 | B1 | B1 | B1 | Unknown |

## What changes in a product

Keep gaze and extension as separate observations. Show the region each supports. Never count a projected overlap as a touch. A row-level result can conceal sensitivity to a nearby hand. Zooming into a heatmap to name a single product requires much stronger evidence.

The joint prompt recovered the six hand positions without changing any of the six original gaze rows. Both Astra prompts followed the scripted gaze on both conflicting reaches. Gaze-LLE agreed with the script once on those conflicts and withheld the other result. Across all four positions with the hand extended, joint contact was unknown every time. There were no false contact claims and no real touches. This cannot measure touch sensitivity.

## Design and limits

The [locked plan](reach-protocol.md) was motivated by [experimental work on hands as a gaze cue](https://arxiv.org/abs/2612.04780). The [six recorded cases](reach.json) use one rendered adult. The two head orientations differ by 50.35°. The head geometry, eye transformations and camera stayed fixed within a gaze triplet. The arm can still change shading and sampling near the face. The composite reuses a shelf plate, so the hand casts no new shadow on the products. The upper and lower zones each cover several facings. No person wore an eye tracker.

The nearest visible index landmark stops 80 mm in front of the approached pack along the shelf normal on the four extensions. This is a component of separation. Other parts of the hand can be closer, including within 10 mm of a fitting. Two eye rays and the head ray hit their target package under each pose. The hand reaches toward a neighbouring facing in the same row or another row. The camera sees an overlap in both cases. The [rig audit](../tools/scene/reach/measurements.json) and [pixel audit](../tools/scene/reach/previews.json) record the controls. The source mesh has some internal overlap near the hands. This is an endpoint check on a digital rig.

Twelve isolated GPT-6.3 Astra readers in Codex each saw one marked, lossless image with either the original or joint prompt. We checked the prompt, model, image path and first answer. The Intel run used the unmarked lossless pixels, the same head geometry, the ViT-B/14 in-out checkpoint and the existing 0.14 threshold. The installed photo flow normally uses JPEG and can use detected heads. This exercise gives no estimate of shopper accuracy in a store.

## Verify

Run `python -m scripts.reach_check` with the project environment. It reconstructs both prompts and guides from the bundled WebPs, checks the geometry and image hashes, validates the recorded choices, and recomputes the displacement. It does not send requests. The original Codex sessions are private. To rerun the local comparison on the pinned device, set `SIGHTLINE_DEVICE=intel-gpu` and add `--local`.

The [Blender source](../tools/scene/reach/reach.py) uses the original [scene cache](scene.md) and [near stance](subtle.md). With those assets and the pinned master plate available, run `tools/scene/reach/lab.ps1 -Mode check`, then `-Mode preview`, then `python tools/scene/reach/verify_previews.py` on Windows. Outputs go to `.local/reach-render`. The renderer uses two CPU threads, four samples, a fixed seed and Blender 5.2.1. Exact re-renders can vary with the rendering environment. The delivered pixels are the reference.

The shopper uses Microsoft Rocketbox Female Adult 11 under the [included licence](../tools/scene/ROCKETBOX_LICENSE.txt). See [asset credits](scene.md#credits).
