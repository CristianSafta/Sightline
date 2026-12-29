# Follow a product in the browser

The strongest moment in this example takes place **13.25 seconds** into a 16.54-second video. A hand has reached for the can three times. Has it moved? The five pictures from evenly spaced samples could all have come from a can that stayed in the opening.

## Run it

1. Choose **Actions → Try a clip → Follow a product → Three reaches**. Leave the box around the printed detail. Start **Track this detail**. This runs on your device, including from the single offline HTML file.
2. Visit **Largest shift** and **First gap**. The label measurement moves left 19 analysis pixels and down one at the largest shift. At 14.333 s several matches look similar, so the marker disappears. The original images remain available.
3. Select **Inspect crops** and switch between **Track the label** and **Even spacing**. Enlarge the middle picture of each. Check the can against the fixed shelf edge. A reply of `back3` means picture 3 shows the can displaced before its return in picture 5.
4. On an exact match, a saved GPT-6.3 Astra response appears beside the pictures. The model saw the instructions and the five unmarked crops in order. It had no track or timestamps. The sample, question, crop, target, method, frame numbers and all five PNG digests must match the record. Some browsers encode images differently. The replay disappears on a mismatch. Manual imports stay separate.
5. To use your own clip, select **Clear video → Open local video**. Use a stationary camera and a distinctive label that is legible in the opening frame. Inspect the full track and every crop before deciding whether to export. Keep faces, checkout devices, screens and reflections outside the view. Use only authorized footage and review services. An image can disclose incidental details even without its original filename, soundtrack or metadata.

A downloaded ZIP contains five numbered PNGs and `read.txt`. Nothing sends it automatically. The reply check prevents common mix-ups, including confusing two selections from the same movie. Anyone with the ZIP can construct an answer. The app labels pasted replies as unverified. Counts JSON retains the local observation totals and manual choices. It excludes the pictures, names, timestamps, reply check and source path. Local clip analysis and drafts stay in the tab. Other parts of the installed app can save studies to disk.

## What the reader saw

We tested the exact downloaded sets from all five controlled clips. The [protocol](clip-protocol.md) fixed acceptable evidence before the readers saw any crops. We checked the prompt read, five ordered image views, model name and one final reply for each of ten separate Codex sessions. [Saved inputs and responses](clip-results.json) identify the prompt and five images by content. The [scorer](../scripts/clip_study.py) joins them to the rendered geometry.

| Example | Selected for motion or gaps | Even spacing |
| --- | --- | --- |
| Out and back | Return, picture 3 at 2.25 s | Return, picture 3 at 2.75 s |
| A → B | Different final position | Different final position |
| Three reaches, pull on third | Return, picture 3 at 13.25 s | Unresolved |
| Three grips in place | Unresolved | Unresolved |
| Third interval missing | Unresolved | Unresolved |

All ten answers fit the visible evidence. Three sets showed returns, two a final change and five no decisive movement. **Only one comparison gave the reviewer a different answer.** All six longer packets come from three edits of the same motion. In the missing interval control the motion selection showed a grey image and even spacing skipped the gap. The same unresolved reply hides that difference. Ten correct readings of selected evidence cannot establish accuracy in a store.

The [prior path experiment](path-results.md) used different crops, frame choices and a different question. Keep the results separate. For a real failure see the [turning product](recovery.md) or the [carton that was missing from the list](cartons.md).

## Implementation and limits

[Decoding](../ui/trackVideo.ts) uses local MP4 or WebM, a current browser with VideoFrame support and 12 samples per second. Maximum 20 seconds and 100 MiB. The tracker uses a 320-pixel long side. It checks the fixed template against the frame and leaves ambiguous positions unmarked. We revisit the selected samples at a sharper resolution after checking their timing and matching the analysis pictures. Clean crops use one fixed area per clip. The extent comes from the observed track and can itself give clues. Even spacing here is a comparison at the same crop, after analyzing the clip. A moving camera, similar print, a turning package or a different hand can invalidate a track. The suggested frames are retrospective.

The [browser check](../scripts/check-tracker.mjs) verifies example replies, cancellation, a stale selection, permission revocation, cropping and export. The [longer independent check](../scripts/check-cycle.mjs) compares the browser samples to a sequential decode from the compressed stream. With the pinned example files the three sums were 207, 206 and 208. All 621 matched byte for byte in RGBA, including the sharper review images. The analysis phase in the original run took about 11–13 seconds per long clip on this computer. That excludes the reader.

## Reproduce

The first two commands require only the base development environment and the bundled evidence. The rest require Node, Chrome and the offline file. Use fresh ignored output folders. The renderer can reproduce all three longer videos from the shipped A → B movie. Only the third-pull example ships as a second copy. Encoder and browser versions may affect hashes. The final step checks the original PNG bindings and requires identical output.

```sh
python -m scripts.clip_study
python -m pytest -q tests/test_clip_reader.py
python -m tools.scene.transfer.cycle
node scripts/check-tracker.mjs release/Sightline.html .local/tracker-qa
node scripts/check-cycle.mjs 1280-crf32-gop67 operator release/Sightline.html
python -m scripts.clip_study --stage .local/tracker-qa .local/cycle/1280-crf32-gop67/operator
```

A fresh set of model responses is a different trial. Replaying the published JSON rechecks the scoring and source bindings. It cannot authenticate a hosted provider or guarantee repeated answers.
