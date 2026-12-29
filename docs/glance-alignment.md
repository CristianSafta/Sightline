# Exploratory alignment check

The first [reference test](glance-close-protocol.md) returned zero displacement for each original picture. Part of the alignment window contains more shelf detail than face texture. Keep those results and do two additional calculations.

Start with the existing fixed crop and the same two centre-pose references. Keep the translation range, scoring region and error calculation. This time determine translation using only the region left of the crop centre and above or below the central eye strip (|y| ≥12 using the same half-open 24 pixels). For another check, use just the upper left portion of that region, which includes the eyebrow. The head can rotate, and the eye itself can change inside this crop. This is an investigation of the error, not a new independent test. Use both camera views and the full list of image transformations. Include every result and the measured translations.

Use no per-query landmarks or offsets from the renderer. Angles and reference images are limited to this actor. An algorithm that works here may fail if the person moves, if the camera changes or if the exact same calibration is unavailable.
