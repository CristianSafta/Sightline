# Show Sightline in two minutes

Open **Sightline.html** in Chrome or Edge, or select **Analyze → Explore the sample report** in the installed app. Both play the same saved example. No key or new API request is needed. The review ZIP also contains **Sightline-tour.mp4**, its transcript and a one-page brief.

## The main demonstration

| Time | What to show | What to say |
| --- | --- | --- |
| 0–20 s | Play **Two drinks, one visit**. | “Where do you think the shopper looked most often? Which drink is still in hand at the end?” |
| 20–40 s | Select **Put back** and inspect the frames at 5.25 and 7.50 seconds. | “Astra reviewed the full silent video. We can check the red can moving back to its opening. The green one stays in hand. We never see a purchase.” |
| 40–55 s | Open **How this report was made** at the bottom. | “One API response can contain several video reads. These ticks show the full frames that came back. A timestamp can confirm an outcome and still miss the exact movement.” |
| 55–70 s | Switch to **Gaze-LLE**. Select sample 3. | “This runs locally. It estimates attention and has no output for the product actions. The diamond marks the target we scripted in this example.” |
| 70–95 s | In **Experiments**, compare films C and D. Select **End**, then **15.25 s**. | “Both end with the can on the shelf. Only C contains a pickup. Open the report to check the two earlier short reaches.” |
| 95–110 s | Scroll to **Can Astra spot a reach in real footage?** | “At one overhead camera Astra left gaze unclear, but video matched 14 of 20 labeled reaches. Selected pictures matched nine. Five video reports had no match, so I’d check the frames before counting them.” |
| 110–120 s | In the installed app, show **Analyze** and **History**. | “A new video goes to a local server. I can use the local model alone or approve sending a silent copy to Astra. Each model can finish independently. Stored results reopen without another charge.” |

See the [illustrated guide](encounters.md) for the full workflow and the [results](encounter-results.md) for the scripts, inputs and limits of the study. The four scenes share one actor and display. No accuracy claim about an unfamiliar store follows from them.

## Earlier demonstrations

The remaining notes describe earlier research screens. Some controls, including first-look sliders and the manual animation exercise, have since been retired. In **Experiments → More experiments and research tools**, choose **Real-world evidence** for the earlier shopper studies.

For the small offline comparison, open **Sightline-pairs.html**. Press **Look**. Both visits begin with the shopper looking at Berry. Press **Play both** and stop at **Lift**. Choose **Apple first** to see the other visit in each pair. Both products still get one look and one reach per pair. The number of matches changes from two to zero.

“Suppose my heatmap is perfect. Can I tell whether people reached for the thing they looked at?”

| Time | Try | What to point out |
| --- | --- | --- |
| 0–25 s | **Compare visits → Pair 2 → Berry → Play visit**. | “She starts facing Berry, reaches for Apple, pulls it out and puts it back. The green guide comes from the animation. Here are Astra’s recorded answers.” |
| 25–40 s | Switch to **Pair 1**, then back to **Pair 2**. | “Each product gets one look and one reach in both pairs. How many reaches follow the initial look? Two. Now zero. These are the same pictures joined in different orders.” |
| 40–60 s | **Counts → Visit details → Out and back**. Pick **Upper row** on the left, **Lower row** in the middle. Open the remaining visit. | “I can trace that relationship back to the pictures. None of the counts requires a customer ID.” |
| 60–80 s | **Astra readings**. Compare the return with the grip that leaves the can in place. Hide the guide. | “This hand is already around the can. Does that show the can left the shelf? Which frame would convince you? I can leave the answer unclear.” |
| 80–100 s | **Evidence → Frame timing**. Lengthen the edit. | “The same 138 staged gestures. Five evenly spaced pictures caught both reach and withdrawal 128 times at one trim and just 11 at another. The reader can only work with the pictures we give it.” |
| 100–120 s | **Astra readings → Review this clip yourself** on the Berry-to-Apple return. Use **Key views** and compare pictures 3 and 5. | “Here the can is away from its opening. Here it’s back. I can point to both pictures before I count a return. The report keeps only counts.” |

The shopper films are scripted. Two looks and seven endings produced the 14 combinations. The separate Astra readers made nine decisions. The other studies use real people in different settings and measure individual parts of the problem. The [customer report](customer.md) gives denominators, extra picture views and limits.

**To show a real shelf in 20 seconds**, choose **See a real shelf** on the first page or **Evidence → Shelf scale**. “There’s a blue bag before and after. Would you say someone took one?” Press **Show the middle pictures**. Step through 3, 4 and 5. “A second bag stayed behind. The scale dropped 111 g. It’s a different clock, so this is a cross-check on the event.” Try **Earlier interval** for the same view with very little weight change. [What the two clocks mean](shelf-scale.md)

