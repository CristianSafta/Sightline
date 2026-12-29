# When is another reading worth asking for?

This is an exploratory reuse of the [paired elevation study](elevation-protocol.md). We have seen the full Intel results and the [turn comparison](elevation-turn.md). Collection of the 550 isolated Astra replies is in progress. We have checked presentation logs. We have not scored or inspected partial Astra outcomes against the key. Freeze the following before merging the replies. Do not change any prompt, thresholds or sample. This is a hypothetical routing comparison, with no additional model requests.

The local 2° rule withheld 68 of the 150 different-marker pairs and all 50 same-marker comparisons. Can a second reader recover information there? Conversely, could an agreement requirement reduce directional answers when the marker stays put?

Use the whole original frame comparison from Intel and the **visible** unmarked pair answer from Astra. The local rule sees head boxes. Never give the measured pose or local prediction to the other reader. The same-marker pairs use Astra’s **same** task and the same two local frames. Ignore the reversed layouts and covers. Keep all pairs, including five detector failures among changed markers and two among short controls. U covers a tie, a withheld answer or a failed presentation.

| Rule | What to do | When to count an Astra call |
| --- | --- | --- |
| Intel | Local choice without a cutoff | Never |
| Intel 2° | Local choice with the 2° cutoff | Never |
| Astra | Use Astra alone | Every pair |
| Fill unclear | Use Intel 2° when it picks a direction. Otherwise use Astra. | Only when Intel 2° is unclear |
| Check small differences | Keep Intel 2°. For an unclear call, use Astra only if it agrees with Intel’s direction before the cutoff. Leave a failed detection or tie unclear. | Only if Intel gives a direction below 2° |
| Require agreement | Keep a direction only if Intel without a cutoff and Astra agree. | Only when Intel gives a direction |
| Check every strong call | Keep a direction only if Intel 2° and Astra agree. | Only when Intel 2° gives a direction |

For each rule report correct, opposite and U on changes. On short controls report directional answers and U separately. A direction on the same marker cannot demonstrate a switch. Show calls for each group, without estimating dollars, latency or value. Report which changes are recovered or lost relative to Intel 2°, and a separate breakdown of the local withheld group by whether it failed detection or fell below threshold. Check on the subset where measured head tilt points away from the instructed change. Use the same 50-person draws as the primary study to describe variation in paired differences of correct, opposite and short-control directional rates.

The near marker was almost always recorded later. These are closely framed repeated views of 50 people performing a laboratory task. Short controls and different-marker pairs come from different recording conditions. There is no independent turn test of these routing rules and no retail operating threshold follows. The [field pilot](visit-pilot.md) would need new predictions and references. No rule will silently overwrite an unclear shopper observation.
