# Readers can infer values that never appear as markers

Two controlled 85-mm scientific figure revisions: different questions, same principle. What does the trace between measured points assert? What does a cap at the window edge assert? The pre-existing visual guide recommends checking encodings but does not give either counterexample. This folder is a source-to-render test, not a new plotting engine, style template, benchmark score, human study or mandatory skill step.

The author figures and source briefs are **synthetic**. Initial defects were intentionally seeded in the figure renderer; they are not prior outputs of the scientific-communication skill. No empirical user data, PPT engine, external lookup or generative imaging was used. The underlying reference axes, legend, point symbols, colors, type, dimensions and notes belong to the simulated author and were deliberately left alone.

| Before | After | Source-based finding |
|---|---|---|
| ![Before: continuous outlet trace across 5 h](artifacts/filter-before-96.png) | ![After: gap for outlet at 5 h](artifacts/filter-after-96.png) | All 17 recorded markers in the three series are identical. At 5 h the outlet was scheduled but not sampled; its 8 h square at zero is real. Removing the false line from 2 h to 8 h keeps both facts. |
| ![Before: B and C capped at the right boundary](artifacts/ratio-before-96.png) | ![After: B has an off-scale bound label; C retains its cap](artifacts/ratio-after-96.png) | The reader cannot distinguish B’s true 7.5 upper limit from C’s true 4.0 when both caps are rendered at 4. In the original 0.5–4 log window, replace only B’s right cap with a continuation and its exact upper bound. |

**Negative control:** With the evidence in `source/source-control/`, the very same “before” images require **no** repair: no outlet sampling visit was scheduled at 5 h and B’s upper bound actually was 4.0. Neither a blanket “always break gaps” rule nor “always mark cap at the border truncated” is defensible.

**How to repeat.** Open `source/briefs.md` for the two constrained author requests and `checks/reader-trials.md` for independent model judgments. In an environment that already has Python, Matplotlib, PyMuPDF, Pillow and NumPy, run from this directory:

~~~sh
python3 render.py
python3 verify.py
~~~

These are optional test-fixture dependencies; the skill and its standard-library checker do not import them. The generator writes editable vector SVGs, paper-size PDFs, and PDF-derived 96/300 dpi PNGs for both versions under `artifacts/`. The compact repository evidence includes the four 96 dpi images only; rerunning generates all formats. The standalone evidence archive also includes the complete exports. The PDF page box is 85 × 61 mm for counts and 85 × 48 mm for ratios; a 96 dpi image is 322 pixels wide due to raster-bound rounding.

**Engineering audit.** `verify.py` calibrates coordinates from the exported SVG's actual labeled tick positions, checks source marker values, paths, subpath breaks, interval endpoints, offscale chevron geometry, label/row association, log axis and document page boxes. It compares the actual before/after PDF raster pixels: at 96 dpi, just **284** changed pixels on the removed outlet segment and **92** in the B endpoint/label area; at 300 dpi, **1,825** and **544**, respectively. No pixels changed outside the targeted areas (bounds and versions in `checks/geometry.json`). This checks internal rendering and scope; it does not guarantee that every reader will understand the figures. All 13 pre-existing checker tests passed; they do not grade visual quality.

**Scope of any guidance edit.** The unmodified skill correctly found both problems and correctly accepted the source-dependent negative control. Treat direct image evidence as the main result; the handoff’s separate optional guidance patch is one conditional worked check in the visual reference, not a claim of a behavioral regression fixed or quantitative uplift.
