# Should the operator draw fewer cells?

**Try asking for rows directly when shelf height is the decision. Check looks away before trusting the result.** In 60 staged photographs, GPT-6.3 Astra in Codex correctly assigned six more pictures when asked about two rows. It also assigned two more outside targets to the shelf. All extra false shelf calls came from the second camera.

In Sightline choose **Workspace → Try one photo → Reveal without guessing → Compare two rows**. Select a saved answer, show a miss, then inspect the two cameras separately. To try either setup on the sample survey, choose **New photo survey → Try a sample photo**. The row choice uses a two-row, one-column grid.

## Compare both methods at the same level

We used the same 60 [GOO-Real](https://arxiv.org/abs/2105.10793) pictures, corners, head boxes and normalized JPEGs as the [survey experiment](survey-results.md). For the first method we grouped the original app answers into upper and lower rows. For the second we showed a fresh reader each picture with a two-row guide. The reader could still choose outside or unknown. The [protocol](rows-protocol.md) defines the scoring rule, images and 10,000 participant resamples.

| Grid given to Astra | Correct row or outside | Wrong | Withheld | False shelf calls |
| --- | ---: | ---: | ---: | ---: |
| Six cells, grouped after reading | 39/60 | 3 | 18 | 1/23 |
| Two rows | 45/60 | 4 | 11 | 3/23 |
| Six cells, camera 0 | 19/30 | 0 | 11 | 0/14 |
| Two rows, camera 0 | 24/30 | 0 | 6 | 0/14 |
| Six cells, camera 1 | 20/30 | 3 | 7 | 1/9 |
| Two rows, camera 1 | 21/30 | 4 | 5 | 3/9 |

The paired difference in correct outcomes per photo was **+10.0 percentage points**. The 95% participant bootstrap interval ran from +3.3 to +18.3 points. These are single readings. Resampling people cannot quantify variation from asking a second time. Differences in the marks, prompt options and reader can all influence an answer.

Both methods agreed on all 41 shared answers. The 18 photos originally left unanswered account for six additional hits, two additional errors and ten continued abstentions. One original error became unanswered. Among answered pictures, 39/42 (92.9%) and 45/49 (91.8%) were correct. All 72 new replies, including the synthetic examples, passed the parser on the first attempt.

A same-row error can become a hit when a question gets easier. Four of the original seven errors involved the right row and wrong cell. That explains why the starting value here is 39 instead of 35. Both lines in the table already allow that credit.

## The lower shelf happened to have the right total

Astra assigned ten photos to the lower row. The instructions specified ten. Seven photos overlapped. Three lower targets were withheld, and three outside photographs replaced them. For camera 1, just two of five lower-row calls matched. A shelf planner should check missed and false assignments separately even when a total appears to validate the display.

The 12 synthetic stills tell a different story. Two transitions had no target and were excluded from scoring. For the other ten, asking directly about rows gave seven correct calls and three wrong. The six-cell guide yielded one correct outside call and nine withheld. All nine shelf calls in the direct method were upper, including the three lower targets. This one animated person cannot validate lower-row detection.

The local Gaze-LLE model receives the unmarked photo. Its direct two-row outputs matched grouping the original answers on all 72 inputs. This checks that the app changed the question without shifting the target geometry on these examples.

## What to test next

The [next study](camera-results.md) used the two-row workflow and detected heads on 78 more images of a different group in this scene. Both methods assigned 13 photos to the lower row. The intended targets revealed three more matches with Astra, all on camera 0.

Pick a camera position and a resolution before measuring a new set of consenting people. Include upper, lower and outside targets at each view. Repeat each guide with independent readers and set a limit for false shelf calls before interpreting improvement. There is no evidence here about paid API performance.

The [archived choices](rows-choices.json) contain the submitted labels and input checksums. The [paired counts](rows-results.json) include the full reference by pair of answers, participant differences and synthetic records. Run `uv run --no-sync python -m scripts.audit_release` to verify the comparison offline. No retail images are distributed.
