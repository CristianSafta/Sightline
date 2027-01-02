# What does each benchmark count?

The biggest scoring mismatch is the clock for hand contact. Two other choices change how results read across the project. A model can win on the frames it answers and lose on the full set. A selection method can preserve enough evidence to answer a question without showing the physical event that would prove the answer.

This review groups **138 published JSON files into 21 families**. The [inventory and numerical checks](benchmark-audit.json) include inputs, readings, controls and derived reports. Those files overlap and do not represent 138 independent experiments. The [held-out ShopBench run](shopbench-heldout.md) is the new inference in this review. Earlier scores stay under their original protocols. No Astra requests were made.

## Where the definition changes the answer

### 1. Separate first contact from completed grip

The [Astra guide](../sightline/encounters/cloud_protocol.py) requests definite contact. The [action script](../tools/scene/shopbench/director.py) starts the touch window when the grip closes. The two can be several frames apart. We replayed all 187 archived v1.2 development readings, with all action names, labels and end times fixed. A second calculation moves only the start of each touch window back to the first sampled intersection of the hand and the intended package.

| Workflow | Touch labels | Before crossing | From crossing to before grip | In official window | No matching time¹ | Perfect timed visits, official → diagnostic |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive | 94 | 39 | 52 | 3 | 0 | 18 → 55 of 88 |
| Every frame | 36 | 18 | 18 | 0 | 0 | 0 → 11 of 24 |
| Selected stills | 78 | 14 | 20 | 36 | 8 | 32 → 45 of 75 |

¹ For each labelled touch, prefer an in-window claim on the same product, then the closest early one since reach onset. An absent, late or differently identified claim can leave no match. Workflows overlap. Avoid summing them as independent videos.

For adaptive, 65 visits had the correct sequence with only touch windows missed. Earlier starts recover **37 whole visits**. The 39 stamps before the first crossing still need review. They could include anticipation, action sampling or reference uncertainty. A 12 Hz mesh test has roughly 83 ms resolution, does not test continuous collisions, may miss grazing or coplanar contact, and cannot tell what the camera made visible. A surface crossing does not prove the shopper held the item. Keep first contact and grip as separate fields in the next protocol. Freeze that protocol before collecting new answers.

The [geometry check](../scripts/shopbench_contact_audit.py) re-solves the animated right hand and checks the archived wrist and eye coordinates. It uses the rendered package mesh, includes triangles incident to hand or finger vertices and tests finite edges in both directions. All evaluated touches had a crossing by grip. [Counts](shopbench-contact.json) are a sensitivity analysis on development data.

### 2. Keep order, timing, product and intent separate

- **Inspection.** The [v1.2 turn or bring-close rule](shopbench-inspection.md) matches the question Astra received. It qualifies all 504 lifts in this release. Only 120 have a dedicated scripted inspection turn. A reader that always adds inspection to a lift therefore faces no lift-only counterexample here. Add straight transfers that stay far from the face before testing deliberate inspection. MERL's separate shelf and in-hand annotation should stay separate.
- **Identity.** The [Phase 2 resolver](../scripts/shopbench_phase2_results.py) allows unique colour and flavour aliases. The base scorer alone would give adaptive 60/88 ordered paths, dense 14/24 and stills 42/75. The published resolver gives 87/88, 23/24 and 60/75. Four, two and three visits respectively contained conflicting package descriptions. Report package conflicts separately. A unique colour can locate a drink here but cannot resolve two same-colour SKUs. Keep ambiguous names unresolved.
- **Outcome.** ShopBench retains lift, return, held, basket and misplaced events for its outcome check. Reach, attempt, touch, adjustment, inspection and timestamps can still be wrong. First-look linkage uses the first reach or attempt, including a miss. It does not predict the first successful pickup. Local gaze models produce no action list.

### 3. Put the full population next to conditional accuracy

