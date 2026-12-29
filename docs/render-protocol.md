# Correcting the gaze animation

## Decision recorded before rendering and reading the replacement pair

The first synthetic pair used the nominal forward axes of the eye bones. After the first set of readings, inspecting the textured rig revealed an offset between those axes and the visible pupils. The mean of the two pupil intersections landed in the intended rectangle on every held frame. Individual rays sometimes missed, particularly at the edge of the phone. A geometry correction is justified independently of any estimator result.

The first pair remains a development run. Use the corrected pair in the main workspace if its geometry and media checks pass, regardless of how well any estimator performs. Report both sets of scores. Do not select clips, alter labels, re-prompt readers or move the camera in response to the new scores.

## What will change

Align each eye's measured pupil direction to the intended axis of the original rig. Retain the original camera, head selection, lighting, shelf, script, motion, product rotation and shot length. Reuse a single foreground render for the two new backgrounds. Keep the old media and measurements in a separate build directory. Use the same four estimation procedures for each new film.

1. Render one silent 20 s master per layout at 1280 × 720 and 24 fps. Check both visible pupil rays on all held frames. Check alignment and product changes in the encoded pair.
2. Run local Gaze-LLE with flow and separately with the head detector. Use the same Intel GPU, model weights, threshold, first head box and half-second sample times.
3. Obtain a fresh isolated Codex reading for each video and a separate reading for each 4 fps frame archive. Deliver only the matching guide, prompt and media. Record plugin timestamps for the video reads. Keep the first complete response for each input, including abstentions. Record technical failures if an input has to be delivered again.
4. Use the original 31 scored windows per film, including three phone targets, and exclude the nine transition windows. Report correct, answered, false shelf calls, time on shelf and target consistency on jointly answered windows. Keep estimates during transitions in the full-clip totals.

This is an engineering check of the media and the input pipeline. The two films reuse one trajectory. A change in a model answer may be due to rendering, encoding or stochastic reader variation. The results cannot measure a causal effect of pupil alignment.

## Independent steady-head case

The ten-second case holds head direction nearly constant while moving the eyes between four targets. It has 16 held samples and four transitions. Apply the same four procedures, with separate blind readers. Report abstentions, errors and per-window decisions even if a reader answers none. Do not merge these outcomes with the two repeated trajectories or the studies of photographed people.
