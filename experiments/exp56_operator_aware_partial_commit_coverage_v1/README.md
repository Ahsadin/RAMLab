# Exp56 Operator-Aware Partial Commit Coverage V1

## Goal
Keep Exp55's zero-hot-copy spill14 family, but widen bounded partial-commit coverage to stable non-tail spill lines and stable 4-byte delta lines.

## Design
- spill14 keeps Exp55's live armed-state clone path and bounded reserve
- spill14 moves to `IRREGULAR_LINE_V11_OPERATOR_PARTIAL_COMMIT_COVERAGE_SPILL14`
- stable non-tail spill lines and stable 4-byte delta lines join stable tail lines in bounded partial-commit coverage
- spill16 stays unchanged as the control path

## How To Run
- `make operator-aware-partial-commit-coverage-v1`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Exit Criteria
- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools
- spill16 keeps a positive same-model lead in all `3` pools
- spill14 hot-materializations stay at zero in all `3` pools
- spill14 bytes touched improves versus Exp55 in at least `2` pools
- spill14 capacity is non-worse than Exp55 in all `3` pools
