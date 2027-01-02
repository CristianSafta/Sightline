# Sightline, from a video to a shopper report

**A shopper looks at a red can, picks it up and puts it back. They reach for a green can next. Does it leave the shelf?** A heatmap can show a concentration of attention near the red can. The last question needs evidence about a hand and a moving product. Sightline puts both kinds of evidence beside the video.

This guide uses a 12-second animated visit with real recorded model responses. You can follow the whole example without an API key, a camera or a running model. The first half is a tour. The second explains what the software actually measures, how to run your own video and what to show in an engineering review.

[Download the demo](https://github.com/CristianSafta/Sightline/releases/download/v0.2.1/Sightline.html) · [Walk through a report](#follow-the-red-can) · [Try your own video](#run-your-own-clip) · [Interpret the experiments](#what-did-we-learn) · [Engineering walkthrough](#how-the-system-works)

## Which file should I open?

Find the downloads on the [release page](https://github.com/CristianSafta/Sightline/releases/tag/v0.2.1). The source archives require a frontend build. Use `Sightline-local.zip` for a prebuilt interface.

| What you want to do | Open | What happens |
| --- | --- | --- |
| Analyze a clip and save the results | **Start Sightline.cmd** in the project folder or the extracted local package | The local service opens **Analyze** in a browser. Keep the terminal running. |
| Give a demo without a setup or account | **Sightline.html** in the release folder | It opens the recorded report for film A. All four comparison films play offline. No new inference runs. |
| Watch a guided example or send a one-page summary | **Sightline-tour.mp4** and **Sightline-brief.pdf** in the extracted review ZIP | The silent video shows the full visit and a synchronized comparison. The PDF summarizes what was measured. |
| Share a static web preview | **Sightline-site.zip** | A static host can serve the extracted folder. Media loads on demand. See the [hosting guide](site.md). |
| Show just the original heatmap question | **Sightline-pairs.html** | A smaller, earlier animation study. Use the main app to process videos. |

On Windows, the [launcher](../Start%20Sightline.cmd) opens the right port. A fresh installation normally uses [127.0.0.1:8765](http://127.0.0.1:8765/). A checkout that already has a separate video library under `.local/studio` reopens [127.0.0.1:8766](http://127.0.0.1:8766/). If the server is already running, open the existing tab or its URL. See [installation and model setup](../README.md#run-locally).

### Three places to go

- **Analyze** accepts a video. The example card opens a saved result.
- **History** contains your analyses, including partial and stopped runs. You can search by title.
- **Experiments** shows the questions behind the design, how we tested them and where the evidence falls short. Older tools are grouped under **More experiments and research tools**.

![The installed Analyze screen with a video drop area and a recorded example](images/encounter-analyze.png)

## Follow the red can

Choose **Explore the sample report**. Film A opens on Astra’s native video reading. The blue Astra button tells you whose conclusions you are reading. **See stills report** changes how Astra received this same film. **Gaze-LLE** and **PaGE** switch to local readings of these same frames. All four readings are saved. **Run this video** prepares a new analysis and is a separate action.

![The Astra heatmap, two product paths and a timeline of twelve observations](images/encounter-report.png)

### 1. Begin with the heatmap

The largest red spot sits around the upper opening. The map combines the estimated gaze targets from twelve times across the visit. Each plotted point adds the same amount. Red means that several points overlap. The color does not measure confidence or the number of seconds spent looking at an item.

Click a number under the video to inspect that moment. The point is an estimate in the picture. In films A and B, a second marker shows the eye target programmed into the 3D scene when the exact frame and a valid target are available. In your own videos there is no such answer key. The model can also conclude **outside the frame** or **unclear**. Both stay off the heatmap.

Notice the less intense spots between the shopper and the shelf. An object can move through the picture. A spot in empty space on the opening frame may line up with a can in someone’s hand later. Use **Moment** to see what was there at the time.

**If the camera moves**, the heatmap still opens, including in saved reports. It combines positions on the screen. A small shake may spread a cluster slightly, while a pan can bring several different products under the same spot. Sightline warns when it can confirm a repeated shift across the picture. Choose **Moment** to check the original frame, then **Heatmap** to return to the overview. You can do this without running the models again.

In this recorded example, the dot and scripted target appear only on a paused sample. Select a numbered sample to return to its frame. On new reports with more than 12 checks, use the arrows below the player. In **Every frame** reports, **Moment** can also show the gaze estimate as each frame plays.

### 2. Check the action against its evidence

Select **Picked up** at 3.50 s. The player jumps to a frame Astra cited for the red can. The green marker is the action location. The small pictures underneath show the evidence for that observation. Select a picture to move to a different point in the sequence. Press play to see the surrounding motion.

Select **Put back** at 7.50 s. Compare 6.00, 6.50 and 7.50 s. The hand moves away and the can remains on the shelf. The object was already back by 6.88 s in the script. The time printed next to an event is a useful supporting frame. It can be later than the physical action.

![A selected return with six earlier and later frames and the original model description](images/encounter-evidence.png)

### 3. Read the outcome for each product

Look at **Product paths**. Selecting any step reopens its evidence.

| Film A | Actions in the native video report | What can we conclude? |
| --- | --- | --- |
| Red can | Reached → Touched → Picked up → Inspected → Put back | The shopper took the can off the shelf and returned it. |
| Green can | Reached → Touched → Picked up → Inspected → Held at end | The can is still visible in hand when the clip ends. |

The two inspections are the model's interpretation. In particular, the script labels the second ending as a hold. Watch the clip before treating that second movement as deliberate inspection. The app groups descriptions from the model. Identical-looking packages and changing names can cause mistakes. There is no checkout record here, so neither path tells us what was bought.

In films B and D, choose **After contact**. The model described an empty hand pulling away while the can stayed on the shelf. The exact sentence also appears below the product. Select it to see the supporting pictures. Sightline only shows this text when the model gave a separate observation for that product after the touch.

#### Other observations

Film A shows two successful pickups in **Product paths**. The first row under **Other observations** still says **None seen**. A successful pickup by itself does not count as an access issue.

| Row | What counts |
| --- | --- |
| **Access issues & dropped items** | A shopper reaches, falls short and withdraws empty-handed. An object physically blocks access. An item falls. |
| **Shelf changes** | A gap becomes visible, someone straightens or moves an item, adds a unit to the display or returns a product to a different slot. |
| **Shopping context** | A visible action such as pointing, crouching or holding a shopping list, or another relevant observation that has no more specific category. |

Select an observation to see its supporting frames. **None seen** means Astra reviewed the footage and reported no matching event in the frames it examined. A dash **—** means the category was unassessed.

The v0.2.1 downloads call the first row **Access & handling**. The current source build uses **Access issues & dropped items** for the same events. Saved reports use the new wording when reopened.

### 4. Change the model, then change the input

Select **Gaze-LLE**. It uses a head detector to locate the shopper, estimates a gaze target in the full picture, and can reject a weak or offscreen prediction. It has no product-action output. The dashes mean **unassessed**, so a missing pickup count tells you nothing about whether a pickup occurred.

![Gaze-LLE mapped seven samples. The action timeline and counts are blank.](images/encounter-local.png)

Return to **Astra**. Select **See stills report** to switch the input, keeping the clip. Both Astra reports have the same types of fields. They can disagree. At the bottom, expand **How this report was made**. The video report shows which full frames were confirmed, the number of reads, deletion status and cost estimate. The stills report lists the picture count and, where recorded, the action review times.

### 5. Find something a heatmap cannot show

Open **Experiments**. In the first comparison, switch between **15.25 s** and **End · 17.92 s**. The red can is on the shelf at the end of both C and D. At 15.25 s it is in front of the shelf in C. A stock photo taken before and after this visit would completely miss the temporary pickup.

Open **Video** under C. Select **Reached short** at 2.25 s, then the next one at 8.00 s. The hand extends, leaves a gap and withdraws. A later reach succeeds. **Access issues & dropped items** counts the two short reaches. Those moments can help a team review shelf accessibility. The recording cannot explain why the shopper stopped, whether the shelf is too high or whether the person intended to buy anything.

![Film C. Two separate short reaches appear in the timeline, with the first reach selected and six frames for review.](images/encounter-reaches.png)

## Run your own clip

The gaze settings below are available in the [current source build](../README.md#from-source). The v0.2.1 download requests 12 Astra gaze estimates even when the reader examines every frame. Opening an existing report preserves its original estimates. Use **Analyze again** to choose a new schedule.

1. Record one short interaction with a fixed camera. Include the display, shopper’s face, hands and product, with a little time before and after the action. A side view can make changes in hand-to-shelf distance easier to see. A cut or pan moves the shelf under the heatmap.
2. In the installed app, choose **Analyze → Choose video** or drop one MP4, MOV or WebM. The limit is **1–45 seconds, up to 80 MiB**. Try an H.264 MP4 if a phone export fails. Sightline creates a silent copy on your computer for the preview.
3. Give it a short, non-identifying report name. Choose **Gaze-LLE** or **PaGE** under **Local gaze**. **12 samples** checks evenly spaced moments. **Every frame** checks the silent copy at 12 fps and takes longer. Choose **Astra** to include product actions.
4. For **Astra → Native video**, choose **Adaptive** and pick **Standard**, **Detailed** or **High density** for roughly one, two or four gaze checks per second. Each asks for at least 12 checks. **Every frame · 12 fps** requests gaze on all frames. Beyond 18 seconds it needs two paid requests using one upload. **Selected stills** keeps 12 gaze checks. Review the counts before approving. Faces can remain visible after audio is removed. Use footage you have permission to send.
5. Select **Run both models** or the single-model button. Two progress indicators show the separate work. You can leave the page. Keep the server running and return through **History**. A request already sent can still incur charges after **Stop**.
6. Review the timeline against the video. Use **Report options** to export JSON or print the current view. From a saved report, **Analyze again** reuses the local copy and opens a fresh preview. Changing modes needs new approval. Reopening a result is free.
7. Use **Delete report** when you no longer need it. Other reports that use the same movie retain their copy. Deleting the last reference releases the imported media. Your original recording stays intact.

### Optional Auki shelf map

The shelf map uses fixed physical reference points. When either analysis flags camera movement, Sightline pauses shelf projections and their JSON export. The video heatmap and individual gaze points remain available.

In **Analyze**, expand **Try a synthetic video with Auki QR cards** to preview the [berry return](../demo/encounters/qr/berry-return.mp4), [short reach and apple return](../demo/encounters/qr/apple-return.mp4) or [berry hold](../demo/encounters/qr/berry-hold.mp4). Each has four printed corner codes and a fixed camera. Check the grid before starting. Reopen a saved report in **History** and expand **Auki shelf map** below the findings. Select an action to jump to its frame.

For your own clip, turn on **Map the shelf with Auki QR**. Auki QR Lab reads the four card centres from the opening frame or a separate setup photo with identical framing. The photo stays in the browser. The printed labels identify corners and carry no Auki location ID. Optional Auki PnP Lab camera estimation needs the centre-to-centre width and height in metres and the focal length in pixels for the normalized video. The camera model assumes square pixels and a centred principal point. Neither module adds a paid request.

**Export shelf JSON** saves the selected model’s timed observations in shelf coordinates. To relate these to a store, a downstream system would need to identify the fixture and transform its coordinate frame into a registered Auki domain. Sightline does no live synchronization. An observation projects onto the plane of the cards even when a hand is in front of the shelf. In the short reach clip, the fingertips stop about 5.8 cm short of the red can despite overlapping its outline. Compare the original model reading with the scripted action.

Servers running an older version use the visible **Auki QR ·** title prefix to repeat a first-frame scan with a 2 × 2 grid when the report opens. Restart the local app to enable custom grids, setup photos and manual camera measurements.

### What if a model is missing?

- **Connect OpenAI** appears in the installed dashboard. Use the masked field there. A session key lives in the local process until it is disconnected or the server stops. Browser autofill is controlled separately by the browser. Keep keys out of chat, source files and reports.
- **Set up the local model** opens the setup instructions for Gaze-LLE and the detector. The [local model guide](gaze.md#run-it) covers model files, CPU inference and optional acceleration.
- **Offline preview** can play and compare the readings without a key. Start the installed app to run new model inference.
- **Partial** means one model or part of its task failed or had insufficient evidence. Open the preserved result and read the warning. Check usage before submitting a new live run.

## How the system works

```mermaid
flowchart TD
    A["Choose one clip"] --> B["Local preview · silent 12 fps MP4"]
    B --> C["Confirm models and any OpenAI use"]
    C --> D["Local detector + Gaze-LLE + camera check"]
    C --> E{"Astra input"}
    E --> F["Native video · full MP4 and targeted reads"]
    E --> G["Stills · gaze, preview selection and action review"]
    D --> H["Check timestamps, coordinates and result states"]
    F --> H
    G --> H
    H --> I["SQLite report and linked local movie"]
    I --> J["One player · separate model views · evidence and export"]
```

The browser is a React and TypeScript application. A FastAPI server runs on the same computer. It manages media and model access. SQLite records a visit once, with a separate result for each selected model. An error in one result can leave the other intact. The two models work in parallel and neither receives the other’s predictions.

### The two clocks people mix up

**12 frames per second** describes the silent movie. Film A lasts 12 seconds, so that copy contains 144 video frames. Astra asks for 12 checks on Standard, 24 on Detailed, 48 on High density and 144 on Every frame. The local model can check 12 or all 144. Choose **Moment** and use the arrows to inspect adjacent estimates. A source recorded at 30 fps is still reviewed at 12 fps.

The extra checks can reveal a brief change between the original samples. Each local gaze prediction still uses one image at a time. For comparable colors, each mapped point in a 144-frame run carries 12/144 of the weight of a 12-sample point. The denominator includes offscreen and unclear frames. Astra's action timestamps can come from any supported moment in the action review.

| Work | What happens | One thing to watch |
| --- | --- | --- |
| Local vision | Tinylens finds heads. Both local models receive a head box and the whole image at each requested time. PaGE also receives a crop of the head. OpenCV checks whether the view moves. | A head box says where to start. The unknown is the target. Head pose and context can influence the estimate. |
| Native video | Astra can revisit short intervals of the silent MP4. Each approved request allows up to eight video reads. | Adaptive accepts a distinct full frame within 125 ms. Every frame requires the exact frame. Missing views stay unclear. |
| Selected stills | The server samples the whole clip. Astra gets shuffled gaze images, a selection task on previews, then detailed pictures in order for actions. | The action reader has 12 pictures. It can miss an event between them. Up to 60 images count across requests, including repeats. |
| Evidence checks | Sightline verifies which frames were available, rejects conflicting or unsupported changes and checks the last frame for a final hold. | A valid timestamp establishes that a picture was available. The interpretation can still be wrong. |

Read [native video and stills](encounter-astra.md) for the requests and safeguards, [local gaze](encounter-local.md) for the detector and thresholds, and [data handling](../SECURITY.md) before working with recordings of people. The installed library is unencrypted and designed for one trusted computer.


## What did we learn?

**The strongest demonstration is following an object through time.** In four scripted clips, Astra separated a grip from a pickup, distinguished a temporary removal from leaving an item in place and reported two separate short reaches. The local gaze model provides a useful second view for attention. Only Astra provides those action descriptions in this app.

![Video and stills compared on actions, cost, time and event timing, including the two repeat-reach clips](images/encounter-comparison.png)

**Video and stills tied on the main actions in this small check.** The successful native video runs used one request each and cost about $0.79 together. The successful stills runs used three each and cost about $0.99 together. Native video took about 44 seconds per clip and stills about 20. The two workflows also differ in prompt, resolution and timing. The [full results](encounter-results.md) include the unsuccessful integration attempts and scoring rules.

**Does asking for every frame help?** The [paired native video benchmark](encounter-density.md) compares the usual adaptive reads with a 12 fps request on the same films. In Experiments, choose A, B, C or D to compare the verified frames and cost of each new run.

**Astra can report a reach even when gaze is unclear.** In [eight overhead MERL Shopping videos](encounter-native-reach.md), Astra left all 96 gaze samples unclear. It still matched 14 of 20 independently labeled reaches. Five other reports had no match. From selected pictures it matched nine, and from evenly spaced pictures it matched three. The API and Codex workflows used different tools and questions.

**A fuller heatmap can still be wrong.** In a separate check on four selected recordings, Gaze-LLE placed 28 points out of 48, compared with four for Astra using stills in Codex. There were no measured eye targets. We know how often each method placed a point. We cannot say which was closer to the truth.

**How close were the local estimates?** On [42 supermarket sequences](encounter-local.md#automatic-local-model-on-supermarket-sequences) with assigned targets, the automatic local pipeline mapped 224 of 421 labeled moments. Of the plotted points, 99 were within 80 pixels of the reference on a 640 × 480 image. A guess at the image center matched 34 times on the same frames. Only the local pipeline ran in this check.

**Compare all three models.** The retail benchmark now starts with the 375 photos all three answered. On these, exact cell or outside was correct for Astra on 263, PaGE on 230 and Gaze-LLE on 223. The [benchmark notes](benchmark.md) show the additional photos each method answered. Choose **Astra vs Gaze-LLE** to reproduce the original comparison.

**The 88.9% number belongs to a different experiment.** On the 395 of 512 GOO-Real photos where both methods answered, Astra correctly classified whether the target was inside the marked shelf bay 88.9% of the time. Gaze-LLE got 80.0%. A target in the next bay counted as outside. Requiring the exact cell or outside changed those numbers to 70.6% and 60.5%. The study provided head positions and cannot establish the accuracy of the automatic video pipeline. Open **Experiments → Explore the benchmark** for the full denominators and coverage.

### A short demo for an interview

1. **Start with the question.** “Which item got the most apparent attention, and which item did the shopper leave holding?” Show the heatmap first.
2. **Trace the evidence.** Click the red return and green hold. Switch to Gaze-LLE to show the same camera view and the boundary of that model’s capabilities.
3. **Show a control.** Compare C and D at the end and then at 15.25 s. Explain why both the before and after views are insufficient.
4. **Give an honest result.** “Both input methods passed the main scripted checks. Video used fewer requests and cost less in this run. Stills were quicker. The precise action timestamps were imperfect.”
5. **Explain what you built.** Start with the silent import, parallel jobs, separately approved provider access, evidence validation and persistent history. A useful next test would use independent shoppers and cameras with labeled contacts, lifts and returns, including negative examples.

### Where to look in the code

| Question | Implementation |
| --- | --- |
| Where does upload and approval happen? | [Analyze](../ui/encounters/Analyze.tsx), [media normalization](../sightline/media.py) |
| What runs at the same time? | [Pipeline](../sightline/encounters/service.py), [SQLite repository](../sightline/encounters/repository.py) |
| What exactly does Astra see? | [Video task](../sightline/encounters/native_protocol.py), [stills task](../sightline/encounters/cloud_protocol.py) |
| What creates a local gaze point? | [Local model](../sightline/encounters/local.py), [camera check](../sightline/encounters/motion.py) |
| What draws the report? | [Player](../ui/encounters/Player.tsx), [heatmap](../ui/encounters/heat.ts), [observations](../ui/encounters/Findings.tsx) |
| Can the results be checked without spending money? | [Scoring script](../scripts/encounter_video.py), [data tests](../tests/test_encounter_video.py), [browser tests](../e2e/encounters.spec.ts) |

The [architecture](architecture.md), [local HTTP API](api.md) and [documentation index](README.md) go deeper. The older research tools have separate inputs, metrics and assumptions.
