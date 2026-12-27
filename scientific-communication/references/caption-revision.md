# Rechecking one caption proposal on a later revision

Use this optional, read-only workflow when an author wants a caption edit carried across revisions of an **existing SVG figure and CSV worksheet that have stable IDs**. Ordinary single edits and declaration-only record comparisons do not need it. Don't invent IDs on someone else's artwork or quietly substitute a hand-built transcription for the original. For a bookmarked DOCX paragraph use [the Word binding](word-bookmark-revision.md); for other formats or uncertain IDs, inspect the originals in the chosen editor and report the remaining uncertainty.

The SVG needs a named root, a unique panel `<g id="…">` and a unique, direct `<text id="…">` child containing plain text (not outlined glyphs or nested spans). The UTF-8 CSV needs `worksheet_id,measurement_id,figure_id,panel_id` and the **actual columns on which the change depends**. Select one unique measurement row; its figure and panel IDs must match the SVG. A panel letter, filename, row number or identical words are not an identity. Use persistent IDs that are not recycled between objects or projects.

## One invented example

From the directory with the actual materials, replace `<skill-dir>` below with the directory containing SKILL.md. Use **new output filenames** distinct from all inputs (shell redirection can overwrite files). The program prints JSON to stdout; it never edits figures, worksheets or an author ledger.

```sh
tool="<skill-dir>/scripts/review_caption_revision.py"
python "$tool" propose --figure figure.svg --worksheet windows.csv \
  --panel panel-Q7 --caption capture-note --row run-w3 \
  --field start --field end --field unit \
  --replacement "Shaded bar: photometer acquisition from 12 to 19 s." > proposal.json
# Inspect the proposal, its exact starting text and selected source cells.
# Only after the author selects this specific wording and scope:
python "$tool" decide accept proposal.json > decision.json
python "$tool" recheck proposal.json decision.json --figure revised.svg --worksheet current.csv
```

Use `defer` or `decline` instead of `accept` for those explicit choices. No default acceptance. Keep the exact proposal alongside its decision: the proposal fingerprint includes the starting file hashes, logical bindings, selected cell values and replacement text. A different proposal (even for the same figure) needs its own disposition. These plain records track choices; they do not authenticate a person or resist intentional alteration.

- **`fresh_preview`:** the program actually reopened the submitted file pair, resolved the unique bindings and checked the original caption and selected cells. A copy edit elsewhere can change the whole-file SHA-256 without breaking these preconditions. This is a current, scoped before/after preview, **not an application or permission to change other text**.
- **`quiet_deferred` / `quiet_declined`:** the old decision still fits the checked scope. Don't apply it or ask again. If a named dependency changed, expect `needs_review` instead; don't silently reapprove or treat that status as a new edit request.
- **`needs_review` / `invalid_input` (exit 2):** stop. The current target or source is missing, ambiguous or different, or the proposal/decision is invalid. Inspect the originals before preparing a new proposal. A matching caption elsewhere does not repair a failed binding.
- If an accepted replacement is already present at the exact binding and its selected sources still match, `recheck` returns `replacement_text_matches_selected_scope`: no edit, repeat approval or second check is needed. To specifically require the replacement (the original wording must not pass), run `python "$tool" verify-text proposal.json decision.json --figure edited.svg --worksheet current.csv`. Success means the exact replacement and selected cell strings were observed at the named bindings on the two reported revisions. It does not prove how the text got there or certify any other part of the figure.

A saved receipt describes only its `checked_sha256` file pair and stated check. Open the current pair again for a later revision. The program does not inspect plotted values, layout, visibility, source truth, measurement units not selected as fields, other panel captions, rendered pixels, or reader comprehension. Stable IDs are author-maintained, not inferred; if a panel is replaced while **all identifiers and checked contents are deliberately reused**, no such check can distinguish it. If an omitted context field, geometry or mark changes the meaning, do not rely on this preview alone. Add the relevant worksheet fields to a new proposal or inspect the artwork and evidence separately.

### When the same figure is also placed in a manuscript

An approved SVG caption and an approved [Word paragraph](word-bookmark-revision.md) can both pass while the manuscript still displays an **older export**. On the delivery version, identify the actual picture occurrence beside the intended caption and check what it displays against the reviewed export. Matching the companion filename is not enough. For an unmodified raster, compare the bytes of the image actually referenced there; if the editor resampled, cropped, or transformed it, inspect the delivered rendering as well. A checked CSV row likewise does not verify its separately pasted SI table: reopen the named table and compare the selected observation key, column values and units.

If only the placed copy is stale, leave the accepted wording and unchanged source data alone. Use the chosen editor on a new copy, scoped to that one occurrence (other figures may share the same image); reopen it and check the unchanged frame, caption and other objects. If an actual selected measurement changed instead, bring that dependency back for review rather than reusing the old approval.
