# Decisions

- 2026-03-27: keep spill16 unchanged as the control path.
- 2026-03-27: keep spill14 on the Exp53 architecture, but route it to `IRREGULAR_LINE_V10_OPERATOR_TAIL_PARTIAL_COMMIT_SPILL14`.
- 2026-03-27: keep the same `192`-byte armed reserve as Exp53; do not reopen reserve tuning.
- 2026-03-27: let stable write-local tail updates commit as bounded partial-tail writes instead of whole-slot rewrites.
- 2026-03-27: `OPERATOR_AWARE_FAMILY_REDESIGN_V2` is the new kept narrow baseline in this operator-aware line.
