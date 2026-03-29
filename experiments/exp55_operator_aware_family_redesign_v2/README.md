# Exp55 Operator-Aware Family Redesign V2

## Goal
Keep Exp53's safe spill14 rescue, but lower spill14 bytes touched by charging stable armed tail-line updates only for the bytes that actually change.

## Design
- spill14 keeps Exp53's live armed-state clone path and bounded reserve
- spill14 moves to `IRREGULAR_LINE_V10_OPERATOR_TAIL_PARTIAL_COMMIT_SPILL14`
- stable write-local tail updates commit as bounded partial-tail writes instead of whole-slot rewrites
- spill16 stays unchanged as the control path

## How To Run
- `make operator-aware-family-redesign-v2`
- `make test`
- `make realworld`
- `make residency-policy`
- `make lint`

## Exit Criteria
- spill16 stays within `-0.005x` of Exp49 in all `3` unchanged long pools
- spill16 keeps a positive same-model lead in all `3` pools
- spill14 hot-materializations stay at zero in all `3` pools
- spill14 bytes touched improves versus Exp53 in at least `2` pools
- spill14 capacity is non-worse than Exp53 in all `3` pools
