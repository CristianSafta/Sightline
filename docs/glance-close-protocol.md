# Is the missing signal too small?

This is a follow-up to the [first and repeated answers](glance.md). In the full pictures Astra always chose the upper can in the 36 controlled cases. We know this result and have seen the pictures. Lock this separate diagnostic before new answers or template scores. It reuses the rig and is exploratory.

## What goes to each reader

Keep only the 16 stills with up or down head pose and a hand at A or B, from both cameras with both eye targets. The 8 eye pairs are balanced by camera, head and arm. No middle tilt or resting hand is in the test. Supply each picture again in two conditions. Put the unmarked 1280 × 720 picture above a 320 px strip. In the centre of the strip include a 96 × 64 pixel crop of the eyes from this picture, magnified four times using nearest-neighbour sampling. Centre it at (495, 225) for aisle and (515, 202) for side. Those are fixed at the rounded location of the eye window in the two centre-pose references. No test pupil position sets a crop.

1. **Closer view.** Leave the two outside slots on that strip empty.
2. **With examples.** Fill the outside slots with enlarged crops from the same person's two centre-pose, hand-at-rest reference pictures in the same camera. Label them A and B with the correct directions. Put A to the left for aisle/up and side/down. Reverse this for aisle/down and side/up. One reference ordering applies to both members of a given eye pair. A and B thus each appear first equally often for each eye target.

The query occupies the same pixels in both conditions. The upper shelf view is identical to the full-picture test. A reader sees only one plate in isolation. The reference condition gives it extra information and a longer prompt. It assumes calibration of this person in this camera, an advantage that a passing shopper would rarely provide.

> One picture shows a person by two marked openings on a shelf, A above B. The panel marked NOW enlarges the eye region of this same picture. Use the eyes, head and perspective to estimate where the person is looking NOW. Use A or B for those openings, X for clearly elsewhere or U for unclear. Do not infer intent or identify anyone. Return exactly one capital letter.

> One picture shows a person by two marked openings on a shelf, A above B. The panel marked NOW enlarges the eye region of this same picture. The two example panels show this person's eyes when looking at A and B from a slightly different head angle. Use the eyes, head and perspective to estimate where the person is looking NOW. Use A or B for those openings, X for clearly elsewhere or U for unclear. Do not infer intent or identify anyone. Return exactly one capital letter.

Use one trailing LF and no quote marker on each prompt. Strip image metadata and encode as a PNG at compression level 3. Use the same packet hash and independent Codex context rules as [before](glance-protocol.md), with Python random.Random(27973).shuffle on the sorted 32 packet codes. Preserve all original replies without retry.

## Can a small local computation use the same examples?

For each camera, make a template of the mean of the two labelled reference crops. Search offsets from −8 to +8 pixels in each axis to align the query to it. Minimise mean absolute RGB error outside a central 56 × 24 rectangle. Break ties by shortest squared offset then increasing y and x. Only translations are allowed. Compare the aligned central rectangle with each reference using sum of squared RGB differences. Choose the closer one or U for an exact tie. A second rule makes the same comparison with zero offset. They always have the two references and can use pixels directly. The rules have no model-specific training data.

Apply both rules at full resolution, then after averaging 2 × 2, 4 × 4 and 8 × 8 blocks of the whole frame and repeating each rounded average back to full size. Also check JPEG quality 85 at source resolution with 4:2:0 subsampling in Pillow. Apply each transformation to the references and queries alike. The Astra panels use the original RGB only.

## Count

Count both correct out of eight matched eye pairs first. Give both cameras, correct and answered out of 16, aligned and conflicting reaches, number of upper choices and changes relative to the original. No inference about stores or people follows from this one synthetic character. The same 16 frames were used across all methods. A successful calibrated comparison would suggest information is present under those assumptions. It would not establish an ability to read an unfamiliar shopper's eyes from a distance.
