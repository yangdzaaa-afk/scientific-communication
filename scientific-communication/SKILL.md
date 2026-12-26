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

For substantial tasks, make an explicit short record of the reader question, primary and supporting claims, source locations, conditions, units and strength of each claim, chosen representation and verification plan. You can use the lightweight [plan and review contract](references/contract.md) when the record needs handoff, machine-checking or repeatable revisions; do not force JSON on casual questions. The optional `scripts/check_communication.py` checks that explicit records agree and identifies incomplete evidence. It does **not** extract or verify claims from arbitrary documents, judge visual quality, or certify scientific correctness.

## Select the relevant reference

- Figure/plot/TOC/diagram layout, emphasis and reader testing: [visual-design.md](references/visual-design.md).
- Manuscript, caption, scientific fact/quantity protection, author style: [writing-and-evidence.md](references/writing-and-evidence.md).
- Slides, live explanations, accessible static fallback and cross-media relationships: [cross-format.md](references/cross-format.md).
- Source studies, implementation ideas and their limits: [research-basis.md](references/research-basis.md). Read it when a proposed rule is disputed or a design trade-off needs justification; do not load the whole research corpus for each request.

When executing, use the user's actual data and available editor or drawing tool. A design plan can be handed to PowerPoint, Origin, Word or any appropriate renderer; this skill works without them and does not issue an edit merely because a review suggests one. Never fabricate data, curve points, uncertainty or hidden geometry to satisfy a design.

## Close the loop

For a finished artifact, inspect the actual result at intended reading size/state. Compare against the original evidence and the user's explicit constraints; check definitions, numeric associations, units, citations, relationships, and the meaning of visual encodings. If something is unavailable, say exactly which claim or visual judgment is not verified. For higher-stakes design decisions, use an independent reader-style review of the artifact without presupposing the intended conclusion, and treat automated checks as engineering evidence, not human comprehension experiments. Repair the smallest actual problem and inspect the updated result. For submissions, check the target publisher's current policy and disclose assistance as required; the expression workflow does not replace publication compliance.
