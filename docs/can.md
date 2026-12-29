# The same can, two openings and a missed moment

**Use the local rule for this fixed shelf.** In one rendered scene, two calibrated patches of colour were sufficient to identify the start, final opening and label in all twelve placement cases. GPT-6.3 Astra got eleven with the same endpoints. Both passed every shared action control. This is a reason to look for harder cases before spending requests on routine changes.

Open **Actions → Shelf changes**. Play A → B, then choose **B only**. The can moved, but the final position agrees with the new plan. Keep that plan and switch to A → A. The same-slot return now calls for a placement check. A change detector alone would have passed the second case. The expected location belongs to the store's current plan. Treating the starting position as correct is only a demo default.

## What the experiment shows

A person looking at the shelf, a hand approaching it and a can changing position are three different observations. The [reach experiment](reach.md) holds the gaze direction fixed while the hand moves. The [shopping action study](action-test.md) asks what a short sequence adds to a still. Here the evidence is the can itself.

| Question | Astra | Local rule | Reading the result |
| --- | ---: | ---: | --- |
| Two endpoint slots and label | 11/12 | 12/12 | Both methods named the flavour 12 times. Astra left one final slot unknown. |
| Same task with five views | 12/12 | 12/12 | The local rule still uses only the two endpoints. |
| Direction with five views | 12/12 | 12/12 | Each got both directions for every swapped pair, 6/6. |
| Direction from just the two swapped pictures | 12/12 | — | The local template needs the original seated view. |
| A visible pull and return | 6/6 | 6/6 | A selected middle view already contained the key evidence. |
| No visible pull on approach or grip | 12/12 | 12/12 | No false calls of a visible return. |
| A witnessed pull establishes a history | 6/6 | 6/6 | The can was shown out and then reseated. |
| Only a grip or a missed pull | 6/6 | 6/6 | Both correctly withheld the history claim every time. |

These are 78 first answers from separate Astra contexts in Codex. There were no invalid replies. Three matched versions use Berry, Apple and Orange. One identity, motion, camera and set of openings recur throughout. The number of presentations is a test coverage count. There are no 78 independent shoppers or store visits here.

### Three cases worth opening

**See the missed slot.** In the two-image Orange A → A condition the files were byte-identical PNGs. Both appeared in order in the reader log. Astra named A in the first picture and left the end unknown. We did not replace this answer. The five-picture reading was a different context and had the correct final slot. One difference cannot establish that showing more images fixes the problem.

**Reverse the motion.** Two five-picture sequences use exactly the same images. Only pictures 2 and 4 exchange places. The centre, first and final observations are identical. Looking at just one of those fixed pictures, or at an unordered bag of all five, cannot consistently answer both directions. Astra met this test, including in a shorter version using just the changing pair. This establishes sensitivity to order here. The tracker gets both directions by comparing horizontal motion against a 25-pixel cutoff in this camera.

**Hide the middle.** A brief grip and release can produce the same five pictures as a pull and return sampled too sparsely. A visible-excursion question can be answered “not seen” in either case. A question about the intervening history requires “unknown.” Switch the question while keeping the five file hashes fixed. Replacing the middle picture with a clear view of the can away from its seat supplies the missing evidence.

## Why start with a cheap baseline?

The camera is fixed, the moving can has a saturated colour, both label windows are known, and the visible front band remains available. The rule sees those calibrations. Astra sees the two lettered openings, three possible flavours and an instruction. The exact [settings fixed before scoring and five cues](can-protocol.md) are included. The release also tests a simple absolute change threshold and a middle-image-only rule. The former matched all 12 net changes or non-changes. The latter matched all 18 visible pull controls. It was given the diagnostic instant and a constrained palette.

A new camera, a similar-colour pack, an occluding arm, movement of the shelf, a partly obscured label or a persistent pre-existing error can change this comparison. The plan example is a deterministic illustration of what staff would check. It does not record a transaction, identify a person or alter inventory.

## Build and verify

The [Blender source](../tools/scene/transfer/README.md) generates 133 frames at 24 fps. In the A → B route the fingers close around the can, lift it 6.5 mm, bring it 140 mm toward the aisle and seat it a row lower. The grip is kinematic. Surface samples, reach, bin clearance and lines of sight are checked, without a force simulation. B → A reverses that path. A → A and B → B pause at full extension and retrace a prefix. Destination and vertical motion therefore covary. See the [movie geometry and timing](can-films.json).

The study used 13 lossless 480 × 480 square crops per flavour from source frames. The playable Berry movies are compressed previews with optional animation guides. The guides did not enter any reading. **Reader ZIP** exports the cue and numbered lossless WebPs for the selected trial. The RGB data match the PNGs used in the experiment. A new reader, compression inside a client or model update can change an answer.

- [Inspect all first replies, controls and fingerprints](can-results.json). Run `python -m scripts.can_score` to recover the reference PNG hashes and re-evaluate every local measurement from the bundled pixels.
- Run `python -m scripts.can_films` to check the four 133-frame silent movies and timing. Run `python -B tools/scene/transfer/test_transfer.py` to exercise the motion without Blender.
- The [earlier literature review](research.md) covers alternative signals. [Higa and Iwamoto](https://www.mdpi.com/1424-8220/19/12/2722) motivate a simple local change control. [Buriboev et al.](https://www.mdpi.com/1424-8220/26/16/5213) use trajectory and zone information with more than one camera. [Bagad and Zisserman](https://papers.neurips.cc/paper_files/paper/2025/hash/858f1667023b82fdb4b3701acf7f6b7c-Abstract-Conference.html) motivate a direction-sensitive control. Different tasks and cameras prevent a numerical comparison across these studies.
