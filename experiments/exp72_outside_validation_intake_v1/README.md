# Exp72 Outside Validation Intake V1

## Goal
Ingest one outside Windows rerun note, verify it against the saved Exp71 local validation pack, and move the claim gate only if that rerun truly matches.

## Scope
- Keep `Exp55`, `Exp64_CHUNK_LZ_512`, `Exp69_ADAPTIVE_CHUNK_1K_4K_T36`, and `Exp70_STAGED_CHUNK_ARCHIVE_2K` frozen.
- Do not reopen scorecard-gap work.
- Record the outside rerun note and the Windows environment fix notes as validation evidence.
- Treat the result as one matching outside rerun, not as a broad independent audit.

## How To Run
1. Read the saved Exp71 local validation pack under `results/exp71_external_validation_pack_v1/`.
2. Import the outside reviewer note and any outside-machine environment notes under `results/exp72_outside_validation_intake_v1/`.
3. Update the scorecard and claim gate only if the outside note says `MATCHED`.
4. Keep any mismatch as a blocker instead of changing closed comparator rows.

## Metrics
- outside rerun result
- local validation pack status
- claim gate allowed or blocked
- reproduced-file hash agreement

## Failure Modes
- outside note says `PARTIAL` or `MISMATCHED`
- outside note is missing required fields
- outside note contradicts the saved Exp71 local validation pack
- repo still depends on unfixed platform-specific behavior

## Exit Criteria
- outside note is saved in the repo
- claim gate is updated honestly
- project docs record that one outside rerun matched or failed
