# MERL reference mapping, sealed before decoding score files

Prepared on 2026-12-26 UTC using only publisher documentation, ZIP
directory entries and path metadata. No evaluation targets or annotations
are inputs. The archive SHA-256 is
`2d73d0b315145f6b22392ceaa0d2a1e0b9cb9d7290c53802108b7b7b9ef583a3`.

## Scope and evidence

[Publisher release](https://www.merl.com/pub/tmarks/MERL_Shopping_Dataset/ReadMe.md)
defines five actions in order. Translate IDs 1 to 5 as reach, withdraw,
inside, product, shelf. Translate the remaining background class as other.
The score matrix has six entries per chunk of six consecutive 15 fps
filenames. The detected segments use row numbers into the filename list.
[Singh et al., section 4](https://www.merl.com/publications/docs/TR2016-080.pdf#page=8)
specify max pooling over all chunks in a detection. The underlying model
uses past and future context. It is an offline reference.

## Score consistency gate

Read only paths before whitespace in Results/frame_names.txt. Ignore any
trailing fields. Require 56,760 paths, 28 contiguous sessions covering
subjects 27 to 41, each starting at thumbnail 4 and increasing by one.
Each session length must be divisible by six. Number rows globally from 1.
For filename line n use row 1 + floor((n - 1) / 6). Require 9,460 rows
and six finite scores per row, accepting a transposed storage layout.

Inspect structural metadata to decode MATLAB containers and columns.
Interpret each category's detection record as a start, an end and a
score. Require finite integral endpoints and nonempty intervals within
the global filename list. Interpret the published 1-based inclusive
endpoints first. Allow only 0-based versus 1-based and inclusive versus
exclusive end conventions for frame intervals. Use the chunks containing
the covered filename rows. If both endpoints instead denote chunk anchors,
use their containing chunks inclusively. Do not optimize a temporal shift.
For each structurally valid common interpretation compare every
detection's published score to the maximum for each candidate score
column over all its covered chunks. Allow a match only if every absolute
error is at most 0.00002, with zero relative tolerance. Require exactly
one injective assignment of the five actions to six columns across
all matching interpretations. Otherwise fail closed. Use the unused
column for other. Record any equivalent endpoint interpretations.
Do not drop outliers, optimize orientation using labels or alter tolerance.
Select the largest score per row, breaking exact ties by first stored
column and flagging ties.

## Source clock and ambiguity

The original clock is treated as 30 fps. The publisher does not specify
the phase of conversion to 15 fps. Assume 2:1 decimation without drift or
extra trimming. For one-based original frame f, let the first retained
source frame b be 1 or 2 and thumbnail numbering origin a be 0 or 1.
For the two neighboring choices floor and ceil, the candidate thumbnail
is a + round_choice((f - b) / 2). The nominal convention is a=1, b=1,
floor. For thumbnail h inside that session's listed range [4, H], use
one-based first session chunk + floor((h - 4) / 6). Never extrapolate
or clamp into another session. Flag uncovered variants. Report nominal
output, all variants, and ambiguity independently of the predicted class.
A robust row exists only if all eight choices yield the same covered
chunk. The interior of zero-based local chunk j is 12j+10 to 12j+17.
Preserve all target instants and coverage counts. Never choose a phase
using predictions, target labels, or performance.

If a session frame count N is provided, reject requests past its end.
Each phase requires N >= 2(H - a) + b. If no phase is possible mark the
recording incompatible and withhold predictions. Flag partial length
compatibility without selecting a preferred phase from it. A tail of
120 or more additional original frames beyond every possible last
thumbnail merits a warning because listed lengths are multiples of
60 thumbnails. This is a diagnostic only. An unknown length is unverified.
These checks cannot establish exact source-image identity.

## Independence

Use synthetic fixtures and internal publisher consistency only.
Do not load labels, footage or selected test instants. Never display
class scores, decoded events or evaluation outcomes. Bind downstream
execution to this document and the official ZIP by SHA-256. Keep the
original mapping and its hash unchanged even if validation fails.