| Study and method | Correct on all labelled | Correct on three-way shared answers | False shelf calls among outside targets |
| --- | ---: | ---: | ---: |
| GOO-Real · Astra | 352/512 | 263/375 | 26/195 |
| GOO-Real · Gaze-LLE | 239/512 | 223/375 | 34/195 |
| GOO-Real · PaGE | 274/512 | 230/375 | 45/195 |
| Retail Gaze · Astra | 320/579 | 223/402 | 42/105 |
| Retail Gaze · Gaze-LLE | 173/579 | 170/402 | 13/105 |
| Retail Gaze · PaGE | 209/579 | 165/402 | 27/105 |

The first column counts exact cell or outside, with abstentions kept in the denominator. On Retail Gaze, PaGE adds 36 correct answers overall and 14 false shelf calls compared with Gaze-LLE. Among shared answers the local ordering reverses by five. The [two-local comparison](transfer-results.md) on 410 shared answers also has an interval spanning zero. Keep missing annotations separate from abstentions. The 93 unlabelled Retail Gaze frames cannot contribute to accuracy.

On the [single-box tracker](retail-sequences.md), overlap above 0.5 is 818/1,117 (73.2%) among returned boxes and 818/3,880 (21.1%) overall. The stationary baseline actually has more overall hits (1,006). Report returned-box coverage with localization accuracy.

### 4. Name the exact test for a look or a reach

- [Attention cues](attention-cues.md) with inference allowed gives 29/60 within 10% of the diagonal, 15/60 at 5% and 28/60 correct cell or outside. The older eyes-only workflow produced 0/96 points on the overhead videos. The separate relaxed reading produced 39/96, all inferred. No measured gaze exists on those clips. This is coverage only.
- [MERL native video](encounter-native-reach.md) matches 14 of 20 labelled reaches with 5 unmatched reports out of 19. Extending both boundaries by 0.2 s gives 16 matches and 3 unmatched, raising F1 from 0.718 to 0.821. The same change gives 9 → 11 for selected stills and 3 → 5 for even stills. Keep the strict result primary. The API and Codex picture workflows differ in questions and delivery. Unmatched reports alone cannot establish hallucinations.
- [Gesture selection](triage.md) keeps 50/51 hits that were available to the filter, only 50/268 eligible gestures. [Continuous alerts](stream.md) yield 59/74 timely suggestions and recover 59/91 reaches. These are different denominators and different interventions. [Window trimming](visit-windows.md) takes even sampling from 128/138 to 11/138 gestures with both phases visible when two seconds are added on each side. The four cuts reuse the same gestures.
- [Visit replies](visit-replies.md) get all four returns correct on both schedules. Full clearance is visible on 4/4 pose selections and 0/4 evenly spaced selections. The prompt allowed the reader to infer return. Keep evidence quality separate from answer accuracy.

## Scope and scoring decisions by family

