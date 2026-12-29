# Estimating shelf attention with Astra

Sightline asks one question at each half-second interval. Which area of the marked shelf does the selected shopper appear to look toward? An answer can be a zone, a clear look away, or insufficient evidence. This estimates orientation. It cannot establish exact fixation, preference or intent.

## Choose a path

| Path | What leaves this computer | What a saved result establishes |
| --- | --- | --- |
| Live Astra | The silent MP4, a marked first frame and the analysis instructions go to OpenAI after confirmation. | The API confirmed the requested model. Sightline checks the video read receipts against each interval. |
| Bundled video study | An isolated Codex reader received a synthetic film, guide and prompt and inspected the movie through Video Understanding. | Each [review record](../demo/video-review.json) preserves the answer, guide and movie digests and a condensed log of timestamps from that reader. The notes show reported coverage. They carry no API receipt or measured token cost. |
| Bundled frame study | The author supplied the generated scene to a blind Codex reader as a guide and ordered frames. | The session reports GPT-6.3 Astra. A stored input manifest and choices let others verify the scoring. No API receipt or independent record of which frames informed a decision exists. |
| Still image | During a live, approved cloud analysis the service receives only a marked photo and task. The supplied photo study used isolated Codex readers and synthetic photographs. | The [photo protocol](stills-protocol.md) keeps one count per photo. The time shown beside an example links to its source clip. |
| Manual import | Generating the prompt and parsing an answer are local. You choose whether and where to send the clip and guide. | The answer matches this clip, geometry, timing and format. The author, model and sampled frames remain unverified. |

**Validation status.** Offline tests exercise HTTP serialization, parsing, evidence checks and cleanup with a real encoded video and a mock transport. They do not demonstrate a successful paid request or any level of Astra accuracy. Keep imported answers separate from API results when reporting performance.

### Reading the included evidence

**Astra · video** and **Astra · frames** have independent readers and share a 4 fps target cadence. One receives a movie and can choose repeat views. The other receives every sampled JPEG in chronological order. Neither sees product names from the layout, a target schedule or a previous answer. Printed packaging is visible. One input comprises correlated frames of a single action. Agreement at many consecutive samples does not supply that many independent trials.

A bundled result is stored as an import with an explicit source. The builder binds it to a local recording and layout. User-pasted JSON lacks a trusted source and cannot promote itself to a video, frame or API result. `scripts.audit_release` regenerates the timestamped JPEG packages, checks the guide and movie digests and replays the original answers through the parser. These checks establish that the packaged choices reproduce the displayed estimates. They cannot observe an internal inference process.

### Live run

1. Start with a short synthetic or authorized study. Keep the camera still. Draw the shelf corners and box one head on the opening frame. Check that every zone code is readable.
2. Set `OPENAI_API_KEY` in the server process environment using your secret manager and restart Sightline. Keep keys out of the browser, repository and shell history. The availability indicator checks local configuration only. The project needs access to [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra), the Files API and Responses API.
3. Select Astra and confirm permission to share the footage and incur API charges. One job submits one analysis. On a timeout or cancellation, check API usage before starting another. Cancellation takes effect between stages, so a request already sent can still complete and incur charges.
4. Inspect the timeline, then export JSON. In `run.result.metadata`, check `resolved_model`, `video_reads`, `full_frames`, `nearest_frame_ms`, `remote_deleted` and any warnings. Compare the results with separately collected reference labels and the local model on the same layout. Review examples where they disagree.

### Handoff without a server key

Download the normalized clip and its guide. Copy the prompt for the same study. If permitted, give those three items to a video-capable assistant in a fresh conversation without reference labels or previous results. Paste just its JSON answer into Sightline. The previous consent for a local analysis does not establish permission to share video with a third party.

**Image sequence option.** Under Import JSON, expand “Use a model that reads images”. The ZIP contains a guide, a separate frame prompt, full JPEGs at 4 fps and a manifest mapping each request to its actual display timestamp and file digest. The decoder chooses the nearest presentation time and includes the final partial window’s midpoint. Keep the archive private. It exposes faces and signs just as the video does. The archive never includes ratings, study titles or product names entered in the editor.

For a 1.5 second example, an answer could look like this. The generated prompt supplies the actual check code and required timestamps.

```json
{
  "check": "9acb1184294f17c3",
  "samples": {
    "250": "A2.head",
    "750": "unknown.blocked",
    "1250": "off"
  }
}
```

