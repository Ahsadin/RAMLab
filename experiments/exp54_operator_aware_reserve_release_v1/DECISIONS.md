# Decisions

- 2026-03-27: keep spill16 unchanged as the control path.
- 2026-03-27: keep spill14 on `IRREGULAR_LINE_V9_OPERATOR_TAIL_UPDATE_INLINE_RAW1_SPILL14` and keep Exp53's live armed-state clone path.
- 2026-03-27: charge the full `192`-byte reserve only while inline raw is still present.
- 2026-03-27: after inline raw reclaim, drop spill14 to a bounded `128`-byte reserve instead of keeping the full tax.
- 2026-03-27: keep Exp53 as the baseline; small reserve-release tuning is exhausted and the next missing idea is `a larger operator-aware family redesign or a broader system-level step`.