| Family | What the evidence supports | Limit or action |
| --- | --- | --- |
| [GOO-Real](benchmark.md) | Assigned shelf cell, row, column or outside marked bay | A neighbouring bay can be outside. Supplied heads remove detection. [Asking for rows](rows-results.md) differs from collapsing a grid answer. |
| [Camera and detector](camera-results.md) | Device agreement, head localization, paired camera changes and [confirmation](confirmation.md) | A matching aggregate can hide different errors per picture. Agreement alone cannot validate the target. |
| [Retail Gaze](transfer-results.md) | Instructed targets in sequences, box overlap and participant-level share error | Separate tracker start boxes, detected and supplied heads. The automatic encounter sample has its own 421 labelled moments. |
| [Attention cues](attention-cues.md) | Point distance, zone agreement and completion by evidence type | Retain radius, eye visibility rule and an explicit inferred flag. |
| [Controlled looks](glance.md) | Fixed-head swaps, hand changes and [paired photographs](referent.md) | Score both members when testing a change. A row hit can hide substantial [point movement](reach.md). |
| [Head orientation](turn-pairs.md) | Relative elevation and changed or unchanged marker across two images | [Steeper](elevation.md) can still mean the same target. Keep same-target controls and abstentions. |
| [Gaze and motion](mogaze.md) | Order of labelled looks, measured gaze before movement, [workcell](workcell.md) and [hold controls](kit-lift.md) | A gaze ray, hand overlap and a lift answer different questions. Count independent people as well as events. |
| [MERL encounters](encounter-native-reach.md) | One-to-one interval matches and reported extras | Separate binary clip presence, approach attempts and event timestamps. |
| [MERL gesture recognition](action-chains.md) | Annotated phases, [after withdrawal](after.md) and streaming delays | A reach after inspection and an inspection before a reach have different denominators. No SKU or eye target follows from these labels. |
| [Gesture selection](shelf-events.md) | Whether selected frames land inside linked phases | Keep slot order, padding and opening requirements explicit. Selection is an opportunity to observe an event. |
| [Staged visits](visit-timing.md) | Scripted look, reach and state across reused combinations | Report actual visible clearance as a separate check. |
| [Encounter comparisons](encounter-density.md) | Paired video, still and sampling workflows on the same scenes | Keep product fate, gaze coverage and point error distinct. Repeated frames add no independent people. |
| [ShopBench gaze](shopbench-heldout.md) | Visible target within 5% diagonal or correct away at scheduled times | Ignore transition labels, retain unclear misses, group by shopper and deduplicate shared openings. |
| [ShopBench actions](shopbench-inspection.md) | Ordered kinds and products, per-event windows, or outcome | Report clock and alias sensitivity above. No intent or purchase label. |
| [ShopBench selection and tracking](shopbench-track.md) | Sampled evidence and [timing](shopbench-timing.md) on the original release | A sampled interval does not guarantee recognition. Keep the release and sample schedule attached. |
| [Object paths](path-results.md) | [Scripted transfers](can.md), boxes, delayed identity and [scale evidence](shelf-scale.md) | In [delayed checks](delayed-check.md), only 72 of 346 occupied checks included the original object. Occupancy cannot establish identity. |
| [Reacquisition](recovery.md) | Finding a particular known can amid distractors | The 47 positive positions come from four positive recordings of one product. Retain negative scenes and false matches. |
| [Package identity](aisle.md) | [Cartons](cartons.md), recognition, OCR, [barcode](barcode.md) and candidate retrieval | Keep candidate present, missing, unreadable and wrong acceptance distinct. A matching SKU cannot identify an individual unit. |
| [Shelf comparison](angles.md) | Additional visual leads, [fixture](fixtures.md) correspondence and [inspection](inspection.md) decisions | Verify equipment binding independently. A second view or reader agreement cannot confirm physical change. |
| [Geometry](domain.md) | Marker detection, [metric error](metric.md), pose and [robot localization](robot.md) | Include failed detections alongside error conditional on registration. Keep simulated geometry separate from field images. |
| [Application replay](batch.md) | Import order, binding, saved counts and [visit queries](visits.md) | [Rehearsal answers](visit-pilot.md) exercise the application. Do not pool them with measured predictions. |

## Reproduce

Run from the project root in the project environment. The first check hashes the published JSON inventory, verifies key denominators and cross-checks the alternative clock against the official results. It converts CRLF to LF before hashing, matching the repository and release archive. All other bytes count. It does not fetch datasets or run models.

```sh
python -m scripts.benchmark_audit --check
python -m scripts.recheck
python -m scripts.attention_cues check
python -m scripts.encounter_native_reach
python -m scripts.encounter_video
python -m scripts.encounter_density
python -m scripts.shopbench_phase2_results --check
python -m scripts.shopbench_reach_results --check --root output/ShopBench-v1.1/shopbench
python -m scripts.shopbench_inspection_results --check
python -m scripts.shopbench_contact_audit --check
python -m scripts.shopbench_heldout --check
```

The broader [release verifier](../scripts/audit_release.py) also ran offline. Its 80 result entries include integrity, agreement, and implementation checks. They are not 80 independent experiments. Some legacy studies retain only aggregates or coded decisions, so this review cannot independently adjudicate every original frame. Geometry replay needs the local rigs and v1.2 references. Held-out verification needs the full local release and saved predictions. See [reproduction](reproduction.md) for the separate study prerequisites.
