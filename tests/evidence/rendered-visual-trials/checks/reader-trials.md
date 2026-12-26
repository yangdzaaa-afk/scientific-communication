# Independent model reviews (synthetic figures, not human validation)

## Image-only reading

Two fresh readers, neither given author briefs, sources, intended conclusion, or filenames identifying the variants, saw actual separate 322 px-wide PDF rasters at nominal 96 dpi. X first saw counts-before then ratios-after; Y saw ratios-before then counts-after. Only after their free descriptions did each receive identical directed questions about the outlet at 5 and 8 h, visible discontinuities and the B/C upper bounds. No reader saw both versions of the same panel. Summaries (not verbatim):

| Reader / actual panel | First impression, before directed questions | Directed answers |
|---|---|---|
| X / counts-before | Inlet highest; outlet fell sharply to zero at 8 h then recovered. | Can trace ~4 at 5 h, but explicitly declined to call it measured without a square. No discontinuity visible; 8 h measured zero. |
| Y / counts-after | Inlet high; outlet interrupted near 5 h; restarts at zero, then rises. Why the point is absent cannot be inferred. | No 5 h outlet count can be reported. No line between 2 h and 8 h; 8 h is measured zero. |
| Y / ratios-before | B had highest estimate and its interval stayed above 1; A and C crossed 1. | Provisionally transcribed both B and C upper bounds as 4; both visibly capped at the border, though clipping could not independently be excluded. |
| X / ratios-after | B largest, with very wide interval extending beyond range; adjacent “7.5” suggested off-scale endpoint. | B extends beyond the window to 7.5; C ends at exactly 4. |

No claim about human comprehension, error rates, reading speed, preferences, model-general improvement or monitor size. The first counts reader was careful: the line encouraged interpolation but did **not** cause them to assert a measured value at the missing visit.

## Source-aware skill execution

A third fresh reader, with the **unmodified** skill (base tree `598f9701cf5228658df6ec25484003464fe52e11`), the source CSVs, the two seeded before images and the neutral review brief in `source/review-request.txt`, viewed both PNGs. They found both seeded defects: the misleading 2→8 h connector through an unsampled outlet visit, and B's cap at 4 in place of its known 7.50 bound. They distinguished C's true 4.00 limit and the outlet's measured 8 h zero. They recommended removing the segment, indicating B’s off-scale bound and optionally expanding the counts note. We **did not** expand the note: the simulated original author requested a local repair and the existing sentence became accurate when the segment was removed. After reviewing the two new PNGs and the same sources with the note-preservation stipulation, the same reader accepted both panels and recommended leaving labels, notes, legend and layout unchanged.

A fourth fresh reader saw **the same exact two before PNGs** and original skill, but different evidence: `source/source-control/` makes the Outlet’s 5 h visit not scheduled for that port and makes B’s true upper bound 4.00. They recommended no changes: there is no missing scheduled observation on the outlet's own 2→8 h span, and both B and C legitimately end at 4. This rules out treating a gap or open continuation as an always-correct stylistic prescription in these fixtures.

The old skill succeeded with source access on these trials: they demonstrate a weakness of the seeded graphics and a gap in concrete worked checks, not a failed skill or a causal improvement from new guidance.
