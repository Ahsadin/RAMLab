# Decisions

- 2026-03-27: Keep the Exp46 deployment model, taxonomy, selector routing, and page families fixed.
- 2026-03-27: Keep Exp44 direct backing updates unchanged as the only commit path.
- 2026-03-27: Keep Exp46 fused reads unchanged and add only Tier B fused write-side commit for `point increment word` and `compare-and-swap`.
- 2026-03-27: Keep the unchanged Exp30 long pools as the first comparison line.
- 2026-03-27: Keep `TIER_B_WRITE_FUSED_COMMIT_V1` as the next write-side baseline on top of `TIER_B_FUSED_DECODE_OP_V1`.
