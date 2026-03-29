# Results Release Policy

## Goal
Keep the public release snapshot honest: accepted evidence stays tracked, while fresh machine-local reruns stay separate and do not drift into the intended release state by accident.

## Canonical tracked evidence
- `results/exp01_baselines/` is the accepted baseline snapshot for the public release.
- `results/exp70_baryon_system_program_v1/` is the accepted staged-memory closure snapshot used by the current paper-facing claims.
- `results/demo_validation_v1/frozen/` is the accepted replay-artifact set for the public demo.
- `results/hotset_service_v1/mini/` keeps the prepared mini dataset, manifests, traces, and the accepted outsider-runnable proof run in `results/hotset_service_v1/mini/benchmarks/20260328T212250Z/`.
- `results/release_large_artifact_manifest.json` records the large controller decision-log artifacts that are kept in `.csv.gz` form for the GitHub release snapshot. Run `gunzip <file>.csv.gz` to recreate the original CSV bytes locally.

## Local-only reruns
- `results/demo_validation_v1/runtime/` is for machine-local demo reruns. It is not part of the accepted public snapshot.
- Fresh timestamped folders under `results/hotset_service_v1/<tier>/benchmarks/` are local reruns. New rerun folders are not part of the accepted public snapshot.

## Update rule
- Do not replace tracked result files as part of an ordinary local rerun.
- If canonical evidence is intentionally refreshed, update the related project README, decisions, and changelog in the same change so the new snapshot stays explainable.
- If a page, trace, or benchmark rerun is only for local checking, keep it in the local-only paths above and leave the canonical tracked evidence untouched.
- If a tracked artifact would exceed GitHub's file-size limits, keep the exact bytes in a compressed tracked form such as `.csv.gz` and update `results/release_large_artifact_manifest.json` in the same change.
