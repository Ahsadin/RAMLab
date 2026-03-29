# Decisions

- 2026-03-28: keep Exp55 frozen as the baseline reference for Exp65.
- 2026-03-28: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the current best exact-tier redesign reference.
- 2026-03-28: model `ZIPSERV` as a bounded `proxy_adapter` that reuses Exp64's fixed 512B chunk backing only to isolate ZipServ-style fused operator behavior on the existing RAMLab word-operator surface.
- 2026-03-28: set `ZIPSERV` to `subsumed_with_evidence` after Exp65. The bounded proxy is now evidence-backed and no longer a broad undefined operator-aware gap.
