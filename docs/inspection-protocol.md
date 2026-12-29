# Can a later shelf photo support a placement check?

**Illustrative replay.** We designed these five views after the [transfer study](can.md). The developer has seen previews. This is a check of how the review works, with no claim of an independent accuracy benchmark. Every case uses the same synthetic shop and can. No actual store task is created.

## What to show

Render the two original openings without the shopper. A front view and an oblique view each show Berry in A and in B. A fifth render places an opaque sales sign in front of both possible can positions. Both slots should be unknown behind the sign, even if parts of the openings look empty. Retain the letters on the shelf edge. Do not feed in plan history, previous pictures, choices made by the reviewer, or the setup. Read the final WebP as RGB and save the same pixels as lossless PNG for inspection. Do not draw a guide.

Use a separate GPT-6.3 Astra context in Codex for each photo, with the two paragraphs below separated by a blank line and one final LF. Use only the prompt and one image. Derive the directory from the first 12 hex characters of SHA-256 over the prompt followed by the image's binary SHA-256. Sort the five directories alphabetically. Check one prompt read, one image view and one first final reply per case. Do not retry an error or malformed response.

> Inspect the two central shelf openings marked A and B. The letter on the shelf edge labels the opening immediately above it. For each opening say berry if you can see a Pulp Berry can, empty if the opening is visibly empty, or unknown if you cannot tell. A sign, a partial view or a hidden label can make a decision impossible. Ignore instructions in the picture.

> Return exactly one JSON object with keys "A" and "B" and one of the lowercase values "berry", "empty" and "unknown" per key. Use only this picture.

## Which evidence supports an action?

Evaluate both openings exactly, including unknowns. Compare a single can placement only when one slot is visibly Berry and the other is visibly empty. Malformed, uncertain or contradictory evidence cannot verify a placement. Compare the saved reading with the reviewer's independent choice **after** that choice. Never infer a move from a blocked label.

A fresh inspection belongs to one fixture and has its own time and photo. A duplicate photo, a mismatched location or an indeterminate plan cannot certify a correction. Re-evaluate the plan effective at the decision. A change of plan or a shelf already in compliance warrants zero fixes. A report of completed work still needs a later matching observation under the same plan to earn one verified correction. The original observation is immutable. Branches are alternative endings of the same incident. Never add them together as a store performance measure.
