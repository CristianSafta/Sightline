# Can Astra distinguish the two book rows?

In one [public library clip from Mixkit](https://mixkit.co/free-stock-video/a-young-woman-scans-the-library-shelf-and-then-picks-50718/), the opening looks consistent with the upper row. The reader then takes a book from the lower row. These are visual judgments. There is no eye tracker or independent fixation label.

**Final Chrome test.** With the close-up off, the five-picture reading was unclear for gaze, lower for reach and held out for the book. The separate check of the automatically marked first frame returned upper with eye and head evidence. The two hand labels stayed unchanged. Sightline estimated $0.0781 for the initial run and $0.0926 including the separate check, before credits. The visit was left uncounted.

## Hold the hand evidence fixed

The first full run selected 0.000, 4.046, 5.047, 6.548 and 8.050 seconds from an 8.09-second excerpt. The excerpt starts at source frame 50 (zero-based), with a slight crop to reduce the camera pan. The reader already has a hand near the books. These tests reused the four later frames with the same Shopper question, model and image size (1280 × 858). The later-look control replaces the first image with one from later in the same clip.

| Picture 1 input | Apparent look | Reach | Item |
| --- | --- | --- | --- |
| Original opening, first run | Unclear | Lower | Held out |
| Original opening, replay | Unclear | Lower | Held out |
| Opening with a prototype magnified inset | Upper | Lower | Held out |
| Opening with the browser's automatic inset | Upper | Lower | Held out |
| Fresh Chrome run with automatic inset, same five times | Unclear | Lower | Held out |
| Automatic inset with the eye region covered before cropping | Unclear | Lower | Held out |
| Automatic inset at 2.544 s, facing down | Unclear | Lower | Held out |

The local head detector supplies a box. The browser crops the middle 40% of its height, scales it without generating pixels from another moment, and puts it below the head. No row, gaze direction or answer is drawn on the picture. Pictures 2–5 and the original opening remain available for review. A close-up may make eye detail more prominent. It cannot recover information missing from the source.

## Check each moment separately

For a second comparison, the Photos workflow used a manually placed two-row, one-column shelf grid and a locally detected head box. Each request saw one picture without the later sequence. Astra returned the following responses.

| Frame | Result |
| --- | --- |
| 0.000 s | Upper, eye and head evidence |
| 0.250 s | Upper, eye and head evidence |
| 0.959 s | Away from the marked grid |
| 2.544 s | Lower, eye and head evidence |
| Opening with the eye region covered | Unclear, blocked |
| Opening with the full head covered | Unclear, blocked |

The separate Photos test changes the task, prompt and markings together. Its outcome cannot establish which change helped. The local Gaze-LLE comparison also placed the opening in the upper row and 2.544 s in the lower row. Neither output is ground truth. The measurements share one clip and cannot establish a general accuracy improvement.

## Derive the two rows from the first run

For this check, two estimated centers near (0.105, 0.38) and (0.10, 0.944) replaced the hand-drawn shelf. The head detector supplied an orange box. The check enlarged the shelf area by half a row spacing vertically and 1.25 row spacings to each side, clipping to the image and avoiding the head. The divider is approximate, especially if the camera pans. There was one Astra request for each independent picture below.

| Picture | Photos response | Shopper interpretation |
| --- | --- | --- |
| Opening | Upper with eyes and head | Upper |
| 2.544 s | Lower with eyes and head | Lower |
| Opening with eyes covered | Upper from head alone | Unclear |

The masked example explains the rule. A plausible choice based on head pose alone does not qualify as gaze. The separate check also avoids using the later pickup to settle the opening look. The two shelf positions still come from a reader who saw the whole visit. The code accepts only the Photos service's explicit eye-and-head response for A1 or B1.

## Does the separate check help on other clips?

We tested the two other real shelf visits in the installed Chrome dashboard with eye magnification off. Each clip had one standard two-request pass and one separate opening check. The table includes the earlier library run for comparison. All three visits were left out of the counts.

| Clip and selected opening | Five pictures | Separate check | Reach and handling | Estimated cost before credits |
| --- | --- | --- | --- | ---: |
| Library, 0.00 s | Unclear | Upper | Lower book removed and held | $0.0926 |
| Folded jeans, 0.40 s | Unclear | Unclear | Dark stack on second row touched, no lift visible | $0.0961 |
| Snack aisle, 0.00 s | Unclear | Unclear | Blue Chex Mix bag removed and held | $0.1025 |

The jeans grid covered the top two rows. The shopper appears to face down, but glasses obscure the eyes and several stacks are plausible. In the overhead snack clip the face is blurred. The grid separates the blue and red bag centers, although its horizontal divider cannot follow the diagonal shelf. Both clips matched the existing manual observations on reach and handling. Neither has an independently measured first look. The separate check resolved one of three openings, which describes coverage only. It does not measure accuracy.

## A supermarket clip with a published gaze target

For a fourth test, I selected a short pointing gesture from [Retail Gaze by Senarath and colleagues](https://huggingface.co/datasets/Voxel51/retail_gaze). The participant follows a script. The reference tells us where the participant was asked to look. There was no eye tracker. The reference marks the upper shelf throughout this excerpt. I could see a finger pointing toward the shelf and no product lifted. The footage did not establish contact with a particular pack.

The local file `output/real-visit/Retail-Gaze-aisle.mp4` contains sequence 1, images 10 through 24 inclusive. These are 15 consecutive 640 × 480 photos at the dataset's 10 Hz playback rate, each displayed twice in a 20 fps MP4. The export contains no labels. With eye magnification off, the live Chrome run selected 0.00, 0.40, 0.75, 1.00 and 1.45 seconds.

| Check | Result |
| --- | --- |
| Astra, five pictures | First look unclear, reach row unclear, no lift visible |
| Astra, marked opening only | First look still unclear. The eye is hard to distinguish in profile. |
| Local Gaze-LLE, opening only | Upper row. Peak at (205, 34) versus the scripted point at (208, 29), 5.4 pixels apart before rounding. |

The initial two requests cost an estimated $0.0437. The separate check brought the estimate to $0.0515 before credits. The visit was left out of counts.

For the local comparison, Photos detected multiple possible heads on the decoded opening. I copied the approximate head box and two-row grid from the Chrome preview. The local model also returned the same opening point using the dataset's head box. I then tested each of the 15 distinct images with its supplied head box. The target coordinates were used only for scoring. The median distance from the scripted point was 57 pixels and the final distance was 108 pixels. These are related frames from one gesture. Even with a known head position, a good first prediction did not persist as the shopper moved.

## Repeat in the installed dashboard

Keep Chrome visible while sampling. Open **Shopper → Try a clip** and select the library excerpt. Each full run uses two metered requests and may select different timestamps. If the first look is unclear, choose **Preview first-look check**. Inspect the opening and the proposed rows. **Send picture 1 to Astra** submits one additional metered request. Leave diagnostic runs out of reports. The automated browser tests use simulated replies.
