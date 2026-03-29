# Decisions

- 2026-03-27: Keep the Exp46 deployment model, taxonomy, selector routing, and page families fixed.
- 2026-03-27: Keep Exp44 direct backing updates unchanged as the only commit path.
- 2026-03-27: Keep Exp46 fused reads unchanged and add only Tier B preview for `point increment word` and `compare-and-swap`.
- 2026-03-27: Keep the unchanged Exp30 long pools as the first comparison line.
- 2026-03-27: `TIER_B_RMW_PREVIEW_V1` did not win strongly enough; the next missing idea is `widen Tier B write-side preview coverage inside the current page families`.
