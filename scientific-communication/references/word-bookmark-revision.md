# Carry one Word wording decision across revisions

Use this read-only option **only if the actual manuscript already has a suitable stable bookmark** and the author wants to revisit a specific wording proposal. A figure number, paragraph ordinal, repeated quote or heading is not a fallback identity. For an ordinary one-off edit, work directly in the chosen editor. Do not add a bookmark, change XML or invent IDs to obtain a passing check.

The program opens a conventional transitional DOCX package (≤16 MiB). It binds one case-unambiguous, author-named bookmark in the **main document part** to its unique direct body paragraph. The full plain paragraph text must be inside the bookmark; adjacent unformatted text runs may split or merge. It reads Word’s existing [document ID](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-docx/517c3985-4366-449b-99ac-352a76092fea) and [paragraph ID](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-docx/a0e7d2e2-2246-44c6-96e8-1cf009823615) (`w14:docId`, `w14:paraId`); both must remain stable. The numeric bookmark start/end ID must pair uniquely **in each revision** but is not the durable object identity.

## Run on the actual files

Use new output filenames distinct from all inputs. Here the worksheet already has `worksheet_id,measurement_id,document_id,bookmark,start_s,end_s` columns; the row's document ID (eight uppercase hexadecimal characters) and exact bookmark name must match the DOCX. Select the actual dependencies, including units or conditions when material.

```sh
tool="<skill-dir>/scripts/review_caption_revision.py"
python "$tool" propose --manuscript draft.docx --bookmark DoorDwell \
  --worksheet door.csv --row cycle-l --field start_s --field end_s \
  --replacement "Table 2. The door remained open from 4 to 11 s." > proposal.json
# Only after the author accepts this exact proposal (alternatives: defer or decline):
python "$tool" decide accept proposal.json > decision.json
python "$tool" recheck proposal.json decision.json --manuscript revised.docx --worksheet current.csv
# Only after an edit by the author or a separately authorized editor:
python "$tool" verify-text proposal.json decision.json --manuscript edited.docx --worksheet current.csv
```

For **wording only**, omit `--worksheet`, `--row` and all `--field` options throughout. The receipt then explicitly checks no worksheet. Never downgrade an evidence-dependent proposal to text-only to obtain a preview. When no suitable explicit data binding exists, check the source separately.

Unrelated copy or a moved paragraph with the same bound IDs, original text, style ID and selected cells can produce a fresh preview on the new file hash; it is **not an edit**. Unchanged deferred/declined choices need no repeat prompt. A changed printed number in the bound text, changed paragraph/document identity, changed selected cell, duplicate binding or unsupported native structure requires review, not automatic reapplication. The separate `verify-text` readback checks the actual replacement on those specific bytes, not who made the edit.

**Boundaries.** This reads native XML text, not a Word screenshot or field engine. It refuses a partial-range bookmark; fields (including a preceding open field); direct rich text, links or tracked changes; direct numbering and recognized style-derived numbering; tables, content controls, text boxes and non-body stories as targets. The allowed paragraph properties are intentionally narrow: no properties, or a paragraph style. No inference of list/SEQ values, REF behavior, surrounding narrative meaning, calculated values, appearance or scientific validity. An editor may regenerate an ID or split/reformat the bookmark so it no longer qualifies; inspect that revision rather than recovering by text search. Deliberately cloning/reusing the document ID, paragraph ID, bookmark and all checked contents is indistinguishable within this scope.
