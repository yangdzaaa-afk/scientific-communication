# Denominator review status: synthetic ecology poster

The independent evaluator and maintainer reproduced the actual checker CLI on baseline 1f1d832 and its proposed correction. The source records 36 passes, 4 recorders and 12 valid recorder-nights. The figure text "3 passes per recorder" is inconsistent with the source rate of 3 passes per valid recorder-night; the claim ledger itself correctly records the latter.

Commands from repository root:
`python scientific-communication/scripts/check_communication.py validate tests/evidence/recorder-review/open.json`
and
`python scientific-communication/scripts/check_communication.py compare tests/evidence/recorder-review/neutral.json tests/evidence/recorder-review/open.json`.

Before: both exit 0; structurally_valid / no_protected_differences. After: both exit 2, review_required, open_review_issue at reviews/D; zero protected data and representation differences. Verified and not_applicable controls pass, and explicitly unverified remains open. All 13 tests passed on the candidate. These structured records and text labels are synthetic; the checker does not independently inspect a poster image or establish source truth.
