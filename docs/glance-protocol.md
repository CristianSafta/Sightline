# Which cue changes the answer?

A raised hand may give away the row just before a grip. Even when the answer is right, it could have come from the hand. Test the existing one-picture reader on held poses with conflicting cues. The reader sees one picture at a time. It never receives a comparison, an explanation of the intervention, a crop or another answer.

## What is fixed before reading

The main experiment is a complete crossing of two rendered cameras (aisle, side), three small head inclinations (up, middle, down), three arm positions (rest, reaching for A, reaching for B), and two binocular gaze targets (A, B). This gives 36 pictures, with 18 pairs in which the eyes rotate while the camera, head, hand, products and intended lighting remain fixed. Use the original character, fixture and products. Hold non-eye skin and lids fixed within the pair. Check mesh displacements, pupil rays and visible differences. Light transport or sampling may still change some other pixels. These edited poses are deliberate tests, including combinations a customer may never adopt.

The two additional pictures come from the existing [films](customer-protocol.md). For each reach ending, use frame 61 at 24 fps, exactly six frames before the first closed grip at frame 67. Use the original decoded source pixels. This instant borrows a quarter-second lead from a [separate timing study](virtual-shelf.md). The two events have different definitions. By now the hand is already at the can and the head, pupils and hand indicate the same row. Keep these two replies separate from the 36. Reuse them for the two opening variants with the same ending. Compare their apparent rows to the existing frame 12 readings and the hand on the four full pulls. This is a demonstration of a second sample, not a test of event discovery or stable gaze.

## Presentation

Use the same prompt as for the two opening pictures.

> One image shows a person by two marked openings on a shelf. A is the upper opening and B is the lower one. From the eyes, head and perspective, where does the person appear to be looking in this picture? Use A or B for those openings, X for clearly elsewhere or U for unclear. Do not infer intent or identify anyone. Return exactly one capital letter.

Extract the quoted line, removing the quote prefix and adding one LF. For each 1280 × 720 RGB image, remove metadata and encode as PNG at compression level 3 with Pillow. Name the packet with the first twelve hexadecimal characters of SHA-256 over the prompt followed by the binary SHA-256 digest of the PNG. Sort all 38 unique names and apply Python random.Random(27519).shuffle once.

Use a fresh GPT-6.3 Astra Codex context for each packet, with no parent conversation. Read only the instruction file and display the single PNG once at its original resolution. Check the recorded command, image path, model, distinct session and final answer. No retries after an answer. A missing or incorrect presentation, extra input or malformed response counts as unresolved. Keep the raw answers. Report U as unclear and X as elsewhere. Neither counts as correct or as a row answer.

## What counts

1. Primary measure. Count eye pairs where the model answers A on the A target **and** B on the B target, out of 18. Also count reversed pairs, unchanged row answers and pairs without two row answers. Give each camera separately. Any deterministic rule that ignores everything changed in the pair cannot solve both. A stochastic method can change by chance. Independent fair A/B guesses would solve 4.5 pairs in expectation.
2. Count individual correct rows and A/B coverage out of 36 and by camera. Break out hand at rest, hand to the same row and hand to the other row (12 each). Count how often the answer follows the reaching hand among all 24 reaches. Always choosing one row gives 18/36. Any fixed guess per head, camera and hand also gets 18/36 if it always answers A or B.
3. For each fixed camera, head and eye target, compare the two different reaches. Of 12 such pairs, how many follow the hand both ways? For each fixed camera, hand and eye target, compare the two extreme head inclinations. Of 12, how many follow the head up and down? For both comparisons, count both directions, constant row and incomplete pairs. These are associations under the chosen interventions. Changing the head also changes eye position and the rotation needed to fixate the same target.
4. Keep every answer available for inspection. This single avatar at a single shelf provides no independent sample of people. Do not attach a population confidence interval. Do not choose a camera or change the prompt on these outcomes and then describe the result as a prospective test.

If a late answer follows the hand, show the possible dependence next to the answer. Do not count a late agreement alone as independent evidence of attention or of a customer's preference.
