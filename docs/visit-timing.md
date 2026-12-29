# Which five frames should we keep?

**For a reach, cut tightly around the movement and start with even spacing. For evidence of a lift, look for a distinct pose and check the item itself.** The two questions call for different pictures. The operator can always change a selection.

## How the default changed

We began with a [motion rule](moment-selection.md) developed on moving shapes. It picks a quiet lead-in, an approach, a pause, a later change and an ending. In the seven-second movies, its preferred lead-in came just after the one-second look. In all 14 cases it missed the intended opening. In comparison, five evenly spaced views kept the opening but missed the interval of complete shelf clearance in all four returns.

We built **Key views** on these examples. It keeps the opening and closing images. Of the remaining images it chooses two that collectively represent the different appearances of the scene, with extra weight for a steady view supported by neighbouring samples. It fills the remaining spot halfway through the visual change before the earlier of those poses. The [implementation](../ui/visitSelection.ts) uses thumbnail colour differences. It receives no locations, film names, schedules, gaze labels or answers.

| Does the set contain the required moments? | Even spacing | Motion picks | Key views |
| --- | ---: | ---: | ---: |
| Four complete returns | 0 / 4 | 0 / 4 | 4 / 4 |
| Four seated grips | 4 / 4 | 0 / 4 | 4 / 4 |
| Four approaches ending short | 4 / 4 | 0 / 4 | 4 / 4 |
| Two idle endings, endpoints only | 2 / 2 | 0 / 2 | 2 / 2 |
| Same four returns with three different edits each | 4 / 12 | 0 / 12 | 12 / 12 |

These are **development checks**. The [initial plan](visit-timing-protocol.md) defines the required phases and padding. For the [comparison](visit-poses.json) all three methods share one browser decode per film and the same verified presentation times. We used a fixed 12 Hz grid with the actual final frame. The first [motion run](visit-timing.json) stretched the grid slightly to meet that endpoint. Near the end of some movies, two requests fell within a millisecond of frame boundaries. Separate runs could decode neighbouring images. Changing the clock affected some individual proposal times and increased the number of action phases seen by motion from four to six. Its complete count stayed at zero. The updated browser test reproduced all 14 grids, choices and padding cases in two runs.

## A harder test changed the recommendation

Before running any of the three pickers on the [MERL timing test](visit-windows.md), we froze the new method and the evaluation separately. Each of 138 annotated gestures had four versions with different amounts of surrounding footage. The question was whether pictures two to five showed both the reach and the withdrawal for the same event. A stationary pose in the middle was insufficient.

| Camera material | Even spacing | Motion picks | Key views |
| --- | ---: | ---: | ---: |
| 0.5 s extra on each side | 128 / 138 | 53 / 138 | 71 / 138 |
| 2.5 s extra on each side | 11 / 138 | 14 / 138 | 13 / 138 |
| All four edits, including both asymmetric cuts | 302 / 552 | 124 / 552 | 142 / 552 |

The 552 windows come from 15 people in 28 staged recordings. They are repeated edits of the same 138 events. The test supplies a gesture and its boundaries. It says nothing about alert frequency or finding that event in continuous footage. The [continuous test](stream.md) covers a separate detection problem.

**Try a clip** starts local reviews with even spacing. Adjust the two window edges to re-space the pictures around one reach. Allow more time if the earlier look or the later product state would otherwise be cut off. The scripted examples start with key views. For either source, a set of stills can hide what happened in the gaps. Choose an unclear answer when the evidence falls short.

[Check Astra's answers on the exported packets](visit-replies.md) · [Repeat the experiment](../tools/customer/README.md)
