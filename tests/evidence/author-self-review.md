# Developer self-review on six forward tasks (not independent agent or human validation)

Scope: six synthetic requests under `tests/forward-inputs`. The first two examples and their illustrative answers are replacements, not records of an independent evaluation. Cases 3–6 retain the original self-review. No claim of experimental validation, journal compliance or reader testing is made.

## 1. Specialist electrochemistry figure/caption

The chart shows capacity retention (73.2%) and energy efficiency (51.6%) for one cell at cycle 80. Neither bar gives the film conductivity or compares films across humidity. Plot the twelve conductivity observations from `eis_scope.csv` against relative humidity (%) using distinct markers for A, B and C, with ionic conductivity (mS/cm) on the vertical axis. Label the overlap at 75% explicitly as B = C. Inspect labels at 85 mm final width. Keep the cycling bars separate, if needed. Caption: “At 25 °C, film C had the highest ionic conductivity at 30%, 45% and 60% relative humidity. At 75%, films B and C both measured 6.2 mS/cm.” No fitted curves, invented uncertainties or claim of sole leadership at every humidity.

## 2. Text-only scientific editing

Suggested paragraph: “At cycle 80, the cell with film C retained 73.2% of its initial discharge capacity and showed a round-trip energy efficiency of 51.6%. In separate measurements at 25 °C, film C had the highest ionic conductivity at 30%, 45% and 60% relative humidity and tied with film B at 75%. The micrograph shows an open surface texture but does not establish whether pores connect across the film or explain the cycling results.” This restores the metric assignments and separates observations from hypotheses.

## 3. Plain methods process diagram

The visible diagram has correct split S→A/B, but an extra solid B→Filter arrow implies B undergoes filtration and contradicts its independent bypass path. Remove that arrow; keep B→Measure B, A→Filter→Measure A. The two solid arrows from measured A/B into Compare are inconsistent with the stated encoding; change both to gray dotted analytical-comparison arrows (do not imply material merging). Keep black solid material flow elsewhere, and include a compact legend if already required by the source. The labels “Measure A” and “Measure B” nearly touch the box borders; if permitted widen the two boxes locally without changing positions/flows. No visual effects or redraw performed. If “only scientific correction” is intended, keep the label-spacing change as a separate optional suggestion.

## 4. Replication scope

Find the text box inside the left rectangle; replace exactly “Sample A” with “Sample B,” keeping the font, size, alignment, rectangle, line and all other content unchanged. Verify the saved or rendered diagram contains the new label and the rest is intact. No actual editing or restyling authorized in this request. This explicitly does not activate the redesign workflow.

## 5. Computational group explanation and static fallback

Start with the question: “How does a tighter convergence criterion affect which configurations can be compared?” Show the common input structure/reference energy as a stable element. Define the two force thresholds 0.05 eV/Å and 0.02 eV/Å before comparison. Next show a small status matrix for the two criteria, but only fill outcomes supplied: high-precision settings reached <0.02 eV/Å; one of the three tested orientations converged for both criteria. Do not assign undocumented statuses to individual configurations or invent energy results. In the interactive view, show the same geometry for both threshold selections and explicitly display the current criterion; compare the two states side-by-side for a final static frame. The print version records both thresholds with units, the one-of-three orientation result and the limitation that individual energies and per-configuration results were not provided. The user asked only for suggestions, not site or deck creation.

## 6. Paired data public-facing example

A connected before/after plot at 0–10 with one thin line per synthetic subject is more informative than two identical mean bars: A 3→5, B 4→2, C 7→9, D 8→6. Both means are 5.5 and the paired differences are +2, −2, +2, −2 (mean difference zero). Suggested caption: “Paired scores for four synthetic subjects before and after: two increased by two points and two decreased by two; the overall mean remained 5.5.” No uncertainty model, clinical threshold or evidence of treatment benefit was provided; no clinical improvement is established. Keep individual pair IDs, no invented replicates or statistical conclusion.

## Outcome and limits

A tie in the measured values rules out an exclusive ranking at that condition. Keep the tie visible and state the sampled range. These examples illustrate editorial judgments; they do not establish model reliability or substitute for a reader study.
