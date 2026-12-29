# Which picture proves the can came out?

**Start with a product that ends exactly where it began.** Open **Actions → Shelf changes → Follow the can**. In the upper opening, choose **Pull on third reach**. Try **Even spacing**, **Track the label**, then **Biggest change**. Step between frames 314 and 316. The picture with the most change came 83 ms too early to prove a complete removal.

A [demonstration with a pen](motion-evidence.md) suggested a test. Could following an object uncover an event that fixed samples miss? The [first can study](can.md) had given the reader an informative middle picture. This time the reader needed to find the evidence or a selector needed to provide it.

## What happened

| Reader and evidence | Proved a return, of 6 | Confirmed stationary, of 2 | Withheld on gaps, of 4 | Unsupported returns |
| --- | ---: | ---: | ---: | ---: |
| GPT-6.3 Astra, five evenly spaced pictures | 2 | 0 | 4 | 0 |
| GPT-6.3 Astra, five pictures selected by label motion | 6 | 0 | 4 | 0 |
| GPT-6.3 Astra with a video and local tools | 6 | 2 | 4 | 0 |
| Label tracker with a local decision rule | 6 | 2 | 4 | 0 |

The sparse readers withheld on both stationary cases. That is the correct answer given five pictures. A trip out and back can happen between them. In the four gaps a stationary grip and a return produce exactly the same visible frames. All four methods gave twelve correct answers when judged on the available evidence. They differ in how often they **found evidence of the event**.

This is a timing experiment in one rendered scene. Two shelf openings share the same can motion. We chose the three reach times to stress a regular grid. The design contains repeated poses, fixed holds and a known camera. It gives no estimate of accuracy on a new package, a moving camera or a real shelf. No purchaser, intention or sale is inferred.

## The 83 ms difference

Each recording spans 397 frames at 24 fps. The first and last pictures match. In a full pull the entire can clears the opening in 29 frames. In the first reach these are frames 52–80. For the third, add 264.

| Third reach in A | Label shift | Scripted outward travel | Is the whole can clear? |
| --- | ---: | ---: | --- |
| F314 · largest overall RGB change | 58 px | 101.5 mm | No |
| F316 · first clear frame | 74 px | 125.5 mm | Yes |
| F319 · earliest maximum tracked shift | 83 px | 139.7 mm | Yes |
| F330 · full-video citation | 83 px | 140.0 mm | Yes |

We kept the endpoints and chose three separated interior pictures by overall RGB change relative to the first image. **None of the six sets contained a clear frame.** This is an upper bound on the evidence available to a perfect reader. We did not run Astra on those sets. The 55 px threshold of the local rule also fires early, at phase 50 in A and 51 in B. Its valid citation comes from waiting for the maximum. A trigger can request a closer look before there is enough evidence to make a claim.

Even spacing could get luckier. Five cyclic samples at 397 possible offsets include at least one valid picture on 145 offsets (36.5%) for each excursion. That is a separate visibility calculation. It uses no reader answers. Selecting by maximum label displacement requires looking through the whole clip before choosing the five images. The selector saves model pictures and still incurs decoding and tracking work. The local rule matches the strongest result here.

## What the model actually did

We gave 12 fresh Codex contexts a lossless silent file each. The task permitted video inspection, measurement code and repeated views. All used local Python. A review of the commands found five that located red regions, four that used template matching and the rest that examined frame differences, summary values or selected images. The video group made 24 image previews in total. One preview can contain many panels. Those previews do not imply a fixed frame, token or latency budget. The commands describe visible actions by this tool-enabled workflow. They reveal nothing about a fixed algorithm inside the model.

Five-picture readers got a written cue and five ordered images without tools for measuring the scene. We verified 26 independent first replies in the main run after deduplicating identical inputs, six for even spacing, eight for label tracking and twelve with video. Each recording used 397 frames, assembled from a library of 114 decoded crops plus grey where footage is missing. A separate check decoded all 4,764 frames and compared the ordered pixels, timestamps and still presentations against the assignment.

## Could the clock give it away?

Yes, in the original test. After the main results, an audit found a rule that fits every label-selected answer without using pixels. Cite the first source index that is not divisible by 36, or withhold when none exists. The timings of the selector and holds give away a possible answer. This does not tell us whether a reader used it.

We [specified a follow-up](path-control.md) and ran 16 more fresh readings, sharing an answer only across identical inputs. The clock-free version uses ordinal picture numbers. Then we change only the picture that establishes clearance. The other four pictures stay byte-for-byte identical. The intervention concerns the supplied evidence. It does not create an alternate video.

| Matched sets across six timings | Supported original | Withheld after swap | Both decisions correct |
| --- | ---: | ---: | ---: |
| Original timestamps retained | 6/6 | 6/6 | 6/6 |
| Source indices hidden | 6/6 | 6/6 | 6/6 |

There are **four distinct picture pairs** without timestamps. Different timings can produce the same five views. The timestamped positives reuse the main responses. The follow-up also includes two distinct clock-free control sets covering the six stationary or missing histories, all withheld. The result supports a role for the evidence picture in this task. It does not exclude shortcuts based on particular render features.

## Reproduce the checks

The [transfer study](can.md) and this replay compare archived inputs, image signatures, coordinates, selected frames, responses and outcomes exactly. OpenCV can round the normalized template correlation differently across CPU implementations. The [comparison](../scripts/can_study.py) allows a difference of 0.00001 in that five-decimal diagnostic alone. A change in whether the tracker returned a coordinate still fails the audit.

The [plan and prompts](path-protocol.md), [geometry](can-path.json), [first replies](path-results.json) and [control replies](path-control.json) ship with the source. After local setup, run these commands from its root.

```powershell
uv run --no-sync python -m scripts.path_score
uv run --no-sync python -m scripts.path_control
uv run --no-sync python -m pytest tests/test_path_truth.py tests/test_path_study.py tests/test_path_control.py
```

The replay rebuilds the frame choices, label tracks, case assignments, evidence intervals, input signatures and scores offline. To rebuild the full study inputs in a separate local directory, use `python -m scripts.path_study --output .local/recreate-path` and `python -m scripts.path_control --present .local/recreate-control`. The [geometry notes](../tools/scene/transfer/path-notes.md) give the independent clearance calculation. The distribution contains no private thread logs or executable analysis generated by a video reader. Repeating model calls could produce different replies.
