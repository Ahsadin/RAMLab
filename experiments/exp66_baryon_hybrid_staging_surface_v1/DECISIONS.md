# Decisions

- 2026-03-28: keep Exp55 frozen as the baseline reference for Exp66.
- 2026-03-28: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference for Exp66.
- 2026-03-28: model `BARYON` as a bounded `proxy_adapter` with two-level stage/commit placement, compression-aware 256B slot grouping, selective commit, slow bypasses, and committed overflow fallback.
- 2026-03-28: set `BARYON` to `open_gap` after Exp66. The row is now evidence-backed and no longer a broad undefined operator-aware gap.
