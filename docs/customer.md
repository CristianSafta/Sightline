# What happens after a look?

Two visits start with a look at Berry and Apple respectively. One person reaches for Berry, the other for Apple. Both products end up back in place. If all you keep are the totals, you cannot tell which hand movement followed which look.

**Sightline keeps that link within the clip.** In one pair the two reaches go to the rows the shopper faced at the start. In the other, both go to the opposite rows. Each row gets one estimated look, one reach and one return in each pair. The distinction survives in a two-by-two table, with no need to connect people across visits.

![Compare visits in Sightline](images/shopper.png)

## Try it

1. Open **Shopper → Compare visits**. Play the Berry visit. Press **Lift**, then **Return**. The guide comes from the animation. Hide it to judge the unmarked image.
2. Switch between **Pair 1** and **Pair 2**. The initial photo stays the same and the lower half of the link diagram changes. Choose Apple to inspect the counterpart. The app uses recorded answers.
3. Open **Astra readings**. Select the same reach with a seated grip, then a stop short. The hand gets close in both. A label, hand or fingertip partly covering the can cannot establish a lift.
4. In **Astra readings**, set **First look** to **Berry**, **Hand target** to **Apple** and choose **Out and back**. Select **Review this clip yourself**. Switch between **Even spacing** and **Key views**. Look at picture 3. Which selection shows the Apple can clear of the shelf?
5. Leave **Key views** selected. Choose **Review five pictures** and open each one. Choose **Import replies → Load recorded replies → Check both replies**. The app offers recorded answers only for matching pictures and instructions. If your browser encodes the images differently, choose **Mark by hand** and check the three observations yourself.
6. The recorded reading is **Upper row → Lower row · Out and back**. Under **Which pictures show it?**, enlarge picture 3 to see the can away from the shelf and picture 5 to see it back in place. Choose **Out 3**, **Back 5**, then **Count this visit**. The table shows one crossed reach and one return.

### Which picture changed the answer?

On **Compare visits**, open the comparison below the two paths. **Change the lift** pairs the visit with another where the hand closed around the same can and left it seated. Four of five inputs, including the grip and the ending, have identical decoded pixels. Only picture 4 differs. **Change the look** pairs two different openings with the exact same four hand pictures. The displayed answers refer to the full inputs given to the separate readers. Zooming just changes the display.

The [test](../ui/oneFrame.test.ts) checks all four combinations of opening and hand target under both changes. The four shared inputs match in their original PNG, decoded pixels and packaged WebP. Only the corresponding answer changes. Reused readings make this a demonstration of how the evidence fits together. It does not add any independent test visits.

## Read the counts

Open **Counts**. Both columns cover the same 14 scripted visits. Six reaches followed the first look, six went to the other row and two visits had no reach. The last column keeps three visits unclear because the final picture was viewed twice. Both methods gave the right answers.

Choose **Visit details**. Leave **All 14** and **Separate readings** selected. Start at **Out and back**. Four visits fit. Add **First look → Upper row**. Two remain. Choose **Reached for → Lower row** to see one matching visit and open its five pictures. On a phone the same choices appear as groups of buttons. Change to **All five together** to see how three extra picture views affect the evidence.

The chart counts complete combinations. It never reconstructs a visit by joining unrelated totals. Reopening **Counts JSON** gives the same filters without pictures or links back to people. The shaded paths are sized by count. Unclear answers stay visible. A visit without a visible reach is different from one where the reach is unclear.

In the twelve scripted visits with a reach, each row received six first looks and six reaches. These totals alone fit 0, 2, 4, 6, 8, 10 or 12 matches. The recorded count is six. The two smaller pairs illustrate the extremes for two visits.

For a report with `n` eligible visits, `a` upper looks and `b` upper reaches, call the upper-to-upper count `x`. Non-negative cell counts put it between `max(0, a + b − n)` and `min(a, b)`. Each step up adds one upper match and one lower match. Pairing reaches uniformly at random gives an average of `(a × b + (n − a) × (n − b)) / n` matches. This is a comparison for the same totals. It does not quantify uncertainty in the readings, estimate chance performance in other stores or establish a causal effect.

### What if the first look is wrong?

Under **Visit details**, choose **Pair 1 → Check first looks → Change one look**. Two matching visits become one match and one crossing at the low end. Switch to **Ignore first looks**. The reach and product table is identical for Pair 1 and Pair 2. You can still tell how often a visible reach ends with the product back in place. These controls never edit the report.

The sensitivity check starts with every known look and reach pair. Keep the reached row fixed. Allow up to the chosen number of first looks to switch rows. Leave out a known look elsewhere or a known absence of a reach. Each remaining unresolved visit can count for either side or stay outside the comparison. The widest lead for matches comes from resolving every gap in their favour and changing as many crossings as allowed. Reverse that reasoning for the other extreme. Switching one look changes the lead by two. When all eligible visits have a resolved pair and their number is odd, a tie is impossible.

