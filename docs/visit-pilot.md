# Can a camera link a look to a reach?

This offline kit tests [Shopper’s two-row observation](customer.md) on **one six-second visit at a time**. A useful first question is whether the opening reader still finds the correct row when someone reaches elsewhere. A second is whether an item already in hand, a near miss or a seated grip leads to a false removal claim.

## Rehearse without people or recordings

From the project root, use Python 3.12 and a new folder. The commands use the standard library. They never open a video, contact a model or send anything.

```powershell
python -m tools.visit_pilot rehearse .local/visit-check
```

Load `rehearsal-counts.json` in **Shopper → Counts → Open counts** to inspect the predictions. Open `rehearsal.json` to see how they scored. The private forms include one practice slot and two evaluation slots.

**These are invented answers.** On 96 synthetic evaluation visits, 16 links lack a reference. Of the other 80, 60 are correct, eight wrong and 12 unanswered. The denominator stays 80. Of 40 confirmed removals, the reader misses 24. It reports 12 removals on 48 controls. These numbers check the software only.

Try the example's eight matched pairs. In each pair the measured opening changes rows while the reached row stays the same. The mock head reader gives the same row twice on every pair. It gets half the individual openings right and zero pairs right.

## Set up a separate pilot

Obtain informed consent from adults in a controlled setting. Explain the three recordings, who can see them, storage, deletion and withdrawal. Keep bystanders out. Offer breaks and let people stop at any time. Use lightweight objects on two stable, comfortably reachable rows. Keep the folder in private local storage outside any sync or shared release folder. The sizes below are an example for checking logistics.

```powershell
python -m tools.visit_pilot plan .local/row-trial --practice 2 --held-out 6 --late
```

1. **Assign people before recording.** The coordinator reserves each volunteer once in the shuffled order of distinct `slot` values in `private/routes.csv`. Honor the assigned split. Keep any consent register separate. A different slot for the same person defeats the split.
2. **Print the two private card files** in `private/` on A4, six cards per sheet. Keep each slot in card order. The coordinator can use the matching cues CSV as a checklist. Keep cards, instructions, identifying slates and spoken cues out of the test images and audio.
3. **Practice first.** Use practice only to choose viewing geometry, timing, extraction rules, prompts, head-direction method, reference checks and cost measures. Freeze them before evaluating fresh people. Keep held-out results closed until every answer is in.

Each person gets 24 shuffled cards. Each opening target A or B combines with both reach targets and five actions per reach. The actions are a stop short, a seated grip, a removal with return, a removal held out and a removal with the final view covered. For each opening, two more controls keep hands down or hold a spare in front of the shelf throughout. Neither involves a fresh reach. Half the covered endings are returns. The hidden ending is balanced against each individual row cue, without crossing every combination.

`--late` crosses each card with both later targets for 48 visits per person. Omit it for the shorter deck and free viewing after one second. In that shorter deck, the covered ending varies with whether the opening and reach cues agree within a person. Avoid drawing conclusions about that interaction. The [virtual shelf analysis](virtual-shelf.md) motivates the second observation. Here it is a fixed-time sample. Volunteers need never follow an uncomfortable cue. **Score what actually happened, even on a missed cue.**

### Record and separate the evidence

- Keep a fixed aisle camera, a synchronized side camera showing clearance of the shelf lip, and a calibrated wearable eye tracker with a scene view. Validate both targets and an off-shelf point at working distance before and after a block. Use sync marks at both ends and check clock drift for all three streams. Log failures and residual timing uncertainty privately.
- A workable practice rhythm uses a start cue at 0 s, a second look at 1 s and hand movement from 1.5 s. Aim to approach at 2.5 s, show a removal clear by 3.75 s and return after 4 s when instructed. On covered trials, hide the ending from the aisle camera only, after clearance. End at 6 s. Reset both items between visits.
- Freeze the image times before evaluation. One example uses an opening still at 0.5 s and hand images at 2.25, 2.75, 3.75 and 5.5 s. The optional later reader gets 2.25 s alone. This is 250 ms before the **scheduled** approach. Actual grips can occur earlier, later or never. Do not retime pictures to rescue a missed action.
- Only the coordinator uses `private/routes.csv`. For each `capture`, make separate packets labeled by the opaque code for that role. Remove original filenames, metadata, audio, timestamps, ordering clues and any visible script. Give a reader **one role's form and corresponding inputs only**. Each form has its own codes and order. Keep reference staff, predictors and the coordinator separate. The kit does no file redaction or access control.

