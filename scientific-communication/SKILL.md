---
name: scientific-communication
description: Draft and edit scientific prose in English or Chinese (起草、轻润色、整段重写), and review communication in manuscripts, SI, figures, abstracts, research slides and web content. Use for reviewer responses checked against Results/manuscript/SI (审稿回复、正文与 SI 证据核对), evidence-to-claim and figure-caption-text alignment, author voice, scientific storytelling and readable design. Not a plotting, document-formatting, raw-data processing or experimental-analysis engine; use the chosen tools for those tasks.
---

# Scientific communication

Improve what a reader understands, not whether a deliverable looks like a particular template. Keep the scientific content, original data, uncertainty, author intent and editability requirements intact. A plain diagram can be exactly right; sophisticated effects are useful only when they communicate something or reproduce the requested source. Do not pursue AI-detector scores, disguise authorship, add unsupported claims or equate file format with journal compliance.

## Choose the work

**Reviewer response and evidence:** when asked whether a proposed reply is supported by Results, Methods, manuscript or SI, separate each requested change, the proposed claim and the supplied evidence. For a small inline case, answer directly using the evidence already supplied; no file creation or tool is needed. Never say a revision, additional experiment or extended observation was completed unless the source establishes it. If revised files or multiple reviewer items are involved, use [the actual-file check](references/reviewer-response.md) instead of trusting the reply's claim.

- **Replicate or edit a supplied artifact:** follow its actual visual/linguistic style and user's edit scope. Do not redesign or apply this skill's optional suggestions unless asked. Inspect the output and report what could not be faithfully reproduced.
- **Write or revise prose:** give the author a usable passage, not just comments. For a light edit, keep the route through the evidence and repair the specific ambiguity; when reordering is allowed, lead with the comparison the reader needs next. For a new draft, build from the supplied facts. See [paragraph choices](references/writing-and-evidence.md) for a worked contrast. When native Word revisions are requested and the separate companion toolkit is available, its [optional Word editing guide](https://github.com/yangdzaaa-afk/scientific-ppt-illustration/blob/413c20e46965a8c600f01b2d184e9238a5f103a8/scientific-ppt-illustration/references/tracked-edits.md) explains how to keep changes individually reversible; otherwise use the chosen document editor.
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
- For [one reported quantity in two sources](references/quantitative-pairs.md), compare the same cohort, interval, condition-specific metric or direct-copy CSV cell. Deriving a result from one raw series? Read its data and definition directly.
- For the argument across a manuscript and its supporting information, [build a source-pinned reverse outline and preview a reader path](references/storyline.md).
- For explicit figure/table cross-references in manuscript/SI/caption files, use [manuscript-anchors.md](references/manuscript-anchors.md); article facts and layout still need separate inspection.
- Slides, live explanations, accessible static fallback and cross-media relationships: [cross-format.md](references/cross-format.md).
- Source studies, implementation ideas and their limits: [research-basis.md](references/research-basis.md). Read it when a proposed rule is disputed or a design trade-off needs justification; do not load the whole research corpus for each request.

Planning and review need no editor. Work from the actual data in the user's chosen editor when execution is requested; a review alone does not authorize an edit. Never invent data, curve points, uncertainty or hidden geometry.

## Close the loop

For a finished artifact, inspect the actual result at intended reading size/state. Compare against the original evidence and the user's explicit constraints; check definitions, numeric associations, units, citations, relationships, and the meaning of visual encodings. If something is unavailable, say exactly which claim or visual judgment is not verified. For higher-stakes design decisions, use an independent reader-style review of the artifact without presupposing the intended conclusion, and treat automated checks as engineering evidence, not human comprehension experiments. Repair the smallest actual problem and inspect the updated result. For a journal-specific abstract, caption or other selected part, [match the exact journal, article type and stage](references/writing-and-evidence.md#journal-policy). Check current policy and disclose assistance as required; a local edit is not submission clearance.
