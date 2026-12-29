# Could a two-frame check save staff time?

**Astra thinned the review queue substantially but missed our preset recall target.** A low-cost local detector proposed 137 moments in twelve minutes of staged shopping. Asking GPT-6.3 Astra for a reach at the last of two frames reduced the queue to 74. Of those, 59 caught a reach within the first second and 15 were false alerts. A stricter local filter alone caught 52 with 39 false alerts.

The result points to a specific next step. Improve which moments get offered for review. Even a perfect filter could have caught only 65 of 91 reaches in time. Moving from two to five frames on the same candidates used 411 extra images, missed six more reaches and avoided three more false alerts. We did not measure staff time, service delay, a purchase, a stock problem or a financial outcome.

Open **Actions → Alerts**. Change the rule and look at both the hits and the false alerts. Switch to **Whole reach** to remove the first-second deadline. The threshold slider changes only the exploratory local comparison.

## What was fixed before scoring

In [the first study](action-test.md) we deliberately centred the camera window on an action selected using labels. A live detector has neither that advantage nor future pictures. We used a [separate protocol](stream-protocol.md) with new people, one uninterrupted minute each, and observations up to the instant the detector fired. The development and evaluation groups come from the publisher’s training split. The camera, shelf and setting are shared.

- Develop on the first sessions of eight participants. Train a 48-tree CPU forest from motion and appearance changes, at ten observations per second. An alert needs three successive positive ticks. Cool down for a second. Limit proposals to 20 per minute. Pick a second, stricter vote cutoff of 38 out of 96 on held-back development people.
- Replay participants 9–20 from frame 1 to 1,800 each. All 21,600 frames of these twelve minutes contributed, including quiet periods. A second decode reproduced the exact frames. There were no proposals over the cap. Of 91 reaches, 12 lasted less than 0.7 seconds and one ran beyond the end of the minute.
- Give a new Astra context either the first and last or all five images of a trailing 0.533-second interval. Ask for the visible action at the last image. Each first reply counts. Only a reach retains the trigger. All 274 presentations used separate GPT-6.3 Astra contexts in Codex. The recorded input order comprised 959 image views. Neither arm had a failed presentation, invalid reply or explicit unknown. The labels were opened only after freezing the answers.
- A hit needs an active reach and a trigger in the first 30 native frames of that reach. One event can earn at most one hit. A late or duplicate alarm is false. Observation delay ends at the trigger frame. These are retrospective measurements of a causal input window. No live service ran at camera speed.

## Results

| Filter | Timely hits | Missed | False | False/min | Recall | Precision | F1 | Astra requests | Images |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All triggers | 65 | 26 | 72 | 6.00 | 71.4% | 47.4% | 57.0% | 0 | 0 |
| Strict local | 52 | 39 | 39 | 3.25 | 57.1% | 57.1% | 57.1% | 0 | 0 |
| Two frames | 59 | 32 | 15 | 1.25 | 64.8% | 79.7% | 71.5% | 137 | 274 |
| Five frames | 53 | 38 | 12 | 1.00 | 58.2% | 81.5% | 67.9% | 137 | 685 |
| Confirm with two | 48 | 43 | 8 | 0.67 | 52.7% | 85.7% | 65.3% | 91 | 182 |
| Confirm with five | 42 | 49 | 6 | 0.50 | 46.2% | 87.5% | 60.4% | 91 | 455 |
| Rescue with two | 63 | 28 | 46 | 3.83 | 69.2% | 57.8% | 63.0% | 46 | 92 |
| Rescue with five | 63 | 28 | 45 | 3.75 | 69.2% | 58.3% | 63.3% | 46 | 230 |

“Confirm” asks only about strict positives and requires agreement. “Rescue” accepts strict positives and asks about the remainder. These four alternatives replay the existing replies. Their workloads assume only that rule runs. The local detector still processes the full video. Each recording lasted one minute with deliberately frequent movements. The false-alert rates cannot be extrapolated to a shift in a real store.

### Why the decision is a miss

The primary two-frame rule needed both a 25% false-alert reduction against the **strict** comparator and a recall loss of at most five percentage points against **all triggers**. The false-alert target passed. The loss of six of 91 events is **6.59 percentage points**, beyond the limit. That point estimate determines the miss. Uncertainty still includes smaller losses.

| Change | Recall difference, percentage points | Reduction in false alerts |
| --- | ---: | ---: |
| Strict → two | +7.69 [0.87, 15.79] | 61.54% [46.88, 71.88] |
| All → two | −6.59 [−11.67, −1.27] | 79.17% [71.43, 84.62] |
| Strict → five | +1.10 [−5.13, 7.90] | 69.23% [48.39, 85.71] |
| All → five | −13.19 [−19.77, −7.23] | 83.33% [73.53, 91.67] |
| Two → five | −6.59 [−13.25, 0.00] | 20.00% [−7.14, 50.00] |

Each interval is a paired 95% participant bootstrap over pooled counts. All 20,000 draws had defined denominators. This quantifies variation across the twelve participants in this sample. It leaves variation between cameras, stores and model versions unmeasured.

**Could a different local threshold have done the same job?** On the 97 integer thresholds applied to this detector, the fewest false alerts with at least 59 hits was 55. With at most 15 false alerts the most hits was 36. This is a descriptive sweep on this set. A different detector could trade off the two errors differently.

## Where the errors came from

- Sampling once every three seconds with perfect classification catches **19 to 34** timely reaches depending on the starting offset. The mean over 90 phases is 27.07. A uniform 20 checks per minute gives 240 opportunities in total. The motion detector offered 137. Its advantage is timing, even with an imperfect filter.
- The strict local rule generated 15 false alarms during shelf inspections and six during product inspections. Two frames reduced these counts to two and zero respectively. Of its 15 remaining false alerts, five were outside annotated activity, four came too late in a reach, three during a hand already in the shelf, two during shelf inspection and one during withdrawal. No retained false alert was a duplicate.
- Two frames caught four of the twelve short movements. Five caught three. The scorer used under 21 native frames for this descriptive breakdown. The protocol specified reporting short movements without fixing that cutoff.
- Among timely matches the median and 90th percentile lags were 0.467 s and 0.807 s for two frames, 0.467 s and 0.800 s for five and 0.483 s and 0.763 s for the strict filter. A model service would add delay after that.
- Giving a detector credit until each reach ends changes the hits to 66 for all triggers, 52 for strict, 62 for two and 54 for five. The relaxed rule answers a different question. We kept the original clock for the decision.

The next independent trial should include quiet footage, new camera views and fresh labels. Test earlier proposals, log actual end-to-end latency, and compare against a trained temporal detector with the same access to past frames. Once an event is located, check whether the product itself moved. That is the subject of the [motion note](motion-evidence.md).

## Recheck

[Anonymous results](stream.json) · [Protocol](stream-protocol.md) · [Reproduction](../tools/merl/README.md#continuous-recordings) · [Scoring](../scripts/stream_metrics.py)

Run `python -m scripts.stream_check` without any footage. This recalculates rates, workload, routing identities, timing sensitivity constraints, the threshold sweep checks, phase statistics and the decision. It cannot independently derive individual responses, label timing or resampling intervals. A separate audit using the private records reproduced the primary event counts and paired intervals.

[MERL Shopping Dataset](https://www.merl.com/research/highlights/merl-shopping-dataset) © 2016 Mitsubishi Electric Research Laboratories, [publisher conditions](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt). The source footage, individual records, frame sets and trained detector stay out of distribution. The paper by [Singh et al.](https://doi.org/10.1109/CVPR.2016.216) uses a different metric. See the protocol for the onset and alert literature behind our choice.