For recordings on this schedule, [prepare blind packets locally](visit-packets.md). The optional tool samples the exact reference stills, strips audio and file metadata and rechecks the same pixels after sealing. The rendered visits in the dashboard run for seven seconds and use a different set of stills. Keep their answers separate from the six-second pilot.

### Keep exploratory rechecks separate

In the ordinary app, [Mark a reach](hand-timing.md) changes the middle three pictures. [Recheck first look and Recheck hand](customer.md#recheck-a-doubtful-look-before-saving) can revise draft answers. The operator also chooses pictures supporting a lift or return. These choices do not establish the physical reference. For the pilot, keep the locked frames and original first replies, including answers an operator would question. To evaluate the tools separately, assign the timing method before reviewing a clip, give both sets to independent readers and record the operator’s time.

In a separate camera rehearsal, hold one target while changing head angle, then change the target with head position as similar as possible. Vary which target comes first. Check with an eye reference. [The close-view comparison](elevation.md) and [head-turn control](elevation-turn.md) explain why both checks matter. The existing visit cards randomize opening and hand instructions. They do not prescribe head angles or score this additional comparison.

### Lock the references

Use the split's CSV files. Preserve the header and codes. Enter one uppercase letter per cell, including `U` for each unsolved field. Never delete a row. A means upper and B means lower.

| Form | What the independent reviewer uses | Allowed observations |
| --- | --- | --- |
| `eye.csv` | Measured eye data synchronized to the selected stills, checked in the wearable scene | `opening` and optional `later` use A, B, X elsewhere, I item in hand, U indeterminate |
| `side.csv` | Full synchronized side view, without the eye record or script | `reach` uses A, B, N no approach, U indeterminate. Record `state` below |
| `view.csv` | The exact aisle hand pictures, without side view or predictions | `end` uses V finish visible, C finish hidden by an obstruction, U visibility uncertain |

For **eye direction**, agree on an uncertainty window before testing. Check valid samples around the still time, including measured synchronization error. Require stable support for a single target across that window and the calibrated error region. Use U for gaps, boundary crossings, drift or an unresolved occlusion. Check for a held object in front of a shelf before assigning a static row. Never substitute a head estimate, hand target or instruction for missing eye data.

For **side state**, record one observed outcome. Use U for unresolvable disagreement after a second independent check. A visible approach can count even if it stops short.

| Code | Observation in the side view |
| --- | --- |
| R | The item fully clears its place and returns there |
| H | The item fully clears its place and stays out through the end |
| O | Removal confirmed, ending unknown even on the side view |
| G | Gripped while still seated |
| T | Stopped short |
| P | A spare already in hand, no new reach or removal |
| N | Hands down, no reach or removal |
| S | Confirmed no removal, finer action uncertain |
| U | Cannot establish whether a removal occurred |

P and N require reach N. R, H, O, G and T require A, B or U. A finish hidden from the aisle can still be R or H on the side view. The separate visibility form keeps these cases measurable.

The coordinator fills `private/practice-status.csv` or `private/held-out-status.csv` by capture. Use Y for a recorded visit even with weak evidence, M for an unavailable visit and W for the whole slot if a volunteer withdraws. M and W require U in every reference field and generate no prediction rows. Handle deletion separately under the agreed consent procedure. If someone withdraws after sealing, stop using affected data and reports. This version cannot revise a locked cohort.

```powershell
python -m tools.visit_pilot seal .local/row-trial --split practice
```

The seal checks the records and generates answer sheets. Changing a reference or status afterward invalidates the join. The digest catches accidental changes. An operator with full write access can defeat it. The tool cannot detect reused footage, repeat participants or poor synchronization.

### Collect independent predictions

Separate readers or fresh contexts receive only their own images, row markers and a fixed question. The candidate can be Astra or another reader approved for those recordings. Model use and permission to share images are separate decisions. The kit requires neither an account nor an upload.

| Form | Input and question | Answers |
| --- | --- | --- |
| `opening.csv` | Opening still only. Which row do the eyes appear directed toward? | A, B, X elsewhere, U unclear |
| `head.csv` | Same still with eye detail hidden. Which row does head direction suggest? | A, B, X, U |
| `hand.csv` | Four later stills in order. Which row did the hand approach? What happened to the shelf item? | `reach` A, B, N none seen, U. `item` R out and back, H held out, S no removal visible, U unclear |
| `later.csv` | Optional later still only. Ask the opening question again | A, B, X, U |

Require visible clearance and a visible ending for R or H. If departure is clear and the finish hidden, answer U. Keep conflicting predictions as entered. A missing response, unreadable packet or timeout is U on every affected field.

```powershell
python -m tools.visit_pilot score .local/row-trial --split practice --report .local/practice.json
```

Finish the practice review, freeze the method and repeat the reference process with the reserved volunteers. Release each held-out sheet only after sealing. Collect the independent answers between these commands.

```powershell
python -m tools.visit_pilot seal .local/row-trial --split held-out
python -m tools.visit_pilot score .local/row-trial --split held-out --report .local/field.json --counts .local/predictions.json
```

## Read the result

- Start with **`methods.candidate.link`** for the exact opening and reach, including verified elsewhere and no-reach visits. I counts as X for shelf targeting. `row_link` restricts both measured targets to A or B. Inspect `same` and `crossed` separately. `complete` also requires the physical item outcome, with G/T/P/N/S collapsed to S and O unresolved.
- Accuracy is correct divided by eligible. Coverage is answered divided by eligible. Unknown references leave the relevant denominator. `answered_on_unknown` still counts unsupported answers. A null rate means no eligible observations. `reference_rows` gives measured opening by reach. The optional `later` section separates switches and cases where eyes disagree with the reached row.
- **`matched_openings`** pairs opposite measured openings within one person, with the same reached row, action (R/H/G/T), visible finish and, when enabled, same later A/B row. Pair in capture order without reuse. Inspect the number left unpaired. Each pair counts once as both correct, reversed, unchanged A/B, elsewhere or unresolved. Any U takes precedence over X. `both_links` also requires two correct reaches. The two recordings still differ in ways the protocol cannot control.
- **`head_plus_hand`** replaces the opening with the head estimate. **`same_row`** predicts the reach from the opening row. **`hand_as_look`** predicts the opening from the reach row. A missing source row gives U for either shortcut. All share the item estimate. Inspect `paired_row_link` for the shortcuts and `paired_link` for all known links. The difference is candidate-only wins minus baseline-only wins divided by eligible visits. The descriptive 95% interval resamples whole contributors 2,000 times. It is absent with fewer than two contributing people and fragile with small groups.
- **`removal`** credits R or H on R/H/O. Unanswered positives are misses. Inspect unresolved negatives alongside false claims. `returned` requires R and excludes O. `action_table` and `reach_table` break down predictions by side state. `removal_ends` separates V, C and U for confirmed departures. A physically correct guess can still appear under `claims_on_covered_ends`.
- Only `--counts` goes into Shopper. It contains candidate predictions for every recorded visit, including unresolved answers and unknown references, up to 1,000 visits. Omit it for larger or empty cohorts. Both JSON outputs omit media, codes, filenames and names. Small cells can still be sensitive.

This exercise starts from preselected visits. Before a field trial, measure missed events and false alerts per hour on continuous footage separately. Track reader time and image cost. Test whether the extra observations change a concrete layout decision under comparable stock and display conditions. Neither a returned item nor a linked look establishes a motive or a sale.
