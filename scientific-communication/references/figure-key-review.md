# Check what a figure key actually means

Use this when a reader asks whether arrows, symbols or line types mean the same thing in a figure and its caption. This is not a requirement that every mark must have a caption sentence. A familiar mark, a key already present in the figure or a journal convention may need no change.

**Start with the two actual excerpts.** Record the author-approved source location (e.g. Methods under “Readout”, last paragraph; legend on the source proof) and the caption location. Do not infer meanings from the appearance of a mark. For an obvious single edit, simply quote the affected local clause and propose the correction. Do not ask the user to build a ledger or generate an artificial before/after record.

For multiple explicitly stated bindings, short verbatim excerpts for **one figure at a time** can be compared without reformatting them into JSON:

```sh
python "<skill-dir>/scripts/check_figure_key.py" --source source-excerpt.txt --caption delivered-caption.txt
# If available, also check an actual SVG with written legend definitions:
python "<skill-dir>/scripts/check_figure_key.py" --source source-excerpt.txt --caption delivered-caption.txt --legend-svg figure.svg
```

A figure name is not a mark meaning. For example, “Supplementary Figure 3” and “Fig. S3” name the same supplementary figure, not main Figure 3. An unnumbered author key can still be used, but matching symbol definitions cannot reconcile a caption and written SVG label that identify different figures. Check which file or heading is current; do not renumber from the tool output alone.

Read each finding's source and caption **quotes, panel scope and line number**. If `--legend-svg` is supplied, `written_legend` is a separate comparison to the **same author source**, not a circular caption-vs-caption comparison. Its text indices map to SVG text element IDs when present. If the reading needed is geometric or perceptual, look at the actual rendered figure. A text match does not establish correct mark placement, style, visible contrast, causal arrows or human understanding.

- The optional checker recognizes explicit English/Chinese sentences such as “(a) Filled triangles denote the inlet; open triangles denote the outlet”, “(b) Dashed arrows represent a proposed path” and “（a）空心圆点表示进口；实心圆点表示出口”. Each line starts unscoped; a supported panel prefix applies to the rest of **that line** unless another explicitly scoped clause follows. “For all panels” is explicit figure-wide scope. Needing a human to resolve “(a–c)”, “respectively” or a multi-line section is better than silently flattening it.
- `assigned_another_key_meaning`: the candidate explicitly assigns a different mark's exact source meaning in the same applicable scope. Inspect the actual labels and correct the smallest clause. `wording_needs_review` is not a scientific error: a synonym, differently worded hypothesis, changed chemical identity or real mistake all require a reader. Meanings are not translated or lowercased. Keep the actual reference in a comparative key: “displacement vs. unloaded rim” and “displacement vs. loaded rim” are different written meanings even when both panels reuse the same mark. A dangling “vs.” has no stated reference; do not fill it from another panel.
- `definition_not_found` means no matching **explicit text** was extracted; it is not a journal violation or proof that a real reader lacked a key. `scope_unresolved`, `ambiguous_binding`, `caption_binding_unverified` and `unparsed` preserve uncertainty. Use these to locate the original material, not to invent the answer. No definitions in either excerpt does not count as a pass.
- The script is deliberately narrow. It does not read chart marks, arrow directions, screenshots, images, PDF pixels, arbitrary paraphrases, nested SVG spans, CSS, external references, named samples as panel IDs, or visual relationships. Open/plain SVG text layers can also disagree with what renders. A style/conditional-use limitation forces review. For ordinary narrative figures, use the reader protocol rather than rewriting the user's prose to suit a parser.
- A clean receipt says **explicit bindings match**, not “figure approved.” Exit 0 indicates that narrow match, 1 calls for review, 2 means an input could not be read safely. The tool writes only to stdout/stderr, never to the supplied files.

**Example reader answer.** If panel a uses an asterisk for adsorbed species and panel b uses it to mark excluded observations, a single unscoped “Asterisks denote adsorbed species” is ambiguous. Ask whether the source defines both. If it does, keep the distinct definitions local; if it doesn't, say which panel's meaning remains unknown. Do not presume that * means significance, adsorption or anything else across panels.
