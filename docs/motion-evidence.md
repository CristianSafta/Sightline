# What the moving pencil tells us about a shelf

**Follow the object. Record which observations support the conclusion.** If a can is in A at the beginning and the end, two different stories fit. It might have stayed there. It might have travelled out into the aisle and back. A video can distinguish those cases if it shows the journey. A more fluent description of the two endpoints cannot fill that gap.

## Which demonstrations?

[Piotr Skalski’s post](https://x.com/skalskip92/status/2132156440534270400) and [Ice Universe’s drawing](https://x.com/UniverseIce/status/2132086979034767730) are plausible matches. [Coverage quoting both](https://tablet-news.com/gpt-6-3-astra-tests-suggest-hand-movements-can-reveal-writing-outside-a-video-frame/) describes the visible hand or pen. We could verify the attribution through the published excerpts. We could not replay those original posts or inspect their complete procedures.

[TechGuyver’s first-person account](https://soulepreneur.com/posts/hidden-handwriting?story=1) is more informative about the method. On one recording of four words, Astra’s first answer had six. The author then used Codex to build a replay. It tracked the visible pen, considered different pen orientations and used sound as a contact cue. The reported low-confidence guess matched all four words. The writer had specified constraints on the task. This is one recording with repeated attempts.

Two reporters tested this with different clips and settings. [Yicai](https://www.yicai.com/news/103484142.html) reports a ten-second recording, 299 frames and 31 minutes of processing at the highest reasoning level. The analysis used the shaft angle, movement, pauses and sound to infer four characters correctly. [TVBS](https://news.tvbs.com.tw/life/4065744) wrote “We are TVBS” and reports that the model returned “I LOVE YOU” after more than four minutes. Neither result establishes the accuracy or latency of a product.

The geometry matters. A pen can pivot while its tip is stationary. A video reveals successive positions and orientation, and a physical model can rule out some paths. Familiar writing patterns constrain what a plausible stroke sequence could mean. A plausible completion can still be wrong. A hand next to a can creates a similar ambiguity. The hand can move without the can, or the can can be hidden while moving.

[A third reporter](https://www.telegraphindia.com/science-tech/signals-in-silence-we-put-openais-gpt-6-3-astra-to-the-test-on-pulse-handwriting-and-lip-reading-does-it-trip-up-prnt/cid/2195123) tried a familiar English pangram. The first response made little sense. The second was a plausible sentence on a similar topic. The third matched. Scoring the best result after retries would conceal the first two failures.

**What is documented about Astra?** [OpenAI’s release](https://openai.com/index/introducing-gpt-6-3-astra/) reports joint encoding of video frames, direct audio processing and the ability to inspect a shorter interval again at a higher sampling rate. Those capabilities can coexist with additional code written by an agent. The [video tool guide](https://developers.openai.com/api/docs/guides/tools-video-understanding) describes selecting intervals, requesting a crop and sampling frequency, and receiving time-ordered images. The model's internal reasoning and exact method on the viral clips remain unknown. A program that tracks a pen in one reproduction does not establish a universal internal algorithm or camera-speed processing.

In that same release, a Higgsfield representative describes reading a product label during a fast camera pass. This is a vendor anecdote with no denominator. [Auki’s September 5 update](https://www.auki.com/community/news/auki-community-update-recap-sep-5-2026) explains why extracting more information per camera pass matters to a robot mapping a store. Test whether the item and its tag can be established together. Count a clearly readable price on a neighbouring item as an error. Measure the missed and wrong prices before considering any action.

## The strongest independent check

[Wu and Cong, MotionLeak, December 21 preprint](https://arxiv.org/abs/2612.35017) recorded five people across twenty messages. In their [handwriting test and scoring appendix](https://arxiv.org/pdf/2612.35017#page=6), GPT‑6.3 Astra matched 15 of 20 messages on silent videos where the hand and upper pen were visible and the page and tip were hidden. The matched messages were the five short expressions and the ten single sentences. None of five longer passages matched in full. With sound the count rose to 16. Exactness here follows their text normalization. This was a small controlled set with Codex CLI and video inspection available. Comparators had different tools. The results describe a workflow and leave uncertainty about fresh footage.

One useful control is in [MotionLeak §6](https://arxiv.org/html/2612.35017v1). A writer changed the ending of two familiar quotations. On muted video the system recovered the altered endings as well as the originals. The prompt cautioned against normalizing surprising text. Two pairs are small evidence of using the movement. An equivalent test on a shelf would hold a reach fixed and change whether a product came out.

**What about the password clips?** Movement can reveal information that the camera never shows directly. Demonstrations of that privacy risk are not reliability studies. The preprint's typing task concerned ordinary messages. Its results cannot be treated as a password recovery rate or a result on a single photograph. For Sightline the takeaway is to minimize what a camera can see. Exclude checkout and input devices from the field of view, keep microphones off, and limit any review packet to a permitted crop of the product and its immediate context. Hands, reflections and labels can still reveal sensitive information. Renaming a file or excluding a face does not anonymize it.

## The shelf version

Start with a known fixture and a visible product label. Measure the package relative to the fixture over time. Keep a timestamp and an actual image at the best-supported displacement. Compare full video review, fixed frames and a small packet that includes this observation. Count false claims on grips without removal and misses on short departures. If occlusion erases the decisive interval, show that the history is unresolved. The store's plan determines whether a final position needs correction. Apparent gaze, motion, final placement and an eventual sale are different variables.

The [original transfer study](can.md) chose an informative middle frame in advance. The [continuous reach check](stream-protocol.md) tests causal triggers using past frames only. Choosing a high-displacement frame after viewing a completed clip would be useful for retrospective review. It cannot support a claim about live latency.

## What we tried

In the [three-reach can test](path-results.md), five spaced pictures supplied proof of two of six rendered returns. Five pictures selected by tracking the print supplied proof of all six. The video readers could write code. Five located red regions and four used template matching. On this controlled scene a local rule already matched the observed results.

Then we checked the [browser tracker on 24 real tabletop recordings](../tools/track/README.md). Its choices captured a large change in 132 of 210 moving tracks. Only 45 of those 210 supplied both that view and a marker close to the correct point. A reviewer needs clean pictures and the ability to inspect the intervals between them.

This comparison contains information from [RoboTrack-Bench by Ai2 and the University of Washington](https://huggingface.co/datasets/allenai/RoboTrack-Bench), available under the [Open Data Commons Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/).

On [a real soup can](recovery.md), the same tracker gave 163 correct points and lost the print before the first substantial movement. A fresh picture still let Astra locate the product when its lettering was turned away. We would use that to suggest a place to look again. A later location alone cannot reconstruct an unseen journey.

We also ran [the actual five-image export](clip.md) through ten fresh readers and checked whether each answer cited a picture showing displacement. **Try it** in Actions → Try a clip → Follow a product → Three reaches. The [grocery test](cartons.md) asks a separate question once the product is visible again. Can the reader distinguish a missing variant from a listed one?

## When a track can make the answer worse

[Ask About the Right Moment, §5.2](https://arxiv.org/html/2610.31471v2#S5.SS2) reports opposite effects on 107 real hidden-ball videos. Qwen3-VL-32B improved from 35.5% to 52.3% with a tracking and association pipeline. GPT-6.1 dropped from 92.5% to 71.0%. These models and processing budgets differ from ours. A cup constrains where a hidden ball can go much more than a nearby hand constrains a carton. Keep a direct-video comparison whenever testing a more capable reader.

In [Contact CO., §4.2](https://arxiv.org/html/2612.31204v1#S4.SS2), motion-capture-derived contacts nearly doubled pose recall on heavily occluded windows, from 17.5% to 34.3% at the authors’ error tolerance. Even that system had a known initial pose and stronger contact evidence than an RGB shelf camera supplies. A prediction made before the target reappears should specify **where to inspect**. Grade it against an independent view made available later. Keep it separate from a verified observation of that slot.
