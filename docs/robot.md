# How far did the robot turn?

**The robot measured 10.0°. Sightline’s Auki-based camera solver gave 78.8° from one tag and 10.4° from four.** For the wrong answer, the larger of the two image fitting errors was just 0.217 px. It went **up** to 0.569 px with the better angle. A small residual cannot establish which way the shelf faces.

Choose **Map a product → Why a marker missed by a metre → Try real robot photos**. Switch between **One tag** and **Four tags**. **Show room** reveals the whole scene. These are frames 12 and 157 of a robot holding a ChArUco target, acquired by the L515 in the small workcell at camera 1. We deliberately picked an unusual failure in an [earlier IPPE analysis](metric.md). This pair sits outside the scheduled comparisons. It is a demonstration of a failure mechanism. It tells us nothing about the frequency of large errors in stores.

## What the browser runs

[RobotStudy](../ui/RobotStudy.tsx) verifies the two PNGs and WebAssembly binary by SHA-256. OpenCV already detected the outlines in the photos. Those measured coordinates are shown over the original pixels. The browser uses the recorded lens-corrected points to solve each pose from scratch with the [same wrapper](../ui/pose.ts) that places the shelf. It compares the two [rotations](../ui/robotPose.ts) and checks the result against the [recorded run](robot-results.json). A mismatched file blocks the demonstration. No image or result leaves the device.

The camera is fixed. The robot moves the board. Two unknown but constant mounting rotations cancel when measuring the **magnitude** of the turn. We compare that angle with the independent end-effector encoder record. Rotation direction, absolute position, distances, the quality of a surveyed map and shopper attention are outside this test.

## The cost of requiring four tags

The [protocol](robot-protocol.md) reused 588 photos in 294 disjoint scheduled pairs across five panels. The three sensors are Kinect V2, L515 and D455. Responses for the same pose and nearby stops are related. The first schedule had few valid pairs. We used [nearby route segments](../tools/metric/visibility.md) for the follow-up and kept all missing measurements. A pair needs two poses.

All methods use **four image points**. Single uses corners of the largest readable square. Fixed uses centres of board tags 0, 2, 7 and 5. Rectangle takes the largest visible rectangle aligned with the board axes. The previous IPPE test could also use nonrectangular groups of four, an option this browser wrapper does not have.

Each entry is the number of pairs **within 5° / over 5° through 10° / over 10° / missing**.

| Schedule and camera | Pairs | Single | Fixed | Rectangle |
| --- | ---: | --- | --- | --- |
| First, small 1 | 150 | 3 / 0 / 4 / 143 | 1 / 0 / 0 / 149 | 4 / 0 / 0 / 146 |
| First, large 2 | 36 | 0 / 0 / 0 / 36 | 0 / 0 / 0 / 36 | 0 / 0 / 0 / 36 |
| Follow-up, small 1 | 36 | 15 / 1 / 12 / 8 | 10 / 0 / 0 / 26 | 17 / 0 / 2 / 17 |
| Follow-up, small 2 | 36 | 12 / 1 / 11 / 12 | 12 / 0 / 0 / 24 | 16 / 0 / 0 / 20 |
| Follow-up, large 2 | 36 | 5 / 3 / 8 / 20 | 2 / 0 / 0 / 34 | 5 / 0 / 0 / 31 |

On the main follow-up panel, four fixed tags gave 10 results within 5° versus 8 from a single tag **on the 10 shared pairs**. Across all 36 attempts, single produced five more results within 5° and also 12 errors over 10°. All 12 passed a 1 px root mean squared image check on both photos. Requiring 1 px dropped one of the two large errors with the adaptive rectangle. The other still passed.

For an installation, reserve space for widely separated visible markers and measure an independent point off the shelf plane. When those checks fail, ask for another view or withhold placement. The [two-marker simulation](domain.md) also demonstrates that two consistent markers on a stale map can move everything together.

## Repeat it

Run with the project Python environment and Node 24 from the repository root.

```sh
python -m tools.domain.robot --rerun
python -m pytest -q tools/domain/test_robot.py
pnpm exec vitest run --dir ui robotPose
```

[The scorer](../tools/domain/robot.py) sends only the lens, rectangle and pixels to [Node](../tools/domain/robot.mjs). The deployed wrapper returned 481 pose estimates across the available methods, 457 iterative and 24 SQPnP. A photo may support zero to three methods. Python independently projects every pose, checks depth and pixel residuals, and compares a matrix calculation with the quaternion angle. [Locked inputs](../tools/domain/robot-poses.json) and original [detection procedure](metric.md) support audit without redistributing the full dataset.

**Attribution.** [METRIC](https://doi.org/10.5281/zenodo.7976757) by Davide Allegro, Matteo Terreran and Stefano Ghidoni, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Two original PNGs are renamed for this sample. Zoom and overlays are applied only in the viewer. The source measurements are described in [the authors’ paper](https://www.mdpi.com/2078-2489/14/6/314). Calculations and interface by Sightline.
