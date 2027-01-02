# Can Astra count two short reaches before a pickup?

We set these rules before running either API method on these clips. This is a timing stress test with one animated shopper, one camera and one upper red can. The lower green can stays still.

## Same start, different third reach

Each clip shows two separate reaches that stop short, followed by a full grasp. On the third reach, the red can either comes out and goes back (case 01) or stays in place (case 02). Both films end with two cans on the shelf. The final image alone cannot distinguish them.

| Interval in seconds | Visible action expected in both films |
| --- | --- |
| 0 to 1.50 | Shopper faces the upper red can. |
| 1.50 to 3.00 | First empty reach. The hand stops short from 2.00 to 2.50, then retreats. |
| 3.00 to 7.00 | The hand is down. The head turns between rows. |
| 7.00 to 9.00 | Second empty reach. The hand stops short from 7.58 to 8.42, then retreats. |
| 9.00 to 12.50 | Another pause with the hand down. |
| 12.50 to 14.00 | A third reach ends with a closed grip. |
| 14.00 to 16.50 | Only in case 01 does the can leave its seat. |
| 16.50 to 18.00 | Both cases show a seated can and the hand withdrawing. |

Times are measured from the start. Intervals include the start and exclude the end. “Empty reach” describes the hand extending, stopping short and withdrawing empty. We cannot tell why.

## How to score the first reply

Run the [same two production workflows](encounter-video-protocol.md) once on each clip, without passing labels or past answers. Keep the first result and apply the normal evidence checks. Record a missing assessment as unresolved, with no successful checks.

1. **Count the two short reaches.** Require exactly two accepted `attempt` labels, one anchored in each of the first two reaching intervals. Count how many intervals contain a match. Also report any early `touch` or `lift` before 12.50 s. Crediting an ordinary reach as an empty attempt would obscure whether the model saw the withdrawal.
2. **Check the final action.** For case 01 require one lift and one return, in order on the third excursion. For case 02 require an explicit touch on that excursion and no lift or return anywhere. Both require no final hold, drop, restock, misplacement or basket placement. A missing event list cannot pass through silence.
3. **Check timing separately.** Record whether the first two attempt anchors fall within the extended holds. Record whether the lift was cited while the can was out and the return once seated, or the touch during the seated grip in case 02. Late evidence may support the right action while missing the precise interval.
4. **Read the text.** Review attribution to the red can, false claims of contact and contradictory descriptions. The mechanical score uses kinds and times only. It cannot check the product or the truth of a caption.

The first two reaches are reused in both clips. Four correct labels would represent just two distinct repeated motions. These checks cannot estimate real-world accuracy or prove the model understands shopper intent.

## Rebuild without an API key

Run `python -B -m scripts.encounter_cycles` from the project root. Find `case-01.mp4`, `case-02.mp4`, `fixture.json` and a contact sheet in `.local/encounter-cycles/`. The movies are silent 1,280 × 720, 12 fps, 216 frames each. Use `score("case-01", events)` from the same module on the saved list of accepted action dictionaries, or pass `None` for an unavailable reading. The builder and scorer run locally.

We reused the [original rendered poses](../tools/scene/customer/README.md) at their original speed. A 36-frame opening precedes three 132-frame branches at 24 fps. Only the holds and the order of those poses change. Every join between movements uses the same neutral pose. The early arms stop at source frames 48 and 50, where a visible gap remains between the hand and the red can. At frame 55 in the original approach control, the projected hand already overlaps the drink despite a physical gap. We chose earlier poses to make the two short reaches more legible.

The builder checks geometry against the published rig audit, decodes the pinned films, selects every second source tick, then checks timing, shared frames and visible changes in both outputs. The files share the same camera and backdrop throughout. Repeated poses and reversed motions are deliberate controls. Their durations cannot establish typical human reach or dwell times.
