# Installed batch rehearsal

This document records the plan before requesting new reader answers. It tests whether an operator can turn eight files into a saved aggregate with the installed application and an approved reader. It is an engineering acceptance test. The same animation has been used to design the app and to compare other prompts.

## Inputs

Use all eight head-turn JPEGs from the [still protocol](stills-protocol.md) in time order. Use the installed app’s browser normalization. Recover shelf corners with the bundled QR setup photo and choose two rows and one column. Name the rows Upper row and Lower row. On each photo, request a local head suggestion with the Intel detector. Require a single usable candidate, overlap strictly above 0.50 intersection over union with the mesh reference and visual review before any model reading. Stop and report a failure if a mark is unsuitable. Keep all marks unchanged.

Choose Import JSON and add each marked picture to the batch. Keep the first verified ZIP from the production application. Check its contents against the corresponding normalized input, guide and prompt. This workflow changes several inputs together, including head location and shelf calibration.

## Review

Give each numbered folder to a fresh, isolated GPT-6.3 Astra reader in Codex. Supply only the folder’s prompt and marked image. Keep the first answer, including abstentions or format errors. No labels, suggested answer, other photo or comparison information may be available to the reader. Do not resend a difficult photo or select the best of repeated answers. Report tool failures separately. Do not use a paid API key.

## Verification

Recreate the same marked guides before returning replies. Require identical prompts and PNGs, including every check. Import replies in reverse order. Reject malformed or mismatched submissions before recording results. Check the resulting counts against an independent parse of the replies. The method must remain an unverified manual import. Record whether a fresh server and browser can export identical saved totals with no new estimates. Check the disposable database and files for retained survey images or detailed observations.

Show all eight decisions alongside the animation targets. Map the three upper cells to A1 and the three lower cells to B1. Keep a clear look away as off and leave ambiguous transitions unscored. Report counting errors and unknowns separately. A successful transfer says nothing about reliability in a store or performance through the paid API. The technical replay depends on the same browser encoder, detector and numeric environment.
