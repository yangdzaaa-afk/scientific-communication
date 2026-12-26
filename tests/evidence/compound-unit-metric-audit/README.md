# Compound unit strings are not measurement identities

An independent reviewer of explicit synthetic communication records reproduced six false passes: a unit-only metric `mA cm⁻²`, `mA/cm²`, `µmol h⁻¹`, `μmol·h^−1`, `mmol g⁻¹ h⁻¹` or `V vs RHE` was accepted as if a quantity had been named. Two explicit source quantity identifiers, `S` and `G` with separately declared units, were incorrectly rejected because case was flattened.

The candidate recognizes a bounded set of complete conventional unit expressions and reference scales, not arbitrary scientific syntax or dimension equivalence. It leaves named quantities, source-defined ratios, recognized scientific acronyms, unknown and qualitative declarations intact. It does not rewrite author labels, infer units from prose, or certify scientific meaning.

The [reproducible trial](reproducible-trial.zip) contains 20 exact synthetic records, their before/after CLI receipts, the probe and regression evidence. SHA-256: 6ffd4279de878409e7d34c8192fa8ffe68b7fdf9131028d51d2c4072446d0588. Maintainer independently replayed 40 actual commands against old/candidate scripts, verified both summaries exactly, and confirmed 17 structural tests pass. All records are synthetic; no new runtime dependencies.
