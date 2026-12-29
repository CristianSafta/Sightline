# Reproduce the shopper walkthrough

This directory prepares two different readings of the [same scripted visits](../../docs/customer.md). Neither command below calls a model. Use the Python and Node environments in the [build guide](../../README.md#verify-the-build). Run commands from the project root.

## Replay the archive

```sh
python -B tools/scene/customer/audit.py verify
python -B tools/scene/customer/test_customer.py
python -B tools/scene/customer/test_audit.py
python -m scripts.customer_check
python -m scripts.visit_timing
python -m scripts.visit_replies
python -m scripts.windows_check
```

The first commands verify the measured geometry. The customer check decodes all 14 films, verifies the digest of each segment across its pairings and checks the original stills. The next checks replay the arithmetic from recorded browser grids, first answers and MERL coverage counts. Public transcripts retain the first replies and audit decisions. Private thread identifiers and the underlying third-party footage stay outside the archive.

## Rebuild the scripted films

Follow the [Blender instructions](../scene/customer/README.md) for the original rig, art cache, image sequence and geometry. With those source frames in `.local/customer-render`, run the following.

```sh
python -m tools.customer.trial
python -m tools.customer.films
python -m tools.customer.score
```

The trial generates 16 distinct unmarked 1280 × 720 pictures, 23 isolated reading packets and the shuffled order under `.local/customer`. The public stills are lossless WebP. Reader PNGs come from the same RGB samples. Reencoding with different library versions can change file digests. Existing files are checked before writing. An alternate run belongs in a fresh source copy. The film builder assembles two openings and seven endings without inter-frame prediction across the cut. The original prompts, timing and answer rules are in the [protocol](../../docs/customer-protocol.md).

## Replay browser timing and ZIP export

The browser checks use current desktop Chrome on Windows when available. Set `PLAYWRIGHT_CHANNEL=chrome` if needed. Use a fresh destination for any different browser or encoder version.

```sh
node tools/customer/timing.mjs --poses
python -m scripts.visit_timing --from-browser .local/customer/pose-picks.json
node tools/customer/packets.mjs .local/customer/packets
```

The first command passes each anonymous film to the UI decoder in an offline browser. It compares even spacing, original motion and key views, then tests padded versions. The [first archived motion run](../../docs/visit-timing.json) used a slightly stretched grid. Its arithmetic remains reproducible on its recorded timestamps. The [current grid](../../docs/visit-poses.json) uses fixed intervals and the final presented frame. The second command compares the complete new report with that frozen run, including the browser version. A mismatch is a new measurement.

The third command calls the actual full-size decoder, prompt builder and archive writer in an offline page with an intercepted test origin. It checks frame times, extracts each exported ZIP under its check code and saves a manifest. Compare the manifest with the `manifest` object in [the public result](../../docs/visit-replies.json). A PNG digest difference can occur even when two decoders agree visually.

To repeat the original audit on identical browser bytes, copy the public result’s `replies` array to `.local/customer/packets/first.json` and run `python -m scripts.visit_replies --collect .local/customer/packets`. The command checks the prompts and PNG hashes, decodes the replies and requires an identical aggregate. It cannot recover private session history. For a new reading use the [export protocol](../../docs/visit-replies-protocol.md), separate first replies and a separate destination. Never relabel an old answer as a new run.

The real-gesture timing check uses the same selection code via [select.mjs](select.mjs) on separate, locally prepared 12 Hz camera samples. See the [MERL study](../../docs/visit-windows.md).
