# Decisions

- 2026-03-27: keep spill16 unchanged as the control path.
- 2026-03-27: keep spill14 on Exp55's kept operator-aware family and bounded `192`-byte reserve.
- 2026-03-27: test `IRREGULAR_LINE_V11_OPERATOR_PARTIAL_COMMIT_COVERAGE_SPILL14` as the last small partial-commit coverage extension inside the kept family.
- 2026-03-27: widen bounded partial-commit coverage to stable non-tail spill lines and stable 4-byte delta lines only when the compressed layout stays fixed.
- 2026-03-27: `OPERATOR_AWARE_PARTIAL_COMMIT_COVERAGE_V1` is the new kept narrow baseline in this operator-aware line.