**To show what Astra adds to a motion detector**, open **Evidence → Find motion → Filter with Astra**. Compare **Astra says yes** with **Rank by motion**. “With 73 reviews, which sets should we send to a person? Astra kept 50 correctly timed movements. Ranking by motion kept 37. We still missed most of the 268 gestures at this shelf.” [What counted](triage.md)

**For a skeptical reviewer**, choose **Counts → Visit details → Pair 1 → Check first looks → Change one look**. “If even one of these two looks went the other way, the lead could disappear. We can set first looks aside and still see what the hands and products did.” Select **Ignore first looks**, then **Pair 2** and compare the hand tables.

**For a direct challenge**, open **Which picture changed the answer?** under the two paths. Picture 4 shows a can in front of its opening in one visit and a hand around a seated can in the other. Compare both endings. Choose **Change the look**. Now the only difference is the first picture. The four hand pictures are identical. Follow either answer to check what the reader received.

**For a head movement question**, select **Astra readings → Gaze change → When head tilt disagrees**. Compare the uncovered and covered rows. Choose **Always disagrees** to check the result when changing the measurement time could not reverse the conflict. The [paired photos](elevation.md) show tabletop targets, without independent confirmation of fixation.

**For a camera check**, choose **Astra readings → Face detail**. Click **Original**, then **Quarter detail**. “Same 36 photographs. At full detail, Astra got both targets right in 14 of the 18 pairs. It still answered every time at quarter detail. But now it got just one pair right.” Compare **Eyes covered** with **Lower face covered**. The [test](referent-stress.md) changes the pixels of one actor on a tabletop task. A new view still needs its own check.

**For a question about returns**, open **Evidence → After pickup**. “At one minute, 346 of the old spots were occupied. How often was the same tracked object back? Just 72 times.” Choose **Vary delay**. The comparison keeps the same 701 moves across checks. The [study](delayed-check.md) used people moving tableware on request.

**For a real replay**, open **Evidence → Real replay** and pause at frame 85. The green cursor from the eye tracker is already on the plate. The estimated hand point is still on the other side. The [recording](workcell.md) shows what can go wrong if we wait for the hand before looking at the eyes. It is one person at a table.

**For an automatic suggestion**, choose **Try a clip → Find shelf motion → Check this line** on the example. Move along the trace. Two peaks can come from taking the item out and putting it back. Inspect the pictures before counting another reach. [How often does this work?](edge-browser.md)

**For timing**, select **Try a clip → Mark a reach** after loading the example. In **Hand pauses**, mark arrival at the shelf and when the hand starts back. “I can give the hand three pictures without giving up the opening look. I still need to see what happened to the item.” Use **Undo timing** to return to the original proposals. The [score](hand-timing.md) uses simulated marks.

**For a longer review**, continue with the Berry-to-Apple return and **Key views**. Choose **Review five pictures**, open all five and select **Import replies → Load recorded replies → Check both replies**. Under **Which pictures show it?**, enlarge pictures 3 and 5, then choose **Out 3 → Back 5 → Count this visit**. If the recorded replies are unavailable, use **Mark by hand**. The picture numbers come from the browser’s selection. The original five-picture study above used different times.

