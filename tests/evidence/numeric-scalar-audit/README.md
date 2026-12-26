# Whole numeric scalars: actual CLI audit

Base: scientific-communication 07f94f6 (tree de3a073572f3a9f89e05e62a2d821ad221b707d6). These are explicitly structured synthetic records from an electrode reading and an optical frequency-ratio table; they are not experimental observations. Baseline and candidate commands were executed against identical UTF-8 JSON contents. True numeric values, author glyphs and their requested factual comparison are distinct: the original source files are never rewritten.

| CLI behavior | Baseline | Candidate |
|---|---|---|
| Quoted typographic −0.60 without unit | exit 0, structurally_valid | exit 2, invalid_record / missing_unit |
| ASCII − written as "-" and ordinary E notation without units | exit 2 | exit 2 |
| Measured −0.60 vs -6.0E-1, or −6.0E−1, with same units | reports change | equal mathematical scalars |
| Measured −0.60 vs −0.61 | reports change | reports change |
| Unquoted frequency ratios 1.00000000000000002 and 1.00000000000000003 | exit 0, no_protected_differences (both rounded to binary64 1.0) | exit 2, review_required, both exact numeric endpoints in change receipt |
| Precise unquoted ratio vs equivalent quoted ratio with trailing zero | reports change | unchanged |
| Qualitative wording and a distinct qualitative edit | valid, and flags changed wording | same behavior |

Only a whole signed decimal literal or ordinary E/e exponent is recognized as numeric, including the U+2212 minus in a numeric string. This is not a general scientific expression/uncertainty parser. It does not parse ranges, approximations or units from prose, does not convert units, does not define scientific equivalence or significant-figure policy, and does not change the original glyphs. JSON decimals are read before float rounding; human-facing receipts use regular numbers if they round-trip and otherwise exact decimal text. No third-party dependency, new required field or behavioral change to optional record use.

Run `python probe.py path/to/baseline/check_communication.py new-before` and the same command against candidate with a fresh output folder. `before/` and `after/` each contain exact input JSON, full returned stdout for all 11 actual commands and summary. The changed inputs have identical source IDs and locations. `python -m unittest discover -s tests -v` in the candidate gave 15 passes; includes ordinary unchanged numeric, qualitative and exact decimal CLI controls. Actual malformed or ambiguous prose is outside the claimed boundary.

The ZIP contains the original before/after inputs and outputs and the replay helper. SHA-256: 8bfefb93cbe93d60179abfd50f0cd4c238ed4d8c9d94ee27fdb0f24acd1a27e6. The maintainer independently replayed all 11 operations against both the old and candidate script; all 22 summaries matched the archived results. All 15 unit tests passed again.
