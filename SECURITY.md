# Security and data handling

Sightline is a single-operator research application. Run the installed server on a trusted computer at `127.0.0.1`. It has no user accounts, access roles or tenant isolation. Another process on the machine can call the local API. Keep the server, source directory and data library off shared networks and public hosts.

## Before using a recording

Use footage you have permission to review. Check permission separately before exporting pictures, sending anything to a model provider or sharing a report. Prefer the bundled examples when evaluating the software. Names on shelves, faces, badges, reflections and timestamps may identify people or places. Removing audio does not remove those details.

| Workflow | Where the material goes | What remains |
| --- | --- | --- |
| Analyze → Choose video | Choosing an MP4, MOV or WebM of 1–45 seconds and up to 80 MiB sends it to the loopback server. The server resamples it at 12 fps and strips audio and metadata. | The silent MP4 and poster stay on this computer. Starting analysis links them to a persistent report in History. |
| Gaze-LLE or PaGE | Local inference uses the silent copy. Model files are installed separately. | The report can include head rectangles, gaze coordinates, camera movement and reasons for blanks. |
| Astra → Native video | After approval Sightline uploads the **entire silent copy** to OpenAI once. The approved plan allows one or two paid Responses requests, each with up to eight video reads. | Sightline asks for an hour of file life and requests deletion after processing. Check the cleanup status. A deletion receipt concerns the uploaded file. Other [provider data controls](https://developers.openai.com/api/docs/guides/your-data) apply. |
| Astra → Selected stills | After approval Sightline sends up to 60 pictures, including repeats, in up to three requests. | Both Astra modes retain accepted observations, gaze estimates, evidence times, warnings and available usage estimates locally. [How requests work](docs/encounter-astra.md) |
| Recorded examples | Opening, replaying or switching a saved report uses the bundled 3D films and readings. | No new inference, upload or History entry. **Run this video** starts with a fresh local preview. |
| Earlier shopper experiment | The browser decodes an MP4 or WebM of 0.6–20 seconds, up to 100 MiB. With separate approval its older Astra flow sends up to 18 small previews and five larger frames. | An installed save sends counts and report metadata to the library. A reader ZIP includes full pictures. [Earlier workflow](docs/astra.md#automatic-shopper-visits) |
| Installed photo analysis | The browser can send a resized image and markings to the local service for a guide, suggestion or estimate. | A saved report holds counts, labels, method and optional survey details. Images and temporary receipts are excluded from the saved report. |
| Video workspace | The local service accepts MP4, MOV or WebM of 1–45 seconds, up to 80 MiB. | A silent normalized movie, first-frame preview, layout, annotations and runs stay in the library. |
| Manual handoff | Prompts, marked guides and packets are prepared locally. The operator chooses where to send them. | Downloads, copies and external conversations have independent retention. |
| Live Astra | After confirmation, the service sends a silent movie and guide or a marked photo, plus task instructions, to OpenAI. | Check the [provider workflow](docs/astra.md), usage and cleanup result. Requests already sent can finish after cancellation. |

Small counts can disclose one visit. Review report titles, zone labels, period information and the number of observations before sharing. Use [shelf totals](docs/shelf-reports.md) when detailed run exports are unnecessary.

## Project keys

Use **Connect OpenAI** only on your own trusted local server. The masked field briefly holds the key. A browser extension, password manager, clipboard tool or compromised device could see it. Decline password saving. For entry outside the browser, use **Start Sightline Astra.cmd** and its hidden prompt. Keep keys out of chats, reports, source, command arguments and logs. [Revoke an exposed key](https://platform.openai.com/api-keys) immediately and review [usage](https://platform.openai.com/usage).

The dashboard uses Web Crypto to encrypt the key for the local server with a one-use RSA-OAEP public key. The server accepts the encrypted request for 30 seconds. This protects the value from appearing in routine network traces. It cannot authenticate an untrusted local server. Connection status contains no credential. The app never saves a session key to its database or browser storage. All local tabs share the connection. Each paid approval is tied to the connection revision. Changing the connection or restarting the server invalidates existing approvals. An upload in flight can finish, and the service still attempts removal with the original credential. Review the cleanup result and usage before retrying. Local processes can submit requests to the running server. Use **OpenAI → Disconnect** or stop the server with **Ctrl+C** after use. A server key provided through `OPENAI_API_KEY` stays in its original environment and is available again on restart. Requests already sent can finish.

## Operating the library

- The default directory is `.local/data`. The Windows launcher reopens `.local/studio` when that library is already present. SQLite and media are unencrypted. Choose an access-controlled directory with `SIGHTLINE_HOME`. Avoid automatic sync and shared folders.
- Reports and linked media have no automatic expiry. Delete a report from **History** or its options menu. The movie and preview stay while any report or study references them. Unlinked uploads older than one hour are eligible for cleanup on startup and roughly every ten minutes. Close external players if cleanup is blocked.
- Reports are sensitive too. A JSON export can include a title, positions, object descriptions and timestamps. A printout may include the visible picture. Neither action publishes the report. Manage copies yourself.
- Keep `OPENAI_API_KEY` out of source files, browser variables, reports and shell history. If you use this variable, supply it to the server through a secret manager. The demo, test suite and local model do not require it.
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
