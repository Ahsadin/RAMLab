# Decisions

- 2026-03-27: keep Exp55 frozen as the reference baseline for all Exp62 comparisons.
- 2026-03-27: select `EXP62_ZERO_SPARSE` as the main Exp62 redesign because it improves effective capacity on all unchanged long pools while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations.
- 2026-03-27: keep `DMU` open after Exp62. The redesign narrows the gap but still leaves a real effective-capacity deficit versus the Exp60 DMU row.
