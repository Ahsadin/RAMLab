# Decisions

- 2026-03-28: keep Exp55 frozen as the baseline reference for Archer comparison work.
- 2026-03-28: keep Exp64 `EXP64_CHUNK_LZ_512` unchanged as the exact-tier redesign reference for Archer comparison work.
- 2026-03-28: model Archer as a bounded `proxy_adapter` with workload-local grouped compression, grouped swap-cache faults, and dirty group recompression instead of a full online mobile-kernel implementation.
- 2026-03-28: `subsumed_with_evidence` the Archer scorecard row with Exp68 evidence. Exp68 built a bounded Archer grouped-page proxy on the unchanged long pools with workload-local correlated groups, adaptive 1/2/4/8-page placement, grouped metadata overhead, handle-plus-vhandle lookup indirection, and whole-group swap-cache faults. Once grouped-page lookup, metadata, dirty group recompression, and full-group materialization costs are charged directly, Exp55 stays non-worse on bytes touched and materialization avoidance, and Exp64 stays non-worse on bytes touched, materialization avoidance, and effective capacity.
