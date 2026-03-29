# Exp71 External Validation Pack V1

## Goal
Run the external validation manifest from a clean rerun environment and check whether the closed literature scorecard can now clear the claim gate.

## Scope
- Keep `Exp55`, `Exp64_CHUNK_LZ_512`, `Exp69_ADAPTIVE_CHUNK_1K_4K_T36`, and `Exp70_STAGED_CHUNK_ARCHIVE_2K` frozen.
- Do not reopen scorecard-gap work.
- Record both the accepted clean rerun and any setup mistakes that would make a rerun non-defensible.

## How To Run
1. Create a detached clean worktree at the current validation checkpoint.
2. Run the manifest commands from `projects/literature_supersession_v1/00_admin/external_validation_manifest_v1.json`.
3. Save logs, environment notes, reproduced-file hashes, and the reviewer-note template under `results/exp71_external_validation_pack_v1/`.
4. Update the claim gate only if the manifest requirements are honestly satisfied.
5. Treat this as local reproducibility evidence, not as a broad outside audit.

## Metrics
- command pass/fail
- clean-worktree start and end status
- reproduced-file hash match
- tolerance-rule pass/fail
- outside-review-note presence

## Failure Modes
- any manifest command fails
- expected files do not reproduce
- tolerance rules do not pass
- rerun does not start from a clean detached worktree
- outside reviewer note is still missing

## Exit Criteria
- local clean rerun either passes or fails with saved evidence
- manifest summary and blocker report are written
- claim gate is updated honestly
