# Decisions

- 2026-03-27: keep spill16 unchanged as the control path.
- 2026-03-27: target spill14 with `IRREGULAR_LINE_V9_OPERATOR_TAIL_UPDATE_INLINE_RAW1_SPILL14`.
- 2026-03-27: redesign choice is operator-aware tail-local rescue on the write path only, not another startup compression lift and not an overlay.
- 2026-03-27: `OPERATOR_AWARE_FORMAT_REDESIGN_V1` is the next kept operator-aware family result.
