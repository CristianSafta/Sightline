# How Sightline reads a visit with Astra

The default input is **Native video**. An alternative **Selected stills** workflow lets you test the cost and the effect of sampling. Both send a request only after you approve the chosen input. Neither sends your Gaze-LLE predictions, filename, title, sound or scripted answers. Both can send images of faces. Only use authorized footage.

## Native video

Each new analysis starts on **Adaptive → Standard**. Choose the gaze frequency before approving the analysis. The app shows the expected number of checks and paid requests. Changing either setting clears approval.

| Gaze setting | 10 seconds | 20 seconds | 45 seconds |
| --- | ---: | ---: | ---: |
| Standard · about 1 per second | 12 | 20 | 45 |
| Detailed · about 2 per second | 20 | 40 | 90 |
| High density · about 4 per second | 40 | 80 | 180 |
| Every frame · 12 per second | 120 | 240 | 540 |

**Adaptive** uses the normalized duration to calculate the count, rounds up and requests at least 12 moments. These span the first to last frame, snapped to the nearest playback frame. The reader starts at 4 fps, or 8 fps for clips up to four seconds. Astra can revisit brief movements and check the ending at 12 fps. **Every frame** asks for an independent gaze estimate on every frame of the silent copy. The [earlier benchmark](encounter-density.md) kept gaze fixed at 12 checks in both modes. Its costs describe that earlier protocol.

**Request budget.** All three adaptive schedules fit one planned response. Every frame uses one through 216 frames (18 seconds) and two above that. The planner estimates 24 output tokens per numbered gaze entry within a 10,240-token limit. It reserves 5,056 tokens for the first response's reasoning and action review and 2,464 for the gaze-only follow-up. It divides the schedule into consecutive groups, up to 216 and 324 checks respectively. These estimates cannot guarantee completion or a particular price.

The first request reviews actions across the entire visit. The second, when needed, uses the same upload and original timestamps for the remaining gaze checks. A failed first request stops the run. If the follow-up fails verification, the first result remains available with a warning, the remaining points stay unclear and total cost is unavailable. No paid request is retried. Local sampling is independent.

Sightline normalizes a clip to a silent H.264 MP4 at 12 fps with a maximum long side of 1,280 pixels. The server checks the saved digest, track count and presentation timestamps on the same copy it will upload. A file with unexpected content fails before transmission.

