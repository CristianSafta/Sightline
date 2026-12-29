# Can an off-the-shelf gaze model see the same change?

Keep the [one-picture Astra test](glance-protocol.md) fixed. This companion measurement uses no Astra responses. Lock it before running a local model on the new pictures.

## Inputs and model

Use the same 36 RGB renders. The original films and their two extra late frames are outside this comparison. Read the head rectangle projected by the renderer for each pose. Verify that its values rounded to the model grid do not encode the eye target within a pair. Do not run a face detector, draw on the picture or supply a hand location. Run the existing local Gaze-LLE DINOv2 ViT-B/14 in-out weights through Sightline’s PyTorch FP32 path, CPU, single thread. Keep the heatmap peak, the value there, the in-frame score and the best heat value in each can box.

## Rules

For one row score per picture, take the higher of the two box maxima. Use heat cell centres inside each can's projected bounding rectangle, even if part of the can is covered. An exact tie gives U. This two-choice rule assumes a target is present and does not need to localise it first. It has help from the simulation. Use the 18 eye pairs, the 12 reach pairs and the 12 head pairs defined in the [primary test](glance-protocol.md). Report performance with the hand at rest, the hand at the target and the hand at the other can.

For an independent check of the point itself, locate the global maximum at the centre of its heat cell. If it overlaps the projected head, the in-frame output is below 0.5, or the maximum times the in-frame output is below 0.14, report U. Otherwise use A or B for a point inside that can rectangle, X for a point outside both. Count matches and how often either row is named. A point a few pixels outside a can remains outside. These are the existing [point thresholds](../sightline/gaze/estimate.py) on new box geometry.

Also report the average absolute change in the difference of upper minus lower box maxima when only the eyes switch, when the arm switches between rows, and when the head tilts from up to down. Small changes can leave the same row on top. Scores are model outputs. They have no probability calibration.

Compare methods only as diagnostic checks in this scene. The box rule has privileged locations. The point rule asks for more than a row. Astra is asked for the apparent row and may abstain without producing a spatial target. No overall system ranking follows from these different tasks.
