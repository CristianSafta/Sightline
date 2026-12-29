# Sightline

**After someone looks at a shelf, which product do they reach for?**

Two pairs of visits. The same attention heatmap. The same number of reaches for each row. In the first pair both reaches follow the initial look. In the other pair neither does.

Sightline keeps the relationship between the first apparent look, the later reach and the visible product movement. A reviewer can inspect the pictures behind each answer, leave a field unresolved and save a table of counts without tracking people between visits.

![Sightline comparing a look at Berry with a reach for Apple](docs/images/shopper.png)

## Try the demonstration

**For a quick introduction**, open `Sightline-pairs.html` locally. Press **Play both**, then **Apple first**. Pause on **Grip**, **Lift** and **Return**. All four scripted visits share a single seven-second clock. The file works offline and is under 4 MB.

**For the full demonstration**, open `Sightline.html` in Chrome or Edge. In the installed app choose **Shopper**.

1. **Compare visits**. Play the seven-second visit. Switch between **Pair 1** and **Pair 2**. Press **Lift** and **Return**. Open **Which picture changed the answer?** to compare the grip and pull side by side.
2. **Counts**. Choose **Pair 1 → Check first looks → Change one look**. See how a single mistaken reading could erase the difference. **Compare reports → Same visits** shows how unclear lifts change a return rate.
3. **Astra readings**. Compare a pull with a grip that leaves the can in place. Try **Eyes or hand?** before you see Astra’s answer. In **Gaze change**, choose **Turn the head**. Try **24 detail checks → Cover eyes**.
4. **Evidence**. Open **Shelf scale → Show the middle pictures**. A blue bag leaves while another stays in the same slot. Compare **Earlier interval**. In **Real replay**, stop at frame 85. The eyes have moved to the plate while the hand is still at the tray. In **Find motion**, compare how many inspections, reaches and withdrawals survive a cut.
5. **Try a clip**. Pick an example or a permitted local recording. Choose **Find shelf motion** and check the line. Scrub the graph to see whether the strongest movement is the return. **Mark a reach** gives you manual control. Review five pictures. Mark the lift and any return, then recheck a doubtful look or hand movement separately. The installed app saves counts to SQLite.

[Two-minute walkthrough](docs/demo.md) · [Why Auki](PROJECT_CONTEXT.md) · [Customer study](docs/customer.md) · [Photo and video guide](docs/field-guide.md) · [Research](docs/research.md)

## What the evidence supports

| Question | Observation | Boundary |
| --- | --- | --- |
| Can the answers preserve the link? | Astra got both crossed visits and both same-row visits right in the [controlled comparison](docs/customer.md). | Two looks and seven endings were reused across 14 animations. This tests the design. |
| Can Astra overrule a misleading head tilt? | On [150 close photo pairs](docs/elevation.md) it picked the steeper instructed look 143 times, including 26 of 28 head conflicts. With eyes covered, it left all 28 conflicts unclear. | Fifty people and two tabletop markers. The steeper target came later in 149 pairs. |
| Does the comparison work in both directions? | With different head instructions, Astra chose the steeper [target](docs/turn-pairs.md) on 268 of 300 changes and withheld 32. It got both changes right on 119 of 150 sets. | The same 50 people. Astra also chose a direction in 117 of 300 unchanged-marker pairs. A different angle alone cannot establish a switch of products. |
| Did Astra respond when the eye target changed? | Both targets were right in 30/36 pairs of [tabletop photos](docs/referent.md). At the [rendered shelf](docs/glance.md) it chose the upper can in every one of 36 pictures, twice. | One actor and one rendered character. The cleanest camera task can overstate what a shelf camera sees. |
| Did the eye region matter? | On [18 other pairs](docs/referent-stress.md), Astra solved 16 with a strip over the lower face and zero with an equal strip over the eyes. | The masks change nearby features too. These photographs cannot set a camera resolution requirement. |
| Does measured gaze add information? | In [MoGaze](docs/mogaze.md), gaze pointed to the object that moved in 885 of 1,435 cases. Shuffling within tasks gave 232 expected matches. | Wearable eye tracking, six people and known object motion times. The rule withheld 517 times. |
| Could a product still be visible after a removal? | On [one real shelf](docs/shelf-scale.md) Astra saw a blue bag at both ends. Adding three middle pictures revealed a removal. The scale dropped 111 g near a 110 g product. | A selected example at the AiFi Nano Store. The camera and sensor clocks differ. No purchase or gaze was measured. |
| Does sequence help in a retail camera view? | [Four pictures](docs/after.md) helped Astra distinguish inspecting an item from examining the shelf. It got both examples right in 10 of 20 recordings, up from 6 with a still. | The footage was staged and we supplied the timing. A product in hand does not establish where it came from. |
| How does the movement search work without timing labels? | In [245 short clips](docs/edge-browser.md), the browser offered 323 sets of five pictures. They caught all three phases for 58 of 138 eligible gestures. | One staged shelf. The scorer checks the timing of the inspection, reach and withdrawal. |
| Which pictures deserve a closer look? | For the same [73 reviews](docs/triage.md), Astra kept 50 correctly timed reaches and withdrawals. Ranking by motion alone kept 37. | The filter saw all 131 proposals from the strongest-per-clip rule. Those 50 hits are 98% of its 51 useful sets, but only 18.7% of all 268 eligible gestures. |
| Can sampling lose the action? | For the same [138 reaches and withdrawals](docs/visit-windows.md), five evenly spaced pictures caught both directions 128 times with a close trim and 11 times with a longer one. | [Marking the hand](docs/hand-timing.md) helped in a simulation using labelled times. [Automatic alerts](docs/stream.md) missed their recall target. |
| Can a heatmap look right for the wrong reason? | On [512 staged retail photos](docs/findings.md), Astra assigned 312 looks to the bay against 317 in the reference, yet undercounted one column by 32 and overcounted another by 33. | Inspect the errors by location before relying on totals. |

