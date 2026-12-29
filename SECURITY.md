# Security and data handling

Sightline is a single-operator research application. Run the installed server on a trusted computer at `127.0.0.1`. It has no user accounts, access roles or tenant isolation. Another process on the machine can call the local API. Keep the server, source directory and data library off shared networks and public hosts.

## Before using a recording

Use footage you have permission to review. Check permission separately before exporting pictures, sending anything to a model provider or sharing a report. Prefer the bundled examples when evaluating the software. Names on shelves, faces, badges, reflections and timestamps may identify people or places. Removing audio does not remove those details.

| Workflow | Where the material goes | What remains |
| --- | --- | --- |
| Shopper → Try a clip | The browser decodes an MP4 or WebM of 0.6–20 seconds, up to 100 MiB. | The draft lives in the tab. An installed save sends counts and report metadata to the library. A reader ZIP includes full pictures. |
| Installed photo analysis | The browser can send a resized image and markings to the local service for a guide, suggestion or estimate. | A saved report holds counts, labels, method and optional survey details. Images and temporary receipts are excluded from the saved report. |
| Video workspace | The local service accepts MP4, MOV or WebM of 1–45 seconds, up to 80 MiB. | A silent normalized movie, first-frame preview, layout, annotations and runs stay in the library. |
| Manual handoff | Prompts, marked guides and packets are prepared locally. The operator chooses where to send them. | Downloads, copies and external conversations have independent retention. |
| Live Astra | After confirmation, the service sends a silent movie and guide or a marked photo, plus task instructions, to OpenAI. | Check the [provider workflow](docs/astra.md), usage and cleanup result. Requests already sent can finish after cancellation. |

Small counts can disclose one visit. Review report titles, zone labels, period information and the number of observations before sharing. Use [shelf totals](docs/shelf-reports.md) when detailed run exports are unnecessary.

## Operating the library

- The default directory is `.local/data`. Its SQLite database and files are unencrypted. Choose an access-controlled directory with `SIGHTLINE_HOME`. Avoid automatic sync and shared folders.
- Media retained by a study has no automatic expiry. Removing the last linked study releases the imported clip and preview. Delete saved reports separately. An unlinked upload older than one hour is eligible for cleanup on startup and roughly every ten minutes. Close external players if cleanup is blocked.
- Keep `OPENAI_API_KEY` out of source files, browser variables, reports and shell history. Only configure it in the server environment when an approved live run is necessary. The demo, test suite and local model do not require it.
- For a hosted review, serve only the contents of the [static site ZIP](docs/site.md). A host can log requests for examples. For sensitive work use a trusted local build.
- Keep private work under an ignored directory or outside the checkout. Git ignore rules cannot protect arbitrary downloads or an already tracked file. Check the actual staged paths before pushing.

## Backup and restore

1. Finish or cancel active work, save the desired reports, stop Sightline with Ctrl+C and wait for the server to exit. Unsaved browser drafts and temporary photo receipts cannot be restored from SQLite.
2. Copy the entire data directory, including media and any SQLite sidecar files, to protected storage. A database file alone cannot restore the videos. Record the application version with the backup.
3. To test a restore, copy the backup to a **new directory** and start the matching build with `SIGHTLINE_HOME` pointing to the copy. Verify the Library, a saved report and playback of a known clip before relying on it.
4. Apply your retention policy to backups, downloads and shared copies separately. Application deletion does not guarantee secure erasure or remove files elsewhere.

## Reporting a problem

Contact the repository owner privately for suspected exposure of recordings, credentials or unauthorized provider requests. Use GitHub private vulnerability reporting if the repository offers it. Include the commit, operating system, workflow and minimal steps with synthetic data. Omit real media, credentials, raw requests and database files from reports and screenshots.

If a credential may have been shared, revoke or rotate it at the provider and check usage. Stop the affected server while investigating unexpected access. Removing a secret from the latest commit alone leaves prior copies intact.
