# Optional explicit plan and comparison record (version 1)

Use this for complex cross-artifact work, repeatable review, or when a human/other tool needs a handoff. The record is a **statement of what was supplied or established**, not a model's substitute for evidence. Human-readable work is fine for short tasks. Never introduce invented values just to populate a schema.

A JSON object can contain:

- `schema_version: 1`
- `mode`: `replicate`, `design`, `review`, or `multi_format`
- `reader_question`: the specific question this output should help its audience answer
- `audience`: a description of relevant background/context
- `constraints`: protected intent such as original style, scientific data, requested artifacts, current editor, unchanged scope or actual dimensions
- `sources`: array of `{id, location, status}`, where `location` is an actual accessible page, dataset, file/section/panel identifier or user-supplied material, and status is `verified`, `provided`, or `unknown`; `verified` means an agent or reader really checked it; `provided` means not independently verified
- `claims`: array of `{id, subject, metric, value, unit, conditions, strength, evidence_ids, scope}`. `value` is optional or null for qualitative claims; a measured scalar can be a string or number. `conditions` must be explicit text or a keyed map; `strength` one of `observed`, `derived`, `inferred`, `hypothesis`, `unknown`. `evidence_ids` refers to source IDs. `scope` states the range/qualification. Use descriptive metric or claim semantics, not a pure unit. Stable IDs must refer to the same claim across revisions, not the same array position. Do not put unrelated background guesses in `claims`.
- `representations`: array of `{id, medium, claim_ids, purpose, priority, evidence_location, editability}`. `medium` could be `figure`, `caption`, `manuscript`, `slide`, `web`, etc.; `priority` primary or supporting, `evidence_location` identifies an actual or planned artifact position. `editability` is a requirement or reported verified property, not proof from this record alone.
- `reviews`: optional entries `{id, status, location, intended_claim_ids, observed_takeaway, evidence, action}`; use status `verified`, `needs_revision`, `not_applicable`, or `unverified`. Observed takeaway can be recorded from an actual reader-style test, not inferred solely from subjective aesthetic scoring.

Example (synthetic facts; not experimental research):

```json
{"schema_version":1,"mode":"design","reader_question":"How do the two metrics differ for sample A?","audience":"lab collaborators","constraints":["preserve measured values and do not add error bars"],"sources":[{"id":"S1","location":"provided synthetic table, row A, columns capacity retention and energy efficiency","status":"provided"}],"claims":[{"id":"C1","subject":"A","metric":"capacity retention","value":"78","unit":"%","conditions":{"cycle":"50","temperature":"25 °C"},"strength":"observed","evidence_ids":["S1"],"scope":"one stated condition"},{"id":"C2","subject":"A","metric":"round-trip energy efficiency","value":"53","unit":"%","conditions":{"cycle":"50","temperature":"25 °C"},"strength":"observed","evidence_ids":["S1"],"scope":"one stated condition"}],"representations":[{"id":"P1","medium":"figure","claim_ids":["C1","C2"],"purpose":"show separate measured metrics with denominators distinguished","priority":"primary","evidence_location":"planned panel A","editability":"editable data marks requested"}]}
```

Use `python scripts/check_communication.py validate plan.json` or `python scripts/check_communication.py compare before.json after.json`. A structural pass establishes only that the reviewed explicit record follows this contract. The checker does not read the underlying scientific artifacts or infer meaning; no privacy-sensitive material is transmitted. In `compare`, distinct claim IDs align across order, and changed protected fields are reported. A change may be scientifically warranted if new evidence/permission explicitly supports it; the checker does not automatically accept or delete it. It differentiates exact content from unknowns and omissions, and compares numeric textual representations conservatively without unit conversion. Use source-specific tools to investigate flagged changes and verify final files independently. Review `status` and permissions before applying an actual edit.
