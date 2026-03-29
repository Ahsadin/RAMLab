# Decisions

- 2026-03-27: Keep the Exp48 deployment model, taxonomy, selector routing, and page families fixed.
- 2026-03-27: Keep Exp44 direct backing updates unchanged as the only commit path.
- 2026-03-27: Keep Exp46 fused reads and Exp48 fused write commit unchanged, then widen write-side Tier B coverage to `point write word`.
- 2026-03-27: Keep the unchanged Exp30 long pools as the first comparison line.
- 2026-03-27: Keep `TIER_B_WRITE_COVERAGE_V1` as the next write-side baseline on top of `TIER_B_WRITE_FUSED_COMMIT_V1`.
