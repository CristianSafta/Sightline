# After the hand comes back

This is a follow-up research question dated 26 December 2026. Does seeing the preceding movement help GPT-6.3 Astra tell a person inspecting a product in hand from someone looking at the shelf? A shopper may already have been holding an item before reaching. Neither class establishes a pickup, return, fixed gaze direction or eventual transaction.

In the [earlier action experiment](action-test.md), the five-picture reader called four of fifteen labelled shelf inspections product inspections. Its success at distinguishing the direction of a moving hand did not guarantee success at this task. We used the publisher’s label metadata, including counts of eligible outcomes and paired participants, to design the comparison. We will fix these rules before collecting any new answers or using the released action scores for this question. The test group and camera recur. We have already worked with other moments from the first recordings. This is a new comparison on selected episodes from familiar data.

## Paired selection

Use all 28 recordings in the [MERL Shopping](https://www.merl.com/research/highlights/merl-shopping-dataset) publisher test split. Use one-based, inclusive frame numbers at 30 fps. For each recording sort annotations by start, end and numerical class. Check each withdrawal [a,b] in sequence, filtering in this order.

1. Require a next annotation [c,d] in that sequence. It must be inspection of a held product or inspection of a shelf. Report terminal withdrawals and other next activities separately.
2. Require an intervening gap c − b − 1 of 0 to 30 frames inclusive. Count overlaps and long gaps separately.
3. Require only the next inspection class throughout frames b+20 through b+40, with those frames inside [c,d]. Require only withdrawal throughout b−20 through b, with those frames inside [a,b]. The rest of the two annotations may overlap other activity.
4. In each first recording, reject a candidate if any picture used in the [earlier comparison](action-test-protocol.md) falls in [a,d]. Regenerate those frame numbers from the fixed selection algorithm. No second or third recordings were used there.
5. Keep one pair per eligible recording. Within each class take the lowest SHA-256 hex digest of the ASCII string `inspect1/P/S/K/a/b/c/d` using unpadded participant, session, published inspection class (4 or 5) and frame numbers. Skip sessions that lack either eligible class. Verify the two 46-frame observation spans do not overlap. Report all exclusions and numbers of people and sessions. A session has one person at one staged shelf.

## Input and reading

The decision instant is t = b + 30, one second after the labelled withdrawal ends. The timing comes from annotations. We are evaluating what a short view shows once the action has been located. The procedure cannot estimate rates of inspection among visitors, assess automatic event finding or measure response time in a store.

- **Still** uses the single lossless image at t.
- **Context** uses the same final picture with three earlier pictures at t − 45, t − 30 and t − 15. Keep the original time order. The first and second pictures show the annotated withdrawal, which may be informative or misleading.
- Forward-decode once at 920 × 680 with OpenCV, one FFmpeg thread. No crop, audio, text overlay or change of scale. Record video SHA-256 and PNG SHA-256 locally. Require the final picture to be byte-identical for both views. No identical presentations across different decisions.
- Use the [pilot vocabulary](action-protocol.md) unchanged. Append the shared paragraph to one lead sentence, separated by a blank line, with one trailing newline.

> One overhead image shows a moment in a shop. Classify the visible action at this instant.

> Four overhead images show one shop scene in time order, half a second apart. Classify the visible action at the last image using the earlier images for context.

In participant, session and then inspection class order, prepare the still and then context. Assign an opaque twelve-digit hex folder by drawing six consecutive eight-bit integers from Python random.Random(2612409). Shuffle the list of assignments with the same generator. Use one isolated GPT-6.3 Astra context in Codex per request, with only the text and the assigned numbered pictures, no tools for editing, calculations, research or memory of other tasks. Keep the first final answer. Verify model, single-use session, prompt, commands, image paths, order and reply count. Count unknown, invalid and presentation failures as misses. A failed presentation cannot score. No retries of answers.

## Reporting

The primary question is **whether the reader gets both members of a pair right**. Compare context with still on full pairs, reporting how many both succeeded on, context only, still only and neither. A constant answer of product or shelf scores half the individual decisions and no pairs. Show individual confusion counts for both arms, wrong product calls on shelf, missed product calls, other classes, withheld answers and image counts. As a check on repeated settings, split first sessions from later ones. Report conditional accuracy only alongside coverage.

Report paired 95% percentile intervals for the change in pair success, individual accuracy and product calls on shelf episodes. Resample people with replacement 20,000 times using numpy.random.default_rng(1176029) in ascending participant order. Keep their sessions and both methods together. Pool the counts within each draw. This describes variation between these participants. It cannot represent all camera or site differences. Require an improvement on complete pairs and no additional false product flags before proposing extra context as a default for this task.

Use the existing [publisher score mapping](../tools/merl/MAPPING.md) for an exploratory trained comparison. Its reader sees future views. Require all eight timestamp interpretations to map to the same valid untied chunk on both members of a session for the paired comparison. Show the coverage. An ambiguous clock cannot become a successful prediction. Published full-video scores measure something else.

This study keeps participants, recordings, assignments and per-event records local. Only aggregate statistics, code and instructions ship. [MERL Shopping Dataset](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.txt) © 2016 Mitsubishi Electric Research Laboratories. B. Singh, T. K. Marks, M. Jones, O. Tuzel and M. Shao, [A Multi-Stream Bi-Directional Recurrent Neural Network for Fine-Grained Action Detection](https://doi.org/10.1109/CVPR.2016.216), CVPR 2016.
