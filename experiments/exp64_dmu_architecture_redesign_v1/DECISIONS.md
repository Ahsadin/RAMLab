# Decisions

- 2026-03-27: keep Exp55 frozen as the baseline reference for all Exp64 comparisons.
- 2026-03-27: keep Exp63 repeated+tokenizable dict-tile rescue as the carried-forward best DMU-narrowing pass, not the baseline replacement.
- 2026-03-27: select `EXP64_CHUNK_LZ_512` as the main Exp64 redesign because the broader chunk-local exact LZ architecture improves effective capacity on all unchanged long pools over Exp63 while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations.
- 2026-03-27: close `DMU` as `subsumed_with_evidence` after Exp64 because the selected chunk-local exact architecture removes the remaining DMU crossover on the unchanged long pools without drifting toward DMU-like movement or materialization costs.
