# Decisions

- 2026-03-28: keep Exp55 frozen as the baseline reference for Exp70.
- 2026-03-28: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference for Exp70.
- 2026-03-28: keep Exp69 `EXP69_ADAPTIVE_CHUNK_1K_4K_T36` unchanged as the operator-aware narrowing reference for Exp70.
- 2026-03-28: select `EXP70_STAGED_CHUNK_ARCHIVE_2K` as the main system-program candidate because it adds a larger two-tier exact chunk archive instead of another local chunk-threshold tweak.
- 2026-03-28: set `BARYON` to `subsumed_with_evidence` after Exp70.
