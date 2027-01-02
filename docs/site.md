# Share a read-only web preview

The [static builder](../scripts/site.py) produces `release/Sightline-site.zip`. The archive has an index at its root plus a media directory. It is separate from the all-in-one offline file and the installed application. The commands below create and test a local artifact. They do not publish anything.

## Build and test

From the project root after [developer setup](../README.md#verify-the-build), use the full `pnpm verify` to test an isolated copy. To make just the hostable archive, run the following.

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

Use an HTTPS static host or a local development server on loopback. Serve the **contents of the site ZIP only** from the root of the site or a directory with a trailing slash. Keep the relative paths, support ordinary media types and HTTP byte ranges for seeking. Keep the HTML unmodified. The content security policy checks the embedded app script. Uploaded filenames for the user's pictures never enter the public media paths.

For a local check, run the following in the project folder. The command validates an existing ZIP, extracts it to a temporary directory and serves only that directory.

```sh
uv run --no-sync python -m scripts.site --preview
```

Open [the loopback preview](http://127.0.0.1:8766/) and stop the server with Ctrl+C. Add `--output path/to/Sightline-site.zip` to try a different trusted local build. The check detects inconsistent media. Only run a ZIP from a trusted source. Opening the extracted index by double-clicking will show a hint to use the standalone file instead.

A host can log access to the page and example media. Hosted code can also change. Use the reviewed offline file or the local application for sensitive work. A downloaded marked guide may still contain identifiable people. Anyone given that guide can see the image. The web preview supports manual import and local **Try a clip** review with no paid inference, server-side writes or persistent photo library. Reader packets contain full pictures. An exported counts file can reveal an individual outcome when very few visits are included. Keep the source folder, local database and live API off the public host.