**For a correction**, start a fresh report with practice visit 2. Choose **Mark by hand** and count **Upper row → Lower row · Unclear**. Choose **Recheck hand**, open pictures 2–5 and select **Lower row → Out and back → Out 3 → Back 5**. Choose **Compare with counted hand → Replace hand reading**. The return count rises by one. The first look and visit total stay fixed. [Both rechecks](customer.md#recheck-a-doubtful-look-before-saving) end at the first save attempt.

Download **Counts JSON** and reopen it under **Shopper → Counts → Open counts**. A small report may reveal one visit’s outcome. Reader ZIPs include full pictures. Obtain permission for each use of the footage.

## Other demonstrations if asked about item movement

These are separate experiments in **Actions**. They test the evidence for contact, movement and a later state.

1. **Actions → Look & reach.** Keep the gaze fixed and change the hand. One local gaze estimate shifts about 144 pixels. Astra gets both signals right in these six poses. Ask whether the hand touches anything. The pose stops short of contact.
2. **Shelf changes.** Play the A → B transfer. Choose **B only**, then change the route to A → A. “Even returning a can to its starting point could leave it in the wrong slot. The current shelf plan decides.” Choose **Hide the middle**. The two ends alone cannot establish the full history. The local tracker matched or beat Astra where they had the same task in this controlled scene.
3. **Follow the can.** “Which picture proves it came out?” Switch between **Even spacing** and **Track the label**. In **Biggest change**, try F314 and F316. A hand and label have already moved in both frames. The back of the can clears the opening in the second. **Swap in a grip** changes only the evidence picture.
4. **Find a real can.** On picture 39 choose **DINOv2**, then **Mask**. “The marker is on the wrong tin. This would slip through if I checked only the missing points.” Choose **Astra** and **Label turned away**. [The trial](recovery.md) covers one distinctive product in a lab.
5. **Location.** Choose V12 and reveal the equipment markings. “Every shared label matched. The markings disagree. This is where I want a fixture key from the spatial map before joining visits.”
6. **Movement** and **Alerts**. Two frames resolved direction on 30 selected reaches and withdrawals with three false direction calls elsewhere. Switch to 12 uninterrupted minutes. The two-picture check removed 57 false alerts from the local detector’s proposals. Six fewer reaches survived. [The test](stream.md) missed its recall target.

For a hands-on review, open **Actions → Try a clip → Use transfer example → Capture five frames**. The selected time is the centre. Confirm the order and shelf position, then compare the packets for one, two and five pictures. An optional reviewer can return an answer for each. The app labels imports unverified. No manual answer becomes a scored Astra result.

## If you have one minute for the original attention project

“Would you move a product based on this heatmap? I built a tool to check how much of that decision one camera can support.”

1. Choose **Photos** and open the eight-photo example. Select photo 4. “These are eight synthetic photos. Auki QR Lab found the shelf. A local detector suggested a head in each picture. Each Astra reader saw one picture. Zero calls went to the lower shelf. Here’s the lower target that count hides.”
2. Choose **Replay Astra QR batch → Load saved replies**. “I reversed the eight replies to test whether the app could still match each one to its picture and marks. Anyone could copy that check, so the tool labels an imported answer unverified.”
3. Choose **Import 8 answers → Upper row**. Step through a matching photo and choose **Back to counts → Done → Inspect SQLite run**. “I can trace a count back to the pictures while the survey is open. The stored report keeps only the totals and setup. I restarted the server and browser and got the same 472 bytes back.”

If the question is whether this travels to a real store, open **Check 78 retail photos → Camera 0**. “Both methods put four looks on the lower shelf. Three of the local model’s four came from outside the bay.” Choose **Camera 1**. “Here both methods got seven of nine lower calls right. I’d test each view with known targets before moving stock.” The [study](camera-results.md) uses a second group of volunteers in the same staged scene.

For a spatial computing audience, choose **Astra · QR + detector → Auki calibration**. The synthetic shelf opens 5% too large. “The four QR marks fit within 0.15 pixels RMS. The camera is almost 17 cm out of position.” Choose **Camera → Original**. The four marks still fit. The position error falls to 0.26 cm. **Shelf GLB** opens the same two-row result in a 3D viewer. The counts come from all eight photos.

For an applied AI discussion, try **Check 78 retail photos → All 78 → Replay Astra on unknowns**. “Can we ask Astra only when the local model withholds? Here, 17 extra reads would recover 13 correct answers. They would also leave 14 mistakes untouched. I would check a sample of accepted answers before trusting that policy.” This uses saved readings. The [paired replay](camera-fallback.md) also gives a case where the extra reads introduced errors.

For a follow-up, choose **Check shelf calls on 156 photos**. “What if we check every local shelf call? Both readers named B2 six times. Click the cell. Only two of those targets were actually B2. Now switch to Whole bay. The same rule withholds more correct answers than mistakes.” The [second check](confirmation.md) uses different images of the same people.

For a product discussion, choose **Follow a moved product**. “We moved Blood orange left. The model counted one look after the move and the script has one. Here’s the picture the model counted.” Select **See the missed target · 7**. “Here’s the intended one. What I would ship to the operator is a way to check the camera before acting on those totals.” Under **Astra · Codex**, compare the row answer with the unknown product. The [two layouts](visits.md) reuse one animation.

For a 30-second scale check, choose **Auki calibration → Scan four QR cards**. Compare **Measured shelf** and **Preview +5%**. “These squares measure 126 mm. The oversized shelf would make them almost 132 mm. I’d measure the actual print because a printer can shrink them.” Try [the controls](scale.md) for examples of errors this can miss.

## For a hands-on demonstration

Use any of these optional examples for a technical audience.

| Time | Try | What to point out |
| --- | --- | --- |
| 0–20 s | **Photos → Try a blind read**. Pick a zone or **Reveal without guessing**. Choose **Watch at 00:02.75**. | The independent photo reader withheld its answer. The local model and the separate video review chose A2. A single example cannot establish the benefit of video. |
| 20–35 s | **Export → Shelf report**. Expand **Unknowns could change the leader**. Select B2, then A1. | Four unassigned seconds could put almond milk ahead of blood orange. Green apple would still trail. The exercise leaves the estimates untouched. |
| 35–60 s | **3D shelf → Scan four QR cards → Use in 3D view**. Choose **Orbit → Original**, drag the camera diagram, then **Size +5%**. | Auki QR Lab locates the corners in a setup photo. Auki PnP Lab estimates the camera pose. A 5% scale error moves this camera 16.7 cm even though the projected corners still line up. |
| 60–80 s | **Shelf swap → By product**. | The same gaze schedule produces different totals by product. Link a display change to a versioned product map. |
| 80–105 s | **Photos → 60 · Benchmark**, then **60 · Photo survey**. | With the same photos but different model inputs, correct answers fell from 45 to 35, errors from 15 to 7. The app left 18 unresolved. Each photo in the app workflow had a fresh Astra reader. |
| 105–120 s | **Benchmark → Moving shoppers → Outside bay**. | On 51 shared answers outside the bay the local detector pipeline made 13 false shelf calls, Astra made 24. Only seven people contributed. Propose testing one new bay with known looks away. |

## If someone asks to see the implementation

- **Can I try my own picture?** Choose **Photos → New photo survey → Try a sample photo** first. Follow the [offline example](photos.md#practice-offline-in-sightlinehtml). It demonstrates a marked guide, validated JSON import and counts export. The installed application also supports local or authorized cloud inference and stores photo counts without persisting the pictures.
- **What happens with subtle eye movement?** From **Chilled drinks**, choose **Try the steady-head test → Inspect eye movement**. In this animation the change is below a pixel and all four analyses withhold every answer. The intended target comes from an animation script.
- **Where did the model results come from?** The [four-film comparison](encounter-results.md) includes eight completed GPT-6.3 Astra API runs. The earlier archived readings came from separate sessions in Codex. They used Video Understanding, photographs or ordered images. The local model ran on this project’s inputs.
- **What can be verified without access to images?** Run `uv run --no-sync python -m scripts.recheck` after setup. The [grouped counts](paired-counts.json) reproduce the paired scores and participant bootstrap intervals. The [engineering notes](engineering.md) cover the model boundaries and storage decisions.
- **What did the measurements change?** The prototype originally reported attention by zone. On 512 staged photographs, the whole shelf was only five assignments short while the left column was 32 short. That led to **Photos → A2**, which can trace incorrect estimates in both directions. The [matched groups](comparison-protocol.md) show why a before-and-after comparison needs a control.
- **How do you know a change is real?** Choose **Photos → Compare surveys**. Both groups have 57 shelf targets. Astra counted 64 here and 50 there. Choose **Reshuffle pairs** once to see 58 and 56. The original gap was rare. Just 0.26% of the possible splits were as large or larger.
- **Can I see the data path?** The installed app [restart test](reproduction.md#reopen-a-real-survey) used eight included photos, a QR setup image, eight local model calls and an empty report library. A new server process and browser exported the same counts with no new model calls.

Auki’s [published demonstration](https://www.auki.com/community/news/auki-community-update-recap-sep-18-2026) already shows a shelf attention map. Sightline tests whether a particular look and a later reach go together, and when the evidence is too weak to tell. There has been no comparison with Auki’s private systems.

## Build the small comparison

Run from the source root after [installing the locked dependencies](../README.md#verify-the-build).

```sh
uv run --no-sync python -m scripts.pairs
uv run --no-sync python -m scripts.pairs --check
node scripts/check-pairs.mjs
```

[The encoder](../scripts/pairs_media.py) places the four synchronized visits in a single 2 × 2 film. Row one starts at Berry and row two at Apple. The left column follows the first look. The right crosses to the other row. A single decoder supplies both views, so they cannot drift apart. Seeking addresses individual frames at 24 Hz. **Guide** renders the reference eye ray or the measured box of the can only at the five cue frames. The downsampled movie is for the reader of the demonstration. Astra saw [the original pictures](customer.md) without the guide.

[The builder](../scripts/pairs.py) checks the movie index, clips, input combinations, replies and cue times. It rebuilds the presentation with the saved video and compares it byte for byte. It also decodes all 168 frames and compares every color channel of each tile against the resized original. [The browser check](../scripts/check-pairs.mjs) runs offline. It compares both visible windows with crops of the master film after switching, seeking, replaying and scrubbing and checks the controls at 15 widths.

The small file includes two results from the [head-turn test](turn-pairs.md). Its four scripted edits demonstrate the difference between linked and unlinked counts. Neither exercise measures the accuracy of an installed retail camera.
