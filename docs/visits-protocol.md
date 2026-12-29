# Can we separate a product move from a change at its new position?

## Question and scope

In the two [synthetic films](scene.md) one shopper repeats a scripted movement. The second render moves every product one slot to the left within its row, wrapping at the end. How much of a change in a named product's photo count comes from assigning it a different shelf position? How much comes from the two surveys giving different counts to that position?

This is a workflow test on a familiar animation. The script is fixed. The frames share one trajectory, and neither visit represents an independent shopper or a change in demand. The example uses invented store-local times for database retrieval. It cannot measure a causal placement effect.

## Freeze before collecting answers

1. Use the corrected 20-second original and rotated render. Select all eight [still protocol](stills-protocol.md) times in each, beginning at 250 ms and stepping by 2,500 ms. Encode the decoded 1280 × 720 frame as JPEG at quality 94. Verify the eight original JPEGs match those already published. Keep turns, obstructions and looks away.
2. Prepare the six zones with the actual product names from each render. Use the same Auki QR Lab setup and fixed viewpoint as the [two-row batch](batch-protocol.md). The test shelf is called **Demo drinks**. Use layout names **Original** and **Rotated**. Give the visits the fictional one-minute windows starting at 09:00 on 1 and 2 June 2026.
3. Use the installed app's file normalization and local Intel head detector separately for each picture. Require one valid suggestion and more than 0.50 intersection over union with the projected head from this animation. Inspect the suggestions before giving out a guide. Stop and document any failures. Do not silently replace a difficult frame. Record differences in marks across the two renders.
4. Generate the 16 production guides and prompts. Use a separate isolated GPT-6.3 Astra reader in Codex for **each** picture. Provide only that picture's marked guide and prompt. Keep the first submitted answer, including any abstention or malformed choice. No retries for a difficult question. No reader receives the comparison plan, product names, labels, timing, movie, another picture, or another answer. The picture itself can contain visible text.
5. Run Gaze-LLE locally on exactly the same normalized photos, corners and head boxes. Keep the existing settings. The two workflows have different inputs to their estimators. Astra sees the grid on the picture. The local model uses the head box and the application maps its predicted point into the grid.

## Rehearse the stored workflow

Use a disposable local library. For each estimator and each layout, check one head at a time using the review grid. For manual import, regenerate the guides and verify every byte before importing the first replies in reverse order. Import remains unverified. Keep the two methods separate. Save all four reports through the installed application, opt into the comparison setup and times, then reopen them after a server and browser restart. Query by shelf, time and estimator. Check the stored totals against the individual choices, and verify that no survey photographs or per-picture observations were added to the library.

## Interpretation

Use all eight photos in each denominator. Count each assigned cell, outside and unknown. Report any excluded photos. Score only the six stable targets per layout against the animation reference. Treat unknown as unanswered, and keep any errors. Count how often each method gives different cell, outside or unknown choices to the same instant across the two layouts. Several inputs can differ, including head placement, compression, surrounding packaging and variation between independent readers.

Follow **Blood orange**, which moves from A2 to A1, and report all six products. For a product moving from X to Y, calculate three shares.

- **Earlier at X** uses the original visit's count at its old position.
- **Earlier at Y** uses the original visit's count at its destination, holding all assignments fixed.
- **Later at Y** uses the second visit's count at the destination.

The first difference is a change of position in a fixed set of estimates. The second is the change between visits at the new position. They add to the observed change for the product. This is one way to account for a difference. Holding the second visit fixed instead could give a different split. Neither component measures the effect of moving stock. Unknown answers and accepted errors can change the conclusion.
