---
name: scientific-communication
description: Plan, improve or critically review how scientific evidence is communicated in research figures, data visualizations, manuscripts, graphical abstracts, academic slides and explanatory web content. Use for scientific storytelling, human-readable research design, evidence-to-claim alignment, figure-caption-text emphasis, author-style preservation or reducing formulaic AI-like presentation. Not a plotting, document-formatting, data-processing or experimental-analysis engine; use the user's chosen tools for those operations.
---

# Scientific communication

Improve what a reader understands, not whether a deliverable looks like a particular template. Keep the scientific content, original data, uncertainty, author intent and editability requirements intact. A plain diagram can be exactly right; sophisticated effects are useful only when they communicate something or reproduce the requested source. Do not pursue AI-detector scores, disguise authorship, add unsupported claims or equate file format with journal compliance.

## Choose the work

- **Replicate or edit a supplied artifact:** follow its actual visual/linguistic style and user's edit scope. Do not redesign or apply this skill's optional suggestions unless asked. Inspect the output and report what could not be faithfully reproduced.
- **Design or improve expression:** establish the intended reader, medium, question, claim and available evidence before selecting the representation. Separate fact, interpretation and hypothesis; make the evidence boundary apparent. Choose a reading order and visual hierarchy from those facts, not from a universal layout.
- **Review:** read the intended claim and source evidence, then examine the actual delivered figure/text separately. Report what a reader is likely to take away versus the intended claim, the concrete location of any mismatch, and a minimal corrective option. Distinguish an independently verified fact from a design judgment or unresolved question.
- **Multi-format:** maintain the same scientific identities, definitions and evidence across paper, SI, slides and web. Adapt organization and detail to the audience and medium; preserve a readable static fallback when useful.

For a clear, local wording fix, return the edit directly. For substantial work, keep a short record of the question, claims, evidence, conditions, units, claim strength, representation and checks. To create or fix a structured handoff, use the [record contract](references/contract.md). Only for **before/after JSON records following that contract** (not a wording proposal and its decision), run `python "<skill-dir>/scripts/check_communication.py" compare before.json after.json` first (`<skill-dir>` is the directory containing this SKILL.md, not the manuscript directory); consult the [comparison notes](references/compare-records.md) only for unclear results. This checks explicit records, not the artifacts or scientific truth.

## Select the relevant reference

- To carry an author's exact wording decision across revisions, recheck a [named SVG caption and selected cells](references/caption-revision.md) or a [bookmarked plain Word paragraph](references/word-bookmark-revision.md) against the actual files. For several decisions on one manuscript, use the same guide’s read-only batch check. A fresh preview is not an edit.
- Figure/plot/TOC/diagram layout, emphasis and reader testing: [visual-design.md](references/visual-design.md).
- For conflicting written keys in one figure, compare the author’s source, delivered caption and optional SVG text layer using [figure-key-review.md](references/figure-key-review.md); inspect the render before inferring what marks actually convey.
- For several kinds of checks across manuscript/SI/reply/figure materials, start with the selective [packet review](references/packet-review.md) and inspect the source locations it flags; scientific adequacy and layout need separate review.
- For a point-by-point reviewer response and revised manuscript/SI, [verify the quoted revisions against the actual files](references/reviewer-response.md); check each requested change separately.
- Manuscript, caption, scientific fact/quantity protection, author style: [writing-and-evidence.md](references/writing-and-evidence.md).
- For a single cohort, interval, condition-specific metric or direct-copy CSV observation, skip the packet and [compare the selected quantitative evidence](references/quantitative-pairs.md); bind it to the intended population and condition, not just the number.
- For a whole manuscript’s reader question and argument, [build a source-pinned reverse outline and preview a reader path](references/storyline.md).
- For explicit figure/table cross-references in manuscript/SI/caption files, use [manuscript-anchors.md](references/manuscript-anchors.md); article facts and layout still need separate inspection.
- Slides, live explanations, accessible static fallback and cross-media relationships: [cross-format.md](references/cross-format.md).
- Source studies, implementation ideas and their limits: [research-basis.md](references/research-basis.md). Read it when a proposed rule is disputed or a design trade-off needs justification; do not load the whole research corpus for each request.

Planning and review need no editor. Work from the actual data in the user's chosen editor when execution is requested; a review alone does not authorize an edit. Never invent data, curve points, uncertainty or hidden geometry.

## Close the loop

For a finished artifact, inspect the actual result at intended reading size/state. Compare against the original evidence and the user's explicit constraints; check definitions, numeric associations, units, citations, relationships, and the meaning of visual encodings. If something is unavailable, say exactly which claim or visual judgment is not verified. For higher-stakes design decisions, use an independent reader-style review of the artifact without presupposing the intended conclusion, and treat automated checks as engineering evidence, not human comprehension experiments. Repair the smallest actual problem and inspect the updated result. For submissions, check the target publisher's current policy and disclose assistance as required; the expression workflow does not replace publication compliance.
