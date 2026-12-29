# Applying the frozen anchor rule to the released endpoint metadata

Recorded after the original seal and the direct filename-index check,
before checking anchor maxima. The literal frame-index gate failed.
All 4,510 detections use identical start and end residues of 5 modulo 6.
The minimum anchor is -1. Thus no valid direct filename row interpretation
can cover every interval. Equal start and end anchors also occur.

Apply the anchor alternative in MAPPING.md. Number the observed lattice
-1, 5, 11, ... from zero. Both endpoints are inclusive. For coordinate x
the zero-based chunk is (x + 1) // 6. Require exact divisibility, minimum
anchor -1, and every represented chunk within the release matrix. Reject
the reference if the original max-pooling constraint fails. Do not search
other alignments, ignore events or change the absolute error threshold.
This convention is inferred from interval structure, not documented as
such by MERL. It affects internal checks only, never source frame sampling.
