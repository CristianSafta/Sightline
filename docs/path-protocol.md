# Did the can come out and go back?

## The test

In the [first shelf experiment](can.md) the middle view already contained the key evidence. The [pencil demonstrations](motion-evidence.md) raise a different question. Can a reader choose what to inspect by following an object, then show a frame that actually establishes the event?

This is a controlled check of timing and evidence in one rendered setup. The case design, camera coordinates and local detector reuse a known scene. There is no claim of generalization. Use synthetic images only, no audio or text about private actions. All clips use one colour. No outside scene data goes to a reader.

- Decode the distributed A → B film chronologically at 24 fps. Use the original 480 × 480 crop beginning at (512, 132). Encode the crop once per source frame as WebP at quality 94. Decode it before any scoring or presentation. Use the same decoded RGB image for every recurrence. Both hands and openings can move into the crop. The reference uses the renderer’s poses in [can-path.json](can-path.json).
- Make 397-frame silent sequences. Each spans three movements with shared rest frames, 132 frame intervals per cycle. Local phase j runs 0…132. Set the source pose to min(j, 132−j, limit) for A, or 132 minus that result for B. The limit is 56 for a pull and 35 for a grip without movement. The latter remains on the support. This synthetic hold makes the timing easy to verify.
- For each opening, put a pull in cycle one, two or three, or use three grips without a pull. Also cover the possible movement in cycle two or three by replacing phases 36…96 with solid grey. In each gap case, a grip and a pull generate byte-identical observations. Never score these pairs as two independent presentations. There are six visible returns, two fully observed stationary cans and four unresolved histories. All first and final pixels are identical within an opening.
- A witnessed return requires a visible frame where the entire can body has cleared the front plane, verified from the renderer. That interval is phases 52…80 for a full excursion. Report both the decision and whether the supplied evidence frame falls inside that interval. A hand, a grip, a shift within the opening or the script alone cannot earn credit.
- The design places two pulls off the regular sampling grid for each opening. Report the average visibility over all 397 rotations of five evenly spaced cyclic samples, indices (phase + floor(i × 397 / 5)) mod 397, i = 0…4. This is an additional opportunity check. It does not require an Astra reading.

## What a reader gets

1. **Even five.** Show exactly frames 0, 99, 198, 297 and 396.
2. **Selected five.** Use the original local label template at the first seat, with the [existing search](../scripts/can_study.py) at three scales and a 0.4 correlation cutoff. Rank interior frames by horizontal movement out into the aisle (decreasing image x), breaking ties by earliest frame. Space choices by at least 36 frames from each other and the endpoints. Keep the first three eligible choices and both endpoints in time order. Missing or untracked frames sort last. The selector sees the completed clip. Log the full decoding burden separately from model images.
3. **Video with tools.** Supply the entire recording as a lossless FFV1 Matroska file, with no filename hints. The reader may inspect the recording repeatedly, write local measurement code and choose views. No answer key, other clips, shared code or internet. This measures an Astra workflow with tools. It does not isolate a native video model or establish real-time speed.
4. **Local rule.** Keep a return if a tracked can moves at least 55 px outwards from the initial label position and ends seated at the same opening. Give the earliest maximum as the witness. Otherwise, call a stationary history only with continuous coverage and all positions within 15 px of the start. Withhold in all other cases. Also score a selector that ranks the same candidate frames by mean absolute RGB difference from the first crop, excluding grey gaps. Give that selector perfect recognition of visible returns to measure the information available to a reader.

Use the following instructions exactly. The input description is the first paragraph, followed by the shared task. Replace INDEXES by the actual list, separated by a comma and a space.

> Five numbered PNGs sample one silent recording in time order. The zero-based source frame numbers are INDEXES. Many frames have been omitted. Base your answer only on the five pictures.

> The complete silent recording is clip.mkv, 397 frames at 24 fps. You may inspect it at any times, measure pixels and write local analysis code. Use zero-based frame numbers.

> A hand approaches a red drink can on a shelf. The camera is fixed. Did the can clearly come out of its opening into the aisle and go back? Follow the can itself, not just the hand. Choose return if shown and cite the single source frame where it is most clearly out. Choose stayed only if continuous evidence establishes it remained seated throughout. Choose unknown if the history cannot be established, including when an unseen interval could hide an excursion. Grey frames mark missing footage. Do not infer intent or a purchase. Return exactly one JSON object with result equal to return, stayed or unknown, and frame equal to an integer source frame number for return or null otherwise. No other fields or text.

## Scoring

The primary result is supported returns out of six visible departures at the same five-picture reader budget. An answer requires the decision and a supplied source frame in the clear interval. Also report unsupported return claims out of six negative or unresolved controls, stationary calls on the two fully observed grip-only videos and withheld histories on the four gaps. For a sparse presentation the correct history reply on a grip-only sequence is unknown. Report accuracy for the available evidence separately from event coverage. Never let a correct guess without a valid frame earn event credit.

Deduplicate identical inputs including cue and timestamps before reading. Shuffle the joint queue using Python random.Random(260361). Each unique presentation gets one fresh GPT-6.3 Astra context in Codex. Retain its first reply. Verify tool access, source paths and response format. No repeats after seeing an answer. Count any error or invalid response as a failure. The local replay verifies every cited frame, image digest, path decision and count. Use no confidence intervals on repeated poses. A win over the fixed pictures shows a timing advantage here. Beating the local method would require independently useful information beyond frame selection.

No identifying footage, trained weights, private reader logs or temporary video copies enter the distribution. The public evidence includes only the rendered crops, answer fields, reference geometry and replay code.