1. Upload the normalized movie using the [Files API](https://developers.openai.com/api/reference/resources/files/methods/create). Request expiry one hour after creation and use a generic filename.
2. Submit the approved request or pair of requests in order. Each includes the file reference and its task. [Astra's video reader](https://developers.openai.com/api/docs/guides/tools-video-understanding) can inspect time ranges at different frame rates and resolutions. Each response allows up to eight reads.
3. Receive progress over a [response stream](https://developers.openai.com/api/docs/guides/streaming-responses) for each request. The parser drops large inline media fields and accepts only completed answers. Each response must provide its own supporting frames. A disconnect or cancellation prevents another submission.
4. Request deletion of the upload even if the user stops the job, disconnects or the answer fails. A successful job includes the deletion status in **How this report was made**. The one-hour expiry request is a fallback. A deletion receipt applies to the uploaded file. [Provider data controls](https://developers.openai.com/api/docs/guides/your-data) also apply.
5. Match each completed video call to a unique completed result. Only uncropped video frames can support positions in the full picture. Ignore audio-only, missing, duplicate or failed receipts. Convert timestamps to the frame visible at that time on the local 12 fps clock, allowing for integer millisecond rounding. Count repeated frames once for coverage. The cost estimate includes repeated inputs if the API billed them.

Open **How this report was made** to compare requested times with verified coverage. Adaptive needs a distinct full view within 125 ms of each requested time. Every frame requires the exact playback frame. A missing view stays unclear. An estimate can also be unclear when a frame was read but the visual evidence was insufficient. Verified actions can still appear without a map.

An event timestamp must be within one display tick (83 ms) of a full view. The report jumps to that verified picture. A final hold requires both a read of the final frame and a citation from that frame. An empty answer with gaps longer than a second stays unassessed. The frame records establish which images were available. Reviewers still need to judge the interpretation.

## Selected stills

After approval Sightline sends up to **three metered requests and 60 JPEGs** to OpenAI. Some moments can appear in more than one request. The movie stays on the local server.

| Question | Pictures sent | Longest edge | Output token limit |
| --- | ---: | ---: | ---: |
| Where does the shopper appear to look? | 12 shared moments | 1,024 px | 3,072 |
| Which pictures could verify a change? | Up to 36 previews | 384 px | 2,048 |
| What do those pictures actually show? | 12 selected moments | 1,280 px | 6,144 |

The client never enlarges a frame. A one-second normalized clip has exactly 12 frames, so it skips the preview request. Each request uses structured output, `store: false` and a fresh check of the approved local connection. There are no automatic retries. Stopping a job can prevent a later request. A request already sent can still incur a charge. The usage estimate combines provider receipts and is left unavailable if any receipt lacks a usable estimate.

## How to read the heatmap

In **Native video**, Astra sees the sequence and can revisit it. The prompt asks for an independent judgment at each scheduled time. In **Selected stills**, Astra gets 12 gaze pictures in a fixed scrambled order without timestamps, hand labels or local estimates. This reduces the cue from a chronological pickup sequence. The pictures are still visible in one batch, so the arrangement cannot guarantee independent judgments. The [paired comparison](encounter-results.md) uses only exact shared frame times to score moving gaze targets.

New analyses allow **inferred attention** by default in both modes. Astra checks visible eye direction and head pose first. If eye detail is insufficient, head pose, torso orientation and scene layout must together support one visible region. A head turn alone, conflicting evidence or several plausible regions leave the sample unclear. Clear eye and head direction out of the picture counts as outside. A reach or later action cannot supply a missing gaze target.

The heatmap includes both sources. Inferred estimates appear in amber in **Moment** view and on numbered sample buttons. Clear **Include inferred points on heatmap** to see eye-supported points alone. The filter keeps the saved observations, overall counts, shelf projections and exports intact. It makes no API request. The [head pose experiment](attention-cues.md) compared two prompts, so filtering one run cannot reproduce the other.

Each mapped Astra point carries a basis of `eyes` or `inferred` starting with native video v3 and selected stills v2. Native video v4 adds the duration-based schedules and split requests described above. Earlier reports retain their original rules. Use **Report options → Analyze again** to run an older clip with the current instructions. Differences in coverage do not establish differences in accuracy.

The map summarizes approximate image positions. It cannot measure exact fixation, dwell time or what someone was thinking. A moving camera can put different products at the same image coordinates.

## How to inspect a product claim

1. **Choose moments.** Every normalized frame is decoded locally. For clips with more than 36 frames, 24 evenly spaced anchors preserve coverage. One more view per twelfth of the clip favors changes between consecutive grayscale pictures and separation from the anchors. For shorter clips, the preview set covers every frame. Camera motion and bystanders can also create changes.
2. **Select evidence.** The preview reader picks ten distinct interior pictures in increasing order. Sightline retains the opening and ending automatically. This reader supplies only picture numbers.
3. **Read the selected pictures afresh.** A separate request sees the 12 larger views in chronological order. It can report product handling, inspection or comparison, access difficulties, changes on the shelf and relevant context such as pointing. Each claim must cite the numbered evidence behind it.
4. **Check the references locally.** Sightline converts only valid picture numbers to video times. A visible change needs an earlier state. A failed attempt needs a view before extension, the extended hand and the withdrawal. Overlapping cycles cannot count as two attempts. A final hold must be visible in the last picture. Conflicting endings for the same named item at the same time are withheld.

The checks enforce references and consistency. They cannot prove the model saw the right product or action. Re-open a claim's evidence to check its interpretation. For example, a second blue bag still visible on the shelf could have been behind the first. A gap cannot establish total stock and a basket placement cannot establish a sale. Brief events between pictures can be missed.

**No observed events** means the reader assessed the frames and returned an empty list. **Unavailable** means the action pass was skipped, failed or lacked usable evidence. A valid gaze result survives an incomplete action pass. A malformed gaze answer can leave a usable action report without a map. A warning flags incomplete or withheld evidence.

## Offline verification

The focused tests replace the HTTP transport, generate H.264 clips and verify actual JPEG content, ordering, timestamps, request limits, cancellation, key handling and rejection of invalid claims.

```powershell
.venv/Scripts/python.exe -m pytest tests/test_encounter_cloud.py tests/test_encounter_native.py -q
```

A local preparation check also normalized the following recordings. It assembled all three requests **without sending them**, using evenly spaced stand-in selections for the last pass. It checked that both endpoints survived, all 12 gaze timestamps matched the common clock and every detail frame belonged to the survey. The numbers describe input coverage only.

| Recording | Normalized length | Previews | Longest preview gap |
| --- | ---: | ---: | ---: |
| Rendered upper look and lower reach | 7.000 s | 36 | 334 ms |
| Snack aisle | 2.833 s | 34 | 84 ms |
| Library | 8.083 s | 36 | 334 ms |
| Retail Gaze pointing excerpt | 1.500 s | 18 | 84 ms |
| Side view of folded clothing | 4.500 s | 36 | 250 ms |

The real excerpts are private test inputs. The example and excerpts do not establish accuracy for a new store.

For a separate blind evaluation, use `gaze_packet(path, times_ms)`, `survey_packet(path, times_ms)` and `detail_packet(path, survey, answer)` from `sightline.encounters.cloud`. Supply normalized media and `sample_times(movie.duration_ms)`. Each packet exposes `prompt()` and ordered JPEG bytes in `pictures`. Use the pictures in their supplied order and hide source names, expected answers and raw time metadata from the gaze reader. Feed the survey JSON string into the detail packet, or pass an empty string for exactly 12 frames. The same `parse_gaze` and `parse_detail` checks apply offline. Keep any outside reader's results labeled separately from a live API run.
