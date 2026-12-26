# Did a checked manuscript caption also verify the slide?

This is a synthetic communication-record test against the published source tree b46b35f0ac8ea8cdc47dec3766021f7dcd3df8fa (upstream 24f78c9), not an experimental study or a claim that an editor saw the slide. In caliper.csv the same felt coupon is 2.4 mm unloaded and 1.8 mm under 5 kPa. The main document correctly prints both values. The draft slide instead prints 1.8 mm for the unloaded state; the separate corrected slide restores 2.4 mm. The script itself created these ordinary DOCX/PPTX files, then read their saved Word/slide XML and compared the actual caption text against the source. None of these files belongs to a person.

Consider a ledger with accurate claim and representation records and a verified receipt that explicitly cites the saved **Word** caption. When the target recorded for that same verification is changed to the **slide** or to a different claim while its evidence still refers to the old Word check, both records validate individually. The baseline compare returned zero with no indication that the verification had moved. It was not wrong about the unchanged scientific ledger; the actual risk is that a reviewer accepts a carried-over attestation for a different output. Reopening the draft slide independently demonstrates why the distinction matters; the checker itself never opens that slide.

The candidate compares explicitly declared verified receipts separately by ID and records their location, intended claim IDs and evidence. A previously cited evidence text now claimed to verify a location or claim beyond its recorded previous coverage requests a recheck. Prior checks citing one report at the same location can cover a union of claims. No new source field, parser, artifact extraction or required review procedure is introduced. A separately documented check of the correct slide passes; changing a receipt does not automatically prove that someone performed it. Reworded, entirely new or omitted evidence cannot be authenticated by a JSON comparison; the original files remain authoritative.

| Actual CLI case | Before | After |
|---|---|---|
| Verified Word evidence reused at draft slide; same receipt rebound to different claim | No protected differences, rc 0 | Recheck the new target, rc 2; no scientific or representation difference |
| Verified status with blank evidence | Invalid, rc 2 | Unchanged |
| Actual corrected slide checked and new evidence supplied | rc 0 | rc 0; verification change recorded without a stale flag |
| New evidence for same target | rc 0 | rc 0; verification change recorded separately |
| Optional verified receipt dropped or explicitly retired | rc 0 | rc 0; withdrawal surfaced, not a claim change or present attestation |
| Optional not-applicable note dropped; list reordered; editorial action wording adjusted; identical source | rc 0 | rc 0; no verification delta |
| Explicit unresolved caption mismatch | Review required, rc 2 | Unchanged |

Replay: run `python probe.py /path/to/old/check_communication.py NEW_BEFORE` and the same for the candidate into `NEW_AFTER` (directories must not exist). python-docx and python-pptx are used by this test script for creating the synthetic files when absent; the checker has no new dependencies. `python verify_receipts.py` instead verifies the shipped receipts and sources using only the Python standard library. The candidate's 19 original-plus-regression unit tests passed; these do not grade the actual manuscript or claim scientific correctness.

The full [reproducible trial](reproducible-trial.zip) includes the synthetic source CSV, actual native Word and PPT files, the earlier and revised record inputs, before/after CLI logs, checks and replay script. SHA-256 33dc4fd4e8e0b0b7503daed93ad56f8082f58e90dc0de3ec9a0934980787a65b. Maintainer independently replayed 24 actual compare operations, verified identical archived summaries and reran all 19 unit tests.