This gives possible outcomes under specified changes. It supplies no error probability. The unit of change is a visit, even where several scripted visits share the same answer. An error in a single reused reading can affect multiple visits. The [tests](../ui/lookReview.test.ts) compare the calculation against explicit alternatives on small tables.

## What was measured

One adult character, one camera, two scripted lines of sight and seven endings. For each drink the hand stops roughly five centimetres short, grips the seated can or lifts, pulls and replaces it. In the final control the hand remains down. The initial look, later approach and visible product state are different fields. An off-shelf look, no visible reach, no visible lift and missing evidence each have their own meaning.

The renderer checks the eye rays, the fingers and the can against the shelf. The back of the can must pass the shelf front before the entire object is clear. The videos were encoded in independent segments. We checked all 2,352 decoded frames, including the joins. For both pairs, the unordered pair of images at **every** instant is identical. Only the sequence linking an opening to an ending changes. The [geometry notes](../tools/scene/customer/README.md) include limitations of the rig and the exact frame map.

### Five frames chosen in advance

The [plan](customer-protocol.md) fixed the questions, files and scoring before any model answers. The first photograph was frame 12. The next four were 55, 68, 100 and 162 at 24 fps. No guide lines were burned into them. The render schedule informed these choices.

| First-reply check | Opening and ending read separately | All five read together |
| --- | ---: | ---: |
| Unique sessions | 9 | 14 |
| Full returns with all three fields correct | 4 / 4 | 1 / 4 |
| Exact three-field answers over all combinations | 14 / 14 | 11 / 14 |
| Sessions with an extra image view | 0 | 3 |

GPT-6.3 Astra ran in fresh Codex contexts. The split method used one answer for each of two opening pictures and one for each of seven sets of four subsequent pictures. It identified both distinct returns and gave no false lift on the five distinct controls. A future reach could not influence the opening reader. There were only **nine decisions** behind the 14 combined answers.

All 14 joint first replies matched the script if judged on their text alone. Three sessions opened picture five twice. We kept the first replies in the [record](customer.json) and treated those presentations as unresolved in the table. Across both methods 100 image views were planned and 103 occurred. This is a procedural difference. The test gives no evidence that splitting improves model accuracy.

### Five frames selected by the app

A second [export test](visit-replies.md) used compressed videos and actual browser ZIPs. Even spacing and key views led to the same answers on these 14 combinations. Only key views showed the entire can clear of the shelf in every return. We developed that picker here. The [test on real gestures](visit-windows.md) favoured tight trimming with even spacing for showing a reach and a withdrawal. Those are different objectives.

## Review a new visit

In **Shopper → Try a clip → Choose local clip**, open a short recording you have permission to review. Use a fixed camera, two known openings one above the other, one person and one gesture. Start before the hand moves. The first look visible in a clip may occur well into the visit.

### Let Astra choose and label the pictures

