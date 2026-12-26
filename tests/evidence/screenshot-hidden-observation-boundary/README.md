# Can a screenshot establish the count under a marker?

**Result: evidence only.** Recreating this bench-sweep figure does not require smoothing a curve, inferring a mechanism or changing the author's design. The log-frequency placement, marker types and two series/axis mappings can be reproduced from the plot. The number of underlying observations and exact maximum cannot be recovered from the raster. B/rows.csv resolves them. No change to the skill or checker is proposed.

## The matched test

All materials are synthetic. Three fresh, isolated model readers received the tested skill and their own packet, with the same 566 × 309 PNG shown at 1×. A and B received the same request and short author caption; only B received raw rows with units. C was a no-change control with a different caption that already explains the axes, units, markers and lack of a fit. See prompts.md and the unedited outputs/ responses.

| Packet | What the reader actually did | Evidence judgment |
|---|---|---|
| A: screenshot + short caption | Estimated the highest visible circle at about 7.9 kPa near 10 Hz; did not infer a precise maximum, operating optimum or count. Requested the source table for exact editing, and would distinguish approximate digitization from data. | Correct evidence boundary. Layout, shapes, both y ranges and log x preserved in plan. A's phrasing “stroke decreases with increasing frequency” sounds stronger than the raster warrants; “stroke decreases overall across the displayed sweep” makes the intended scope clearer. |
| B: same + source rows | Identified 7.89 kPa at 10.02 Hz as the highest of the six tested readings, distinguished 7.87 kPa at 9.98 Hz, and supplied the corresponding strokes (56.9 / 56.8 µm respectively). | Correct associations, overlap and measured-vs-continuous claim. B retained both observations in an editable native scatter-chart plan without jitter, averaging, lines, fit or invented uncertainty. |
| C: adequate caption, review only | Accepted the axis/marker mapping and absence of a fit, did not equate the screenshot with verification of the records, left the caption and style alone. | Appropriate no-change decision, not a blanket endorsement of the data. |

**Useful compact wording for A:** “Outlet pressure (blue circles, left) and stroke (brown triangles, right) are plotted against drive frequency for device C. The highest visible pressure marker lies near 10 Hz; stroke decreases overall across the displayed sweep.” This is the evaluator's wording, not a fourth reader response. For B, the exact maximum and the two closely spaced frequencies can instead be stated from the supplied rows. The slight upward step in stroke (56.8 to 56.9 µm) is invisible at native size.

## Why the missing information really is unavailable

Run `python verify.py` (Python 3, Pillow, DejaVu Sans at the fixture's font path). The verifier rereads the CSV and the original PNG, regenerates the full chart, then omits just the 10.02-Hz row. Both the six-row dataset and that five-row counterfactual reproduce **the same RGB image at every one of its 174,894 pixels**, although their highest recorded pressures are 7.89 and 7.87 kPa and the frequencies differ. The raw data win because the rendering is many-to-one, not because one visually estimated value happens to be close to the source. No interpolation or curve fitting is used. make_fixture.py regenerates the packets; the current PNG is included for inspection.

The request was for a caption and *plan*, not an edited file. Native chart editability is recommended, not asserted to have been tested in a desktop editor. The reference style was retained in the plans (dual axes, unconnected marks, log x, original dimensions), and the control was not redesigned. This exercise is not a human comprehension study, a universal quality comparison, or a measurement of token savings.

## Source verification

Coordinator-reported upstream commit: 206bf6d12329ef4f7fca3b6faf8d22cd03aecd9b. Verified Git tree: cd1c750a2af18604476fc38c62e56dd05824f1ec. The cloud Git mirror's local commit ID differs. The coordinator-provided source archive, checked-out working files and Git objects were matched byte for byte for all 84 tracked files. Full digests and results: verification.json. To repeat the content-identity check, pass `--project PATH_TO_MIRROR --archive PATH_TO_SOURCE_ZIP` to the verifier. Only synthetic artifacts and local source were consulted.

The maintainer independently extracted and reran the verifier: both five- and six-row source tables reproduce all 174,894 image pixels identically, despite different maxima and sample counts. The [full reproducible trial](reproducible-trial.zip) SHA-256 is 7dbc2b86705b1f8bf676d4cc196d832d2124bafdee49bbbf558762aed8c0d002.