**The missing experiment** is a retail camera trial with independent references for the initial look, reached row and product state in the same visit. A [pilot kit](docs/visit-pilot.md) generates shuffled instructions, separates the reference and reader forms, and scores a rehearsal with invented answers. A [local packet tool](docs/visit-packets.md) prepares the same stills for independent reviewers and checks them after the reference answers are locked. The app makes no claim about intent or purchase. These studies do not measure Auki’s own system.

## What shipped

The React and TypeScript client handles frame selection, calibration, review and offline replay. The Python service adds SQLite, background inference and a local library. The [field guide](docs/field-guide.md) covers the photo survey, saved batches, Gaze-LLE, Auki QR Lab and PnP Lab, product changes, and an optional provider connection.

Cristian chose the problem and directed the project. Codex and delegated agents researched, implemented and tested it. The published Astra readings came from separate GPT-6.3 Astra sessions in Codex. The optional paid API integration was tested against simulated responses. Replaying the recorded studies requires no account or model download.

## Open it

- **Small interactive file**. `Sightline-pairs.html` shows the two pairs side by side with recorded answers and no external requests. It also ships in the review ZIP. [Rebuild and test the file](docs/demo.md#build-the-small-comparison).
- **Static web preview**. `Sightline-site.zip` contains an `index.html` and a `media` directory for a static HTTPS host. It opens on the shopper comparison and loads videos on demand. It needs no application server, database or credentials. [Build and test a site](docs/site.md).
- **Review build**. Open `Sightline.html` in a current desktop Chrome or Edge browser. All 14 scripted visits, the photo heatmap and the study comparisons work offline. **Try a clip** accepts a local video in the browser. The installed app adds persistent reports, the video study workspace for new recordings and optional direct model execution. If a mail or storage preview blocks scripts, open a local copy in the browser.
- **Windows application**. Extract the local application archive first. With [uv](https://docs.astral.sh/uv/) installed, double-click `Start Sightline.cmd`. The first launch installs the Python environment. Later launches with uv check the locked base packages and keep installed extras. The package includes the compiled UI. The server binds to [127.0.0.1:8765](http://127.0.0.1:8765). Stop it with Ctrl+C in the server window. Optional model installation is separate.
- **Source checkout**. Use Python 3.12, uv, Node 24 and pnpm 11.25. The lockfiles fix the tested dependency versions. A clean checkout needs an initial dependency download.

```sh
uv sync --frozen
pnpm install --frozen-lockfile
pnpm build
uv run --no-sync python -m sightline --open
```

This is enough to inspect the studies, import footage, label clips, compare imported answers and save shelf reports. No key or model downloads are required for those actions.

## Data boundaries

Use short, authorized recordings, one fixed camera and one marked person. **Shopper → Try a clip** decodes MP4 or WebM video (0.6–20 seconds, up to 100 MiB) in the browser. Exported ZIPs contain full images. A one-visit report can still reveal that visit’s outcome. Only counts and report metadata go to the local library when saved.

**Workspace** accepts MP4, MOV or WebM sources from 1 to 45 seconds, up to 80 MiB. It keeps a silent recording and first-frame preview. **Faces and text can still be visible.** Clips, annotations and detailed runs stay in `.local/data` until removed. The files and SQLite database are unencrypted. Use an access-controlled local account. Keep private folders and exported material out of shared drives.

Use **Export → Shelf report** to keep totals separately from the footage. The report includes zone names and method information. Removing a study separately releases its video once no other study uses it. [Shelf report behaviour](docs/shelf-reports.md) explains matching and duplicates. Saved reports have a separate delete action. Deleting inside Sightline cannot remove downloaded files, backups or copies shared elsewhere.

The local server is designed for one trusted operator. Do not expose it to the public internet or use it as a multi-tenant service. To isolate a trial, set `SIGHTLINE_HOME` to a separate local directory and `SIGHTLINE_PORT` to a free port. The Python command also accepts `--port`. The launcher refuses a port in use to avoid opening the wrong library. Only one server may own a data directory. Use `SIGHTLINE_MODEL_DIR` to relocate weights.

## Verify the build

With Python 3.12, uv, Node 24 and pnpm 11, run the following in an extracted source folder. The first two steps install the locked development tools. The inexact sync keeps any local estimator dependencies. The Windows launcher alone installs runtime packages only.

```sh
uv sync --frozen --inexact
pnpm install --frozen-lockfile
pnpm verify
```

[The verification command](scripts/verify.py) checks style, builds the production UI, runs Python and web tests, recalculates the evidence, and exercises the installed and offline apps in Chrome. It uses a temporary library, bundled examples and no provider key. It leaves the reviewer files alone. Open `.local/verification/results.json` for per-step results or `.local/verification/Sightline.html` for the tested preview. Use `pnpm verify --no-browser` for just the builds, unit tests and evidence.

The browser suite uses H.264 and WebGL. It selects installed desktop Chrome on Windows when available. Elsewhere install a Chrome channel with Playwright and set `PLAYWRIGHT_CHANNEL=chrome`. For focused changes, `pnpm e2e` rebuilds before running the installed tests and `pnpm test` runs web unit tests only.

Run `python -B -S -m scripts.photo_recount` to check all 396 tabletop readings and the selected pair comparisons using only the Python standard library. Run `python -B -S -m scripts.elevation_check` for the [50-person gaze test](docs/elevation.md), `python -B -S -m scripts.hand_check` for the [hand marks](docs/hand-timing.md) or `python -B -S -m scripts.delayed_check` for the [delayed shelf check](docs/delayed-check.md).

To verify the retail photo scores without a GPU, provider key, source photos or web dependencies, run `python scripts/recheck.py` in an environment with NumPy. The [grouped counts](docs/paired-counts.json) and [camera tables](docs/camera-results.json) reproduce the paired intervals, lower-row totals and session errors.

The [reproduction guide](docs/reproduction.md) covers the optional datasets, raw inference, scoring, synthetic scene and packaging. The distribution excludes source photos from retail studies, downloaded weights, private studies, recordings and credentials.

## Map of the project

| Location | Responsibility |
| --- | --- |
| [ui](ui) | React and TypeScript workspace, perspective calibration, keyboard review, benchmarks and print export |
| [sightline](sightline) | FastAPI, PyAV, SQLite, frame sampling, metrics, worker lifecycle and aggregate storage |
| [sightline/astra](sightline/astra) | OpenAI Responses API contract, video evidence checks, cleanup and offline import |
| [sightline/gaze](sightline/gaze) | Tracked head region, DINOv2 features, Gaze-LLE and optional OpenVINO execution |
| [spatial](spatial) | Rust adapters, locked Auki dependencies, browser modules and third-party notices |
| [scripts](scripts) | Reproduction, blinded input generation, benchmark analysis and offline packaging |
| [demo](demo) and [tools/scene](tools/scene) | Original paired shelf animations, rendering source, scripted references and saved observations |
| [tests](tests) and [e2e](e2e) | Numerical checks, media and persistence failures, provider contract and browser behaviour |

This independent prototype uses two public Auki libraries. It has no access to Auki’s private systems or data. See [project context](PROJECT_CONTEXT.md), [scene credits](docs/scene.md) and [model licences](docs/gaze.md).