| Choice | Meaning |
| --- | --- |
| A zone ID plus `.head` | Head direction alone appears to distinguish that zone. |
| A zone ID plus `.eyes` | Visible eye and head direction appear consistent with that zone. |
| `off` | A visible turn away from the marked shelf. |
| `unknown.lost` | The selected shopper is absent or cannot be followed. |
| `unknown.blocked` | Occlusion or blur hides the relevant detail. |
| `unknown.moving` | The shopper is turning between targets. |
| `unknown.unclear` | Missing frame, ambiguous target or insufficient evidence. |

The check code is a short digest of normalized video bytes, geometry, sampling and protocol version. It prevents accidental mix-ups. Anyone with the prompt can copy the code. Imports cannot assert provenance, attach arbitrary messages or set a score. Repeated, missing and unexpected keys are rejected. Correct an invalid answer in the original conversation without revealing labels, or start again with the matching clip and prompt.

## Evidence and limitations

For both media types, the [shared response check](../sightline/astra/evidence.py) requires a completed response, the requested model name or a version with a valid calendar date, and exactly one completed assistant answer. Commentary does not supply an answer. The video route alone accepts video-read records. These checks have been exercised with simulated provider responses.

The [native video tool](https://developers.openai.com/api/docs/guides/tools-video-understanding) lets the model choose which portions of the video to read. Sightline supplies an unchanged silent video and a separate perspective guide. The model can inspect motion without a permanent grid covering the shopper. A single hosted request avoids replaying media between client-side requests. It requires permission to upload the clip.

The prompt asks for 4 fps over the whole clip, starting at zero. At that cadence a frame lands at every regular midpoint. The model may sample differently. The protocol uses a [strict JSON schema](https://developers.openai.com/api/docs/guides/structured-outputs) with one required key per midpoint. Application checks then require the following evidence.

* Match each completed hosted `video_read_call` to its completed output using a unique `call_id`. A requested frame rate alone cannot prove that frames arrived.
* Use returned frame timestamps inside the requested time range. Ignore crops, diagnostics and audio-only results for full-scene coverage. The marked first frame never counts as a video read.
* Require a full frame in the same half-open interval within 125 ms of its midpoint. Missing evidence converts even an apparent look away to `unknown`. The final interval uses its actual duration.
* Store the nearest eligible timestamp for each interval or `null` when missing. `verified_frames` says whether every window passed this timing test. It says nothing about prediction accuracy. Repeated reads can increase the frame count without improving coverage.

Each answered sample contributes its window length to estimated time. A brief glance between midpoints can be missed. A stationary head can hide eye movements. Compare accuracy with the fraction of answered intervals, false shelf attribution and total unknown time. Keep product-level conclusions out of a zone-level evaluation.

## Privacy, cleanup and billing

The server sends a generic filename, the normalized video, the guide and fixed task instructions. It excludes audio, original filename, study title, custom zone names and reference labels from the request. **People and text in the image remain visible.** The provider receives them. The parser uses a fixed vocabulary and saves no raw provider answer, returned frame bytes or free-form explanation.

The upload requests the [shortest documented file expiry](https://developers.openai.com/api/reference/resources/files/methods/create) of one hour. After receiving a valid file ID, Sightline attempts [deletion](https://developers.openai.com/api/reference/resources/files/methods/delete) even after errors or cancellation. If deletion cannot be confirmed, check the API project's files for the recent `clip.mp4` upload. A process crash or lost upload receipt can leave the file until expiry. The request sets `store=false` and disables implicit prompt caching. [Provider data controls](https://developers.openai.com/api/docs/guides/your-data) still apply.

The request limits generation to 6,144 output tokens and eight built-in tool calls. Input volume varies with the number and resolution of frames. These limits cannot guarantee a dollar ceiling. [OpenAI's pricing guide](https://developers.openai.com/api/docs/pricing) bills video reads through input tokens, including repeated reads.

At the [Standard rates checked on 25 December 2026](https://developers.openai.com/api/docs/models/gpt-6.3-astra), 2,000 uncached input tokens and 200 output tokens would cost about $0.024. This example illustrates the arithmetic. Actual video usage can be much higher. The estimate uses the response's input and output counts, adjusts for any reported caching and applies long-context rates above 272,000 input tokens. Missing usage data or an unsupported service tier leaves cost unavailable. Use the provider's billing records for actual charges.

## Repeat the offline checks

From the project root with the development dependencies installed, run `python -m pytest -q tests/test_astra.py tests/test_photos.py tests/test_system.py`. The tests strip any developer key and inject a mock HTTP transport. They cover the largest grid, mismatched answers, frame gaps, cleanup on cancellation, invalid provider responses and cost calculations. No live call is part of this command.