Launch the installed app with **Start Sightline.cmd**, then choose **Connect OpenAI**. See [API credits, private key entry and permissions](astra.md#automatic-shopper-visits). Choose the clip, approve two metered requests to OpenAI and select **Analyze with Astra**. Astra chooses five moments from small previews. It then reads the five larger pictures together, marks the shelf openings and proposes the first look, reach and item movement. Check the picture links before choosing **Count this visit**. Use **Review manually** if the marks or evidence look wrong.

### Review on this device

- Mark the middle of the upper opening with A and the lower one with B. The marks stay fixed across all five pictures.
- Try **Mark a reach**. Scrub to the closest approach. If the hand stays there, select **Hand pauses**, mark the arrival and move **Starts back** to the beginning of the withdrawal. Check the preview before applying. The first and last pictures stay fixed. Only the middle three move. The [timing study](hand-timing.md) used action labels to simulate marks. A person may choose different moments.
- Choose **Review five pictures** and open each one. With **Mark by hand**, judge the first apparent look from picture 1 and the reach and product from pictures 2–5. Leave the look **Unclear** if the eyes or viewing angle cannot distinguish the openings.
- For **Import replies**, check permission before exporting **Look ZIP** and **Hand ZIP**. Give each packet to a separate reader with only its own instructions. Paste both answers and choose **Check both replies**. The codes match replies to packets. Anyone with the prompt can reproduce a code.

### Which pictures support a lift?

The same check applies to manual and imported answers. Select a thumbnail under **Which pictures show it?** to enlarge it. Select a detail to zoom in.

| Visible product state | What to select |
| --- | --- |
| **Held out** | Choose **Out** under a picture showing the item away from its opening. A later return may be outside the clip. |
| **Out and back** | Choose **Out**, then **Back** under a later, different picture showing the item back in the same opening. |
| **No lift visible** | A grip with the item still seated fits here. No picture selection is required. |
| **Unclear** | Use this if the view is blocked or inconclusive. No picture selection is required. |

Sightline checks picture order and rejects a pair with identical PNGs. You judge what moved. If the pictures cannot support an imported lift, request a revised hand reply or skip the clip. Choose the pictures again if you change the reach or item, or check the replies again. **Count this visit** keeps the three answers in the draft and drops the picture selections.

### Add another visit

Each additional local clip starts with the marks from visit 1. Adjust them if needed, then confirm **A and B mark the same two openings as in visit 1**. Moving a mark clears confirmation. **Restore visit 1 marks** brings back the original positions. If the shelf differs, close the clip and start a separate report after saving the current counts.

Keep camera coverage and observation conditions comparable. Sightline separates examples from local clips and uses one reader mode per report. Re-encoding a clip can bypass exact duplicate detection. Each reviewed clip counts once, even if the same person appears in several.

### Recheck a doubtful look before saving

From the draft counts choose **Recheck first look** or **Recheck hand**. Pick the counted example if prompted, or reopen the original local file. Its name can change. The tab checks the file contents, restores the marks and verifies all five pictures at their original times. A mismatch leaves the draft intact.

- **Recheck first look** shows only picture 1. Make a fresh judgment or get a new **Look ZIP** reply for an imported visit. Choose **Compare with counted look**. If the readings differ, **Keep counted look** or **Replace first look**. The reach and item state stay fixed.
- **Recheck hand** shows only pictures 2–5. Open all four and read the reach and item again. For an imported visit, obtain a fresh **Hand ZIP** reply and choose **Check hand reply**. Select supporting pictures for any lift, then **Compare with counted hand**. If the readings differ, **Keep counted hand** or **Replace hand reading**. The first look stays fixed.

Both checks hide the old answers until comparison. New packet codes reject earlier replies but cannot establish who read the pictures. A manual reviewer may remember the clip. Replacing a reading changes one visit and keeps the total fixed. Keep first answers separately for a study. Download a fresh copy after any correction.

### Keep only counts

Download **Counts JSON** or choose **Finish and save counts** in the installed app. The server receives the count table, a random report ID and the source and reader categories. SQLite adds the save time. Exported ZIPs contain full pictures and can identify people. Even a small count can reveal a visit.

The tab keeps file and image checks, times, marks and individual answers only for the draft. The first save attempt freezes the table and clears those details, even if the reply is lost. **Retry save** uses the same report ID. Clearing or leaving the draft also ends recheck access. Neither a counts file nor a library report can reopen an individual visit.

## Counts after a restart

[Open the saved table](visit-counts.json) in **Shopper → Counts → Open counts**. In a clean installation we opened each example, took the five **Key views**, loaded the matching recorded replies and counted the visit. All 70 pictures passed through the review controls. The ten distinct combinations include four returns, eight reaches without a visible lift and two visits without a reach.

The [replay](../scripts/shopper_story.py) checked a single POST of counts and report metadata, one additional row in SQLite and no new media or studies. It closed the server and browser. A new server and browser exported the same 1,480 bytes from **Library** and needed no further write. The imported answers were the recorded ones. This exercise tests persistence and accounting, with no new model readings.

## A second look

Select **Astra readings → Before grip**. Each full pull has a second reading 250 ms before the rig closes its grip. The hand is already around a can, so the row is easy to infer from the hand alone. These two added readings reuse the original endings and leave the original five-picture test and counts unchanged.

We chose the lead time after a [virtual sorting analysis](virtual-shelf.md) found that the last stable look matched the next pickup much more often than the first. A single still is a poor substitute for a stable eye-tracker observation. The [cue test](glance.md) lets you keep the hand in place while changing where the eyes point. The [two-marker comparison](elevation.md) tests downward angle on close photos of 50 people. The customer view keeps the two observations separate.

## Where to draw the line

The paired claim still needs an end-to-end test on retail camera recordings with independent eye and hand references. [Retail Gaze](attention-order.md) tests ordered attention estimates. [MERL Shopping](after.md) tests hand-related activity. [MoGaze](mogaze.md) pairs measured eye direction with object motion on tabletop tasks and the [timing control](gaze-refresh.md) tests an older eye reading. [KIT](kit-lift.md) distinguishes holding and lifting. These results cannot be multiplied into a retail accuracy estimate.

Nothing in these records identifies intent, preference, checkout or a purchase. The strongest claim here is that a per-visit relationship can vanish from separate counts and that the evidence needed to inspect it can fit in a small packet.

[Reproduce the study](../tools/customer/README.md) · [Why this fits Auki](../PROJECT_CONTEXT.md)
