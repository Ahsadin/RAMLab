# Decisions

- 2026-03-27: keep Exp55 frozen as the reference baseline for all Exp63 comparisons.
- 2026-03-27: keep Exp62 zero+sparse rescue as the carried-forward narrowing pass, not the baseline replacement.
- 2026-03-27: select `EXP63_REPEATED_TOKEN` as the main Exp63 redesign because it improves effective capacity on all unchanged long pools over Exp62 while keeping exactness, deterministic lookup, direct updates, fused Tier B support, and zero hot materializations.
- 2026-03-27: keep `DMU` open after Exp63. The larger family route narrows the remaining crossover again, but DMU still leads on two of the three unchanged long pools.
