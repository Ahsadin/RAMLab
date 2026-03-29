# Decisions

- 2026-03-27: Keep the Exp44 deployment model, taxonomy, selector routing, and page families fixed.
- 2026-03-27: Keep Exp44 direct backing updates unchanged for writes.
- 2026-03-27: Change only the compressed-backing read path by adding Tier B fused decode+op for `point read word` and `equality first match`.
- 2026-03-27: Keep the unchanged Exp30 long pools as the first comparison line.
- 2026-03-27: Keep `TIER_B_FUSED_DECODE_OP_V1` as the next read-side baseline on top of `BACKING_DIRECT_UPDATE_V1`.
