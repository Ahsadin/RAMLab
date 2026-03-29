# Decisions

- 2026-03-26: Keep the Exp44 deployment model, taxonomy, selector routing, and page families fixed.
- 2026-03-26: Keep Exp44 direct backing updates as the first write path and only add a bounded overlay after that path fails closed.
- 2026-03-26: Keep the unchanged Exp30 long pools as the first comparison line.
- 2026-03-26: `BOUNDED_EXACT_PATCH_OVERLAY_V1` did not win strongly enough; the next missing idea is `Tier B fused decode+op work`.
