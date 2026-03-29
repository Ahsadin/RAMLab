# Decisions

- 2026-03-27: keep spill16 unchanged as the control path.
- 2026-03-27: keep spill14 on `IRREGULAR_LINE_V9_OPERATOR_TAIL_UPDATE_INLINE_RAW1_SPILL14` rather than reopening the broad spill14 rescue search.
- 2026-03-27: when spill14 is already armed, clone the live compressed state for the next exact update instead of rebuilding it with startup rules.
- 2026-03-27: while spill14 stays armed, charge a bounded `192`-byte reserve so the cost fix does not erase spill16 separation.
- 2026-03-27: `OPERATOR_AWARE_TAIL_COST_REDUCTION_V1` is the new kept narrow baseline in this operator-aware line.
