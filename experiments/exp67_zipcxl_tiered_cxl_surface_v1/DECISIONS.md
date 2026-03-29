# Decisions

- 2026-03-28: keep Exp55 frozen as the baseline reference for Exp67.
- 2026-03-28: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference for Exp67.
- 2026-03-28: model `ZIPCXL` as a bounded `proxy_adapter` with a local raw block cache, adaptive 1KB versus 4KB remote block sizing, mapping-table caching, and whole-page dirty writeback fallback.
- 2026-03-28: set `ZIPCXL` to `open_gap` after Exp67. The row is now evidence-backed and no longer a broad undefined operator-aware gap.
