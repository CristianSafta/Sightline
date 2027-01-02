# Share a read-only web preview

Use the static preview to share recorded reports and experiments. Visitors can play and seek through the sample films. For new model runs or a saved report library, use the [installed app](../README.md#run-locally) on a trusted computer.

## Deploy the release

1. [Download Sightline-site.zip](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline-site.zip) and extract it into an empty directory. You should see `index.html` and `media/` side by side.
2. Set that directory as the publish directory on an HTTPS static host. Skip the host's build step. Preserve the filenames and disable HTML rewriting or injected scripts. The page checks its embedded script against a content security policy.
3. Open the published URL with a trailing slash, for example `https://example.org/sightline/`. Check that the example plays and select **Put back** to seek to the return. Switch to **PaGE**, then open **Experiments** and compare films C and D.

Only the extracted public files belong on the host. Keep the project checkout, `.local/`, the local app ZIP and the API private.

| Symptom | What to check |
| --- | --- |
| The page says to use a server | Open the HTTPS URL or [offline HTML](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline.html). Opening the extracted `index.html` with `file://` bypasses the host. |
| The page opens but playback fails | Check that a request for `media/…mp4` serves `video/mp4`. A fallback that returns `index.html` for every missing file can hide a bad path. |
| Seeking restarts the movie | In the browser network panel, look for a byte-range request with a `206 Partial Content` response. Enable range support on the host or proxy. |
| The console reports a blocked script | Serve the generated HTML unchanged. Check whether the host adds analytics or minifies the embedded script. |

## Build and test

To create your own `release/Sightline-site.zip`, complete the [source setup](../README.md#from-source) and run the commands below from the project root. The [static builder](../scripts/site.py) uses Chrome for thumbnails. Set `PLAYWRIGHT_CHANNEL=chrome` if the browser is outside the default Windows location. The check runs locally.

```sh
pnpm build
uv run --no-sync python -m scripts.site
node scripts/check-site.mjs
```

The builder uses a fresh temporary library with the [14 scripted visits](customer.md), their 16 distinct moments, three attention films, twelve primary synthetic photos, eight companion pictures for [Moved products](visits.md), related action demonstrations and packaged research results. It embeds the app, fonts and API responses for the demo. Video, marked guides, source images, scanner, camera solver, cards and credits remain separate files. Chrome generates 240 × 135 WebP thumbnails for the strip. The full-resolution originals are retained for viewing and guide preparation. A SHA-256 digest in each filename binds it to its bytes. Disposable installation timestamps are set to zero in the public snapshot. Repeated builds from identical inputs can reproduce the same archive. The installed app keeps its real timestamps.

The [integration check](../scripts/check-site.mjs) serves the ZIP in memory under `/portfolio/sightline/` on a random loopback port. It verifies the bytes and manifest, blocks other origins and rejects any request beyond reads of listed files. It opens the camera test, scans the four cards, replays the batch, checks the 156-photo comparison and seeks into two different videos. It also checks the two stock layouts against their image digests and downloads the later survey. A generated test picture goes through manual guide creation, import and aggregate download. During that step there must be no network requests and no saved reports, cookies, browser key-value storage or IndexedDB databases.

## Why separate the assets?

The sample report requests the page, its poster and the example movie. A browser can use multiple byte ranges for playback and seeking. The check also compares the exported Astra, Gaze-LLE and PaGE readings with the saved records. It scrolls through five experiment stills before opening the paired animations, which add one new picture. The eight-photo walkthrough then requests eight small previews and its first full picture.

For a current size comparison, use the cold byte count printed by `scripts/check-site.mjs` and the standalone file size in `html_bytes` in `.local/verification/results.json`. The cold count includes movie ranges served while opening and inspecting the example. It excludes transport headers and compression. The standalone file embeds all the media so it can run without a server.

## Hosting boundaries

For a local check, run the following in the project folder. The command validates an existing ZIP, extracts it to a temporary directory and serves only that directory.

```sh
uv run --no-sync python -m scripts.site --preview
```

Open [the loopback preview](http://127.0.0.1:8766/) and stop the server with Ctrl+C. Add `--port 8877` if 8766 is in use. Add `--output path/to/Sightline-site.zip` to try a different trusted local build. The check detects inconsistent media. Only run a ZIP from a trusted source.

A host can log access to the page and example media. Hosted code can also change. Use the reviewed offline file or the local application for sensitive work. A downloaded marked guide may still contain identifiable people. Anyone given that guide can see the image. The web preview supports manual import and local **Try a clip** review with no paid inference, server-side writes or persistent photo library. Reader packets contain full pictures. An exported counts file can reveal an individual outcome when very few visits are included. Keep the source folder, local database and live API off the public host.
