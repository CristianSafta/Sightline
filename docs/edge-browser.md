# What changes in Chrome?

**In Chrome, 58 of 138 eligible gestures had all three phases available in five pictures.** The system offered 323 suggestions from 245 input clips. One proposal can span an inspection, a reach and a withdrawal without revealing the product. The movement search gives a reviewer starting points. It cannot settle an interaction on its own.

Try **Shopper → Evidence → Find motion** and choose Chrome. The app's manual review starts with a short clip. We tested the full fixed-camera recordings without asking anyone to choose which moments mattered. We cut each one at key frames, sampled each piece through the app, counted every proposal and mapped its actual picture times back onto the original recording. This uses the full suggested set with one second of context on either side where available. If a reviewer keeps an existing opening and ending, the result can differ.

| Clock | Suggestions | Matched of 425 | Extra | Both of 138 | All three of 138 | Strict of 138 | All three of 73 intact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Continuous, OpenCV | 421 | 254 | 167 | 87 | 72 | 69 | 40 |
| Cut, OpenCV | 381 | 231 | 150 | 78 | 62 | 56 | 38 |
| Cut, Chrome | 323 | 192 | 131 | 68 | 58 | 51 | 36 |

See the [full recording results](shelf-events.md) for the exact measures. The same 15 participants and 28 recordings underlie all three rows. Of the 138 gestures preceded by an inspection and followed by a withdrawal, 73 fit inside a clip including the complete preceding inspection and the end of withdrawal. A split gesture can still get credit if the retained part includes all required pictures. The main comparison counts all 138.

## Fewer useful sets, fewer suggestions

- **Cuts on the offline clock.** Relative to the continuous recording, 56 gestures kept all three phases, 16 lost a phase or a match and six gained coverage. The change was −7.25 percentage points (95% paired interval −12.58 to −2.50). Resetting at each cut also changes the sampling phase.
- **Chrome on the same cuts.** Compared with cut OpenCV, Chrome gained eight and lost twelve (−2.90 points, −7.69 to +2.88). Both succeeded on 50. These are different pipelines for selecting and scaling pictures. We cannot attribute the difference to a single decoder setting.
- **Chrome compared with continuous.** Both succeeded on 52. Chrome gained six and lost 20 (−10.14 points, −14.82 to −4.55). All three comparisons kept participants together for 20,000 resamples. This describes variation at one camera.

Chrome opened all 245 files. Among these, 65 had no proposal and 99 had several, leaving 81 with one. There were 43 proposals with at least one outer context time past a boundary. There were 131 proposals with no reach at the cue and no duplicate matches. Of 192 matched reaches, 172 cues fell within the first second. Playing every proposed span once would take 21.12 minutes from 64.26 minutes of footage. We did not time the reviewers. Automated timing can miss short actions and the proposals depend on camera placement.

## Picture identity

All 115,662 native frames decoded to identical YUV values before and after the remux. Each cut pipeline sampled 46,498 previews. Only seven clips had the same list of timestamps across both methods. They shared 46 five-picture sets. In 50 clips the sets agreed exactly, including clips with no proposals from either method. For one suggestion in each of the 28 recordings we also reopened all five pictures at full resolution and verified that all 140 actual timestamps matched their previews.

The original offline replay uses a regular 12 Hz grid rounded to the nearest native frame. Chrome uses the app’s requested times, actual presentation timestamps and canvas scaling. This matters most for short motions. The motion search runs in the browser and the automatic test used an offline page. Only aggregate results are included here.

## Recheck

Run `python -B -S -m scripts.events_check` without any data downloads. To replay from licensed materials, first reproduce the [whole recordings](shelf-events.md#reproduce), including all input videos. Close other copies of the same test first. Use a machine with Chrome and H.264 decoding support. We used Chrome 159.0.8154.113 on Windows. Different media stacks may change the clocks. The scorer checks the original timing digest before opening the labels.

```text
python -m tools.shelf_events.cuts --prepare
python -m tools.shelf_events.short --prepare
node tools/shelf_events/browser.mjs --prepare
python -m tools.shelf_events.browser_score --seal
python -m tools.shelf_events.browser_score --publish
python -m tools.shelf_events.recount
```

The last command independently reconstructs activity masks from the original annotation files, makes new matches and weights by person. It agreed with the main counts and all 16 paired comparisons and intervals across both reports. It uses the same saved proposals. It cannot check the publisher's labelling or field transfer.

[Protocol](edge-browser-protocol.md) · [Counts](edge-browser.json) · [MERL Shopping Dataset](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) © 2016 Mitsubishi Electric Research Laboratories. Singh et al., [CVPR 2016](https://doi.org/10.1109/CVPR.2016.216).
