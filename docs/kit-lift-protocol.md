# Does a hand near an object mean someone lifted it?

Freeze this plan before scoring either partition. At this point we have inspected the label counts and some development boxes to check feasibility, units and axes. This is an internal study, without an independent timestamp or external preregistration.

## Reference and split

Use the [KIT Bimanual Actions Dataset](https://bimanual-actions.humanoids.kit.edu/original_dataset), action annotations and derived 3D boxes only. The [terms](https://bimanual-actions.humanoids.kit.edu/terms-of-use) place these files under CC0 1.0. Dreher, Wächter and Asfour describe the [RGB-D processing](https://h2t.iar.kit.edu/pdf/Dreher2019.pdf#page=4) behind these estimates. Their object detector trained on this dataset. Only the rules tested here have a split by person and task.

Read each hand separately. Collapse adjoining equal labels. Start at every approach (1). Stop at the next idle (0), approach, retreat (2), unlabelled interval or end. Keep only spans closed by retreat. A **lift** starts immediately with 3 after the approach. A **hold** starts with 5 and has no 3 anywhere before retreat. Account for all other spans, including a hold followed by a lift. The label describes the hand’s action. No ground truth identifies its target object or proves that a held item never moved.

Use participants 1–2 in tasks 1–2 for calibration (80 lifts, 80 holds). Test participants 3–6 on tasks 3–9 (696 lifts, 340 holds). Omit the other combinations and report counts. No threshold fitting on the test partition. Person 1 includes recordings at 15 fps. Use frame counts throughout. The paper reports the lower frame rate only for that person. The ten test frames thus span about a third of a second.

## Measurements

The annotation supplies the hand and clock. Call the first frame after approach zero. Use offsets −6 through +9 only. Discard nonfinite or inverted boxes and duplicate identities in a frame. A hand needs a unique LeftHand or RightHand box as appropriate. Treat every other class as a candidate object. Never use the task, class of object, duration or next action as predictors. Treat positive Y as upward, consistent with near-equal lower Y bounds of several objects on a table in the calibration set. Use native coordinates throughout.

Each three-frame median needs at least two observations. A missing required median means no answer.

- **Proximity.** At each time 0 to 9, take the smallest Euclidean gap between the hand box and any object box. Intersecting boxes have zero gap. Use the minimum available three-frame rolling median. A smaller gap predicts a lift.
- **Hand rise.** Subtract median hand centre Y over −3 to −1 from its median over 7 to 9.
- **Object rise.** Choose one object identity by smallest median gap to the hand over −3 to −1, breaking ties by median centre distance then instance name. Compare the object's median centre Y over 7 to 9 against −6 to −4. Use the same instance throughout. Never reassign it if detection fails. This is a proxy for a target established before movement. It can pick the wrong object.
- **Joint rise.** Take the lesser of hand and object rise, requiring evidence of both.

For each method, use a separate threshold from 0 to 200 inclusive by 5 native units. Predict a lift for a gap at or below the threshold, or a rise at or above it. Maximise balanced accuracy on calibration, then minimise false lifts, then prefer the smallest threshold.

## Readout and checks

The main comparison is **hand rise versus proximity**. Also report the two object methods and a shortcut that calls every right hand a lift and every left hand a hold. Always calling a lift gives 50% balanced accuracy. Count every unknown as a miss. Balanced accuracy is the mean of correct lift and correct hold fractions. Include false lifts, unknowns by true class, per-person and per-task results. Compare all methods on the common measurable subset as a diagnostic only.

- For each hand within each take having both classes, pair the first eligible lift with the first eligible hold. Count pairs where both decisions are correct. Separately count how often the true lift has a stronger signal than the hold, retaining ties and unknowns.
- Repeat with the same thresholds on all events whose first post-approach action lasts at least ten frames. This limits the chance of seeing what follows. Also shift the supplied clock five frames earlier and five later on the full test partition, keeping missing evidence in the denominator.
- Record the direction of paired changes against proximity for each participant. People, tasks and takes are repeated. Avoid treating individual events as independent replications.

This tests a measurement on pre-segmented tabletop actions. It cannot establish customer accuracy, object identity, return to a location, shopping intent or purchase. It does not evaluate Astra or the app's automatic frame selection.
