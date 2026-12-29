# Prepare blind visit packets locally

This optional step connects [the visit pilot](visit-pilot.md) to its reference and prediction readers. It takes one prepared aisle video per recorded visit. It creates a separate ZIP for each reader and visit, checks that the reference and prediction images match, and leaves the forms untouched. The operator still controls who sees each file.

Use the project's existing Python 3.12 environment with PyAV and Pillow. Run the commands from the project root. The example uses PowerShell, a new practice split and a private local folder. The commands use no network or model service.

## 1. Prepare the source clips

Start with a pilot created by `python -m tools.visit_pilot plan`. Complete `private/practice-status.csv` for every capture before running preflight. Use Y for recorded visits, M for unavailable visits and W for a wholly withdrawn volunteer. Only Y rows have clips.

Put exactly one file named **`<capture>.mp4`** per Y row in **`private/practice-clips/`**. Copy the capture codes from `private/routes.csv`. Exclude reference cameras, marker frames, eye recordings, instructions and unrelated files. The tool checks for missing, foreign and extra names. Links, Windows reparse points and hard-linked files are rejected. Use an ordinary private local disk with space for the generated images.

Use consenting adults only. Review the clips first for bystanders, visible names, embedded clocks, reflections, slates and other clues. Remove them before this step. The tool discards audio and source metadata. **People and text visible in the pixels remain visible.** A masked eye region does not anonymize a face.

| Input | Required preparation |
| --- | --- |
| Aisle view | One progressive H.264, HEVC or MPEG-4 video track in an MP4 up to 80 MiB. Export upright square pixels, no rotation or display transform. Keep the same dimensions within a split, up to 4,096 pixels per side and 4,096 × 2,304 pixels in area. |
| Clock | Put the start cue at presentation time zero. Supply a continuous six-second recording at a constant 12 to 60 fps. The tool checks decoded intervals against the median within 1 ms. The final frame must cover the six-second end within 10 ms. |
| Sample choice | Pick the nearest presentation time within 42 ms of the specified instant. Exact ties go to the earlier frame. At 25 fps, for example, the 500 ms target uses the frame at 480 ms. A short video fails even if its last picture is close to the last target. |

Never pad a gap or retime a missed action to fit. A valid file clock cannot establish that the camera and eye tracker were synchronized.

## 2. Prepare references before sealing

```powershell
$python = ".\.venv\Scripts\python.exe"
$trial = ".local/row-trial"
& $python -m tools.visit_pilot.packets preflight $trial --split practice
& $python -m tools.visit_pilot.packets verify $trial --split practice --preflight
```

Inside `private/practice-preflight/` the coordinator gets three separate items to use.

- **`roles/view/<view_id>.zip`** contains the four hand images. Give the visibility reviewer the corresponding packets and `practice/view.csv` only.
- **`eye-times.csv`** lists actual sample times in microseconds from the cue, keyed by the eye form's codes. Give it to the measured-eye reviewer with the eye form and independently coded tracker records. Include clock uncertainty when checking each sample.
- **`mask-template.csv`** stays with the coordinator. It lists recorded captures for the optional head comparison.

The side reviewer still needs the full synchronized side view. Follow the [reference rules](visit-pilot.md#lock-the-references), including U for unknown fields. No prediction packets exist at this stage. For a split that was already sealed independently, go directly to step 3. The tool cannot retrospectively verify which pictures those reference reviewers saw.

## 3. Seal and prepare predictions

After the three reference forms are complete, seal the split once. Skip this command if the split is already sealed.

```powershell
& $python -m tools.visit_pilot seal $trial --split practice
```

For the **head-direction baseline**, copy the mask template to `private/practice-masks.csv`. Leave the original unchanged. Without a template, make a CSV with the header below and one row for each Y capture.

```csv
capture,left,top,right,bottom,verified
v0123456789abcdef,402,190,512,224,Y
```

The example values are fictitious. Inspect the actual selected opening frame for every capture. Its zero-based frame index and exact sample time are in the private preflight manifest. Use native pixels measured from the top left. Left and top are inclusive, right and bottom exclusive. Cover both eyes with one opaque rectangle of at least 8 × 4 pixels and verify the coordinates before entering Y. Every mask must change pixels and leave a visible picture. The program cannot tell if the rectangle covers the eyes.

```powershell
& $python -m tools.visit_pilot.packets prepare $trial --split practice --head
& $python -m tools.visit_pilot.packets verify $trial --split practice
```

To skip the head packets, omit both `--head` and the masks CSV. If there is no separate head reader, enter U in the head form and exclude that baseline from performance claims. There is no fallback to an unmasked head image.

The prediction ZIPs are under **`private/practice-packets/roles/`**. Each archive contains one opaque role code and numbered RGB PNGs. ZIP dates are constant. Match every ZIP name to the intended reader's form before distributing it. Inspect the actual files and eye masks. Give only the relevant ZIPs, matching form and fixed question from [the prediction guide](visit-pilot.md#collect-independent-predictions) to an authorized reader. Keep readers and sessions independent.

| Role | Images, in order |
| --- | --- |
| `opening` | 0.5 s |
| `hand` | 2.25, 2.75, 3.75 and 5.5 s |
| `later` | 2.25 s alone, when the plan includes `--late` |
| `head` | The opening with the verified eye rectangle blacked out, when requested |

Return answers under their unchanged form codes. Score using the [pilot commands](visit-pilot.md#collect-independent-predictions). Once the procedure is frozen, repeat with the reserved volunteers, replacing `practice` with `held-out` in commands and paths.

## Checks and limits

- **Verification is read-only.** It recreates the packets from the source clips in memory and checks the forms' code sets, sealed references, manifests, receipts, ZIPs and any mask file. Preparing and verifying predictions also replays any existing preflight, including eye times. Use the same decoder and image library versions. Neither command assesses the accuracy of answers.
- The decoder compares source hashes and the five selected RGB images together. It rejects repeated evidence within a split and against an existing packet or preflight manifest for the other split. A changed wrapper alone cannot bypass the pixel check. Cropping, re-encoding and reuse outside this pilot can evade it. Swapped recordings under valid codes require a coordinator check.
- Keep both `manifest.json` files, adjacent `.sha256` receipts, the template, routes and source folders private. They allow the visits to be linked. The checks detect accidental changes. A person who can rewrite the whole folder can replace the evidence. Use one coordinator at a time and keep the folder closed to concurrent edits. Never share a whole folder or rely on local file creation dates being hidden.
- Existing batches are never overwritten. A mismatch stops release. Preserve the original for investigation, subject to consent. If consent is withdrawn, stop using the affected release and remove controlled copies, extracted images, backups and downstream reports according to the agreed procedure. The tool cannot recall files. Start a fresh evaluation if the locked cohort must change.
