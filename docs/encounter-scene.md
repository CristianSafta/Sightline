# Did the second drink leave the shelf?

A shopper looks at a red Berry can, lifts it, turns it in hand and puts it back. The same shopper then reaches down and closes a hand around a green Apple can. Watch the last two seconds.

| Controlled film | What the camera shows at the end | Reference |
| --- | --- | --- |
| [Two drinks](../demo/encounters/two-drinks.mp4) | Red on the upper shelf, green in hand, lower opening empty | [Script and measurements](../demo/encounters/script.json) |
| [Control](../demo/encounters/two-drinks-control.mp4) | Both cans seated, hand away from the shelf | [Script and measurements](../demo/encounters/script-secondary.json) |

Both are 12-second, silent 3D animations made with the same rig, lighting and fixed camera. Their first **231 decoded frames match pixel for pixel** at 24 fps, through 9.625 s exclusive. The final 57 frames change what happens to the green can. The control tests whether a reader mistakes a visible grasp for removal.

A heatmap alone cannot establish which product left its seat. A visible lift also leaves questions open. Neither film shows checkout or a basket. Turning the red can while looking in its direction is visible. Reading the label, preferring a flavor or deciding to buy the green can would be guesses.

## Check the timing

| Time in both films | Scripted evidence |
| --- | --- |
| 0.00 s | The eyes aim at the upper red can. Both cans are seated. |
| 1.54–2.79 s | The right hand approaches the red can. |
| 3.00–6.67 s | The red can is off its seat. The shopper turns it through 32.5° between 4.42 and 5.25 s, then returns it to the same spot. |
| 7.58 s | Both cans are seated again. |
| 8.17–9.42 s | The right hand reaches for the green can. |
| 9.625–12.00 s | The films diverge. Only the first film moves the green can off its seat. |

In the first film, the green can clears the shelf's front plane at 10.29 s. In the control, the fingers open again at 10.71 s. Compare 11.92 s in both films to check the hand and the opening together. That is the last of the 12 gaze samples in these recorded reports. The letters A and B are signs on the two shelf openings in both films.

## What the references mean

- **Events** describe observable action phases. Start times are inclusive and end times are exclusive, rounded to milliseconds. The exact edges come from animation controls and mesh checks. A tiny lift or the contact of a fingertip can be hard to see in a still.
- **Measured intervals** use the deformed hand and actual can surfaces. A full grip requires the palm and all five digits to be within 0.05 mm of the can. Separate tests check whether the can touches its seat and whether its back edge clears the front rail.
- **Gaze** is the scripted 3D target on the can's printed band, projected into the picture. Coordinates run from zero to one, measured from the top left. The target moves with the can. Both pupil rays must reach it without an intervening object. The last control sample is a head transition, so its reference is unscored. These points come from the rig. They do not measure human gaze.
- **Scope** is one synthetic interaction with two endings. Use it as a repeatable behavior check. It cannot estimate accuracy on real shoppers. The common prefix applies to the distributed MP4s. Uploading them produces two independently compressed 12 Hz copies, which can introduce small pixel differences before the action changes.

## Verify the films locally

From the repository root with the project Python dependencies installed, run the following commands. No model, account or network connection is required.

```sh
python -B tools/scene/encounter/test_scene.py
python -B tools/scene/encounter/build.py verify
```

Verification checks both file digests, labels, sample times, media streams and all 576 presentation timestamps. It compares the decoded prefix in YUV space and checks for distinct endings. A separate regression check samples the red and green shelf regions at four known frames and checks that each projected target lands near the expected can color. It is specific to these fixtures and never runs on user footage.

To repeat the import check, run `python -B tools/scene/encounter/upload_check.py`. Append `--heads` if the local head detector is installed. This runs the app's actual normalization, image selection and camera-motion check without sending any pictures. The first nine of the 12 gaze JPEGs matched byte for byte in the original run. Both clips produced 36 survey frames at the same times. The CPU detector found one head at each of the 24 gaze samples. These checks establish which frames the app prepares. They cannot establish the accuracy of the predicted gaze.

## Rebuild from the 3D scene

Use the [customer scene build](../tools/scene/customer/README.md) to generate the pinned art cache and measured lossless source poses. This extension reuses exact poses from that scene and renders another 105 frames in Blender 5.2. The shopper's skeleton, calibrated finger controls, eye targets and both rigid cans move in three dimensions. The first drink follows a new inspection arc. The second follows a separate carry toward the waist. The reach back to the upper shelf reuses the withdrawal motion in reverse.

```sh
python -B tools/scene/encounter/build.py check
python -B tools/scene/encounter/build.py render
python -B tools/scene/encounter/build.py publish
python -B tools/scene/encounter/build.py verify
```

The first command checks the new geometry together with the customer scene. The renderer can resume matching poses. The publisher validates every source PNG, encodes both films under `.local/scene/publication`, verifies the pair and copies the two videos and two reference files to `demo/encounters`. Pass `--dest` to publish elsewhere. Use `--blender`, `--assets`, `--source` or `--output` to change the executable, art cache, source render or working folder.

The original geometry run checked 524 pupil rays in the first film and 504 in the control at open-eye, locked poses. The largest pupil miss was under 0.026 mm. Across full grips, the largest sampled gap was under 0.010 mm. These are rig consistency measurements. The hand uses inverse kinematics and a rigid attachment during grasp. The original hand mesh has some internal overlap at the thumb bases and within each hand. Tests exclude those four pre-existing mesh pairs. There is no force simulation, and checks cover rendered frames only.

The shopper uses the [Microsoft Rocketbox license](../tools/scene/ROCKETBOX_LICENSE.txt). See the [scene credits](scene.md#credits) for the art and typography.
