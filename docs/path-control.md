# Would the same pictures work without timestamps?

This is a **post hoc** check, specified after the main [return test](path-protocol.md). An independent audit spotted a shortcut. In the six displacement-selected positive cases, the first supplied source index not divisible by 36 is a valid witness. No such index appears in the six control packets. This rule fits the chosen motion, spacing and hold times. It does not establish that any reader used the shortcut.

## Evidence before the follow-up

The main test obtained six supported returns from six displacement-selected sets and two from six even sets. This is a property of a selection workflow in a rendered sequence. The same calibrated tracker can also make the decision by itself. The follow-up asks whether the visual evidence survives removing the clock and whether decisions change when only one picture changes.

## Controls

Freeze the following additional readings before running them.

1. Give new readers the same displacement-selected pictures from all twelve cases in their original order. Remove the timestamps. Ask for the ordinal number of the evidence image, with the first image numbered 1. Convert the answer to the source frame only after reading.
2. For each visible return make a matched negative. Keep all five original selection times. Replace just the evidence picture with the same opening and instant from the grip-only sequence. Assert exactly one changed picture per pair. These are controls on the evidence, not continuous alternate movies. Checking the assignment before reading revealed that replacing the entire first cycle would also change an adjacent picture in which the can has a small lift. Retain that adjacent picture unchanged. Score the altered version without timestamps as above.
3. Read the same six matched negatives with their original source timestamps and the exact original prompt. Use the six original positive readings as their counterparts. The timestamp-only rule must now call a return on each negative. The proper sparse answer is unknown with no witness.
4. Deduplicate identical cues and pixels within the follow-up. Randomize unique presentations together using Python random.Random(263661). Use a fresh GPT-6.3 Astra context in Codex per unique presentation. Show the prompt and five ordered, unlabelled PNGs once. Verify the inputs and first answer. No re-asks. Invalid answers earn no credit.

The reference requires a cited frame with the entire can clear of the opening. Report supported returns, unknowns, false returns and both-correct pairs. Do not pool the main and follow-up counts or treat reused pixels as new independent evidence. This is a test of a possible shortcut, not a general estimate of visual reasoning.

Use these two paragraphs separated by a blank line for readings without source times.

> Five numbered PNGs sample one silent recording in time order. Many frames have been omitted. Base your answer only on the five pictures. Refer to them as image 1 through image 5 in the order supplied.

> A hand approaches a red drink can on a shelf. The camera is fixed. Did the can clearly come out of its opening into the aisle and go back? Follow the can itself, not just the hand. Choose return if shown and cite the single image where it is most clearly out. Choose stayed only if continuous evidence establishes it remained seated throughout. Choose unknown if the history cannot be established, including when an unseen interval could hide an excursion. Grey frames mark missing footage. Do not infer intent or a purchase. Return exactly one JSON object with result equal to return, stayed or unknown, and frame equal to an integer image number from 1 through 5 for return or null otherwise. No other fields or text.
