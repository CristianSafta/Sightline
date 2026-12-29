# Can a reader distinguish a look from a reach?

A person looks at Berry and reaches for Apple. If a reader says Apple, it might be following the hand. If it says Berry, it might always be saying Berry. Hold everything else fixed and change just the direction of the eyes. **Can the reader get both pictures right?**

Open **Shopper → Astra readings → Eyes or hand?**. Pick a row or skip to the answers. Switch **Eyes** without changing the head or hand. The magnifier shows the original pixels. The optional line uses a ray measured from the rig. Neither overlay was in a test picture.

## Why test this after a successful visit?

In four [rendered visits](customer.md) the apparent row matched the eventual reach in two of four openings at 0.50 s. At 2.54 s it matched in all four. Both openings reuse the same two reach endings. That makes **two unique pictures at each time**. At the later time, six frames before the first closed grip, the person has already reached. The nearest finger is about 2.7 mm from the can. Her head, eyes and hand all indicate the same row. The later reading could double-count the same visual evidence.

The [virtual shelf timing study](virtual-shelf.md) suggested looking a quarter second earlier. Its event is a controller pickup. The rendered event is a finger grip. Neither establishes a stable look at that instant. This small demonstration motivated a stronger control.

## One picture per reader

Cross two cameras, three small head tilts, three arm positions and two eye targets. That gives 36 pictures and 18 eye pairs. The recording includes views a customer might never adopt. The [rig report](../tools/scene/glance/README.md) checks both pupil rays and surface motion. In each pair 794 eye vertices moved and 26,485 other vertices stayed fixed. The largest pupil-ray miss was 0.027 mm at the intended band. The inherited hand rig has [known self-intersections](../tools/scene/customer/README.md#checks-and-limits).

The [first test](glance-protocol.md) and [repeat](glance-repeat-protocol.md) used separate GPT-6.3 Astra sessions in Codex. The [local comparison](glance-local-protocol.md) uses Gaze-LLE with the projected head box. One rule takes the higher heatmap peak inside either known can rectangle. The other checks whether the strongest point in the scene clears the usual thresholds and lands on a can. The first has privileged locations. The second has the harder job of placing a point. All rows include missing answers in the accuracy denominator.

| Reader | Row answers | Correct pictures | Both eye targets right | Both changes follow hand | Both changes follow head |
| --- | ---: | ---: | ---: | ---: | ---: |
| Astra, first pass | 36/36 | 18/36 | 0/18 | 0/12 | 0/12 |
| Astra, second pass | 36/36 | 18/36 | 0/18 | 0/12 | 0/12 |
| Local, two boxes | 36/36 | 20/36 | 2/18 | 12/12 | 1/12 |
| Local, point | 21/36 | 12/36 | 0/18 | 9/12 | 0/12 |

- **Astra chose Berry in every one of the 72 presentations.** The first and second passes were identical. The average signed response change was zero for each intervention in both passes. The two separate late film stills above did elicit different answers.
- **The local two-box rule followed the hand in 24/24 reaches.** It scored 12/12 when the hand agreed with the scripted eyes, 0/12 when it conflicted, and 8/12 with the hand at rest. Both successful eye pairs came from the side view. The point rule agreed with the hand on all 21 row answers. Its other 15 calls were unclear.
- For the local model the mean absolute change in upper minus lower heatmap score was 0.029 when eyes switched, 0.056 between head tilts and 1.266 when the hand switched. The scores have no probability calibration.

A correct answer on one picture gives little assurance about which cue led to it. Keep a reach and an apparent look as separate observations. Look for disagreements. In particular, avoid using an imminent reach as an independent confirmation of attention.

## How much does an example help?

**With examples** shows a separate [diagnostic](glance-close-protocol.md) using the eight pairs with a raised hand and either extreme head tilt. Each of the 16 unmarked full views stays the same. Add a fourfold enlargement of the eye region. Then supply two labelled examples from the same person, camera and fixture with their head at the middle angle and their hand at rest. Reference order varies across poses. The examples and the enlarged question use fixed 96 × 64 crops.

| What Astra saw | Both right | Pictures right | Correct with opposed reach | Upper choices |
| --- | ---: | ---: | ---: | ---: |
| Full scene, reused original replies | 0/8 | 8/16 | 4/8 | 16/16 |
| Plus enlargement | 0/8 | 7/16 | 3/8 | 15/16 |
| Plus enlargement and two examples | 8/8 | 16/16 | 8/8 | 8/16 |

All 32 additional first replies named a row. The two labelled pictures and their description changed together. They supply person-specific calibration that is unlikely to be available for a passing shopper. This result is worth testing against [real photographs](referent.md). It provides no estimate of field accuracy.

## Can simple local matching do it too?

Yes, under some conditions. Start with the same examples. Shift the question crop to align it with the average reference, then choose the closer reference in the central rectangle. The originally specified alignment locked onto shelf texture. It returned a zero shift on all 16 original pictures. We tried [two revised windows](glance-alignment.md) after seeing that failure. The table gives complete pairs out of eight. All transformed inputs here were used only by the local comparison.

| Alignment | Original | JPEG 85 | 2 × 2 average | 4 × 4 | 8 × 8 |
| --- | ---: | ---: | ---: | ---: | ---: |
| No translation | 0 | 0 | 0 | 3 | 4 |
| Face and shelf | 0 | 0 | 0 | 3 | 4 |
| Face patch, exploratory | 8 | 8 | 8 | 5 | 0 |
| Brow patch, exploratory | 7 | 7 | 8 | 4 | 0 |

One reason to measure detail directly is the tiny signal. Across the 18 eye pairs, all 1,606 pixels changing by at least 12 in one 8-bit colour channel lay inside the eye windows. Median counts were 34 in the aisle view and 142 from the side. Small differences outside the eyes remain possible from rendering. With an 8 × 8 average, at least one square retained that much change in 44/576 grid placements in the aisle and 547/576 on the side. At 16 × 16 none passed. These placements reuse the same scene. This arithmetic does not measure model preprocessing, camera quality or a minimum required resolution.

## Replay

Run from the source bundle with the [project environment](reproduction.md). The first two commands require no model weights. The full check decodes every lossless picture, verifies the RGB hashes, rebuilds close-up panels, recalculates local comparisons and checks the results from the saved replies. The last command reruns the neural baseline if the local PyTorch weights are installed.

```powershell
python -B tools/scene/glance/glance_proof.py
python -m scripts.glance_check
python -m tools.glance.local
```

Inspect [first answers](glance.json), [repeated answers](glance-repeat.json), [local model outputs](glance-local.json), [close-up answers](glance-close.json), [alignment](glance-alignment.json) and [pixel counts](glance-pixels.json). The 106 isolated presentations comprise the original 36, two late stills, 36 repeats and 32 close-up trials. The archived replies are observations. Arithmetic replay can verify consistency with those observations. New model calls could give different answers.

For an independent test, use a [consented two-camera pilot](visit-pilot.md), measure the eyes and the item separately, and include cases where the person looks at one row and reaches for another.
